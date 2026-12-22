from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from inator_backend_kit.pagination import CursorShapeMismatch, apply_keyset
from sqlalchemy import ColumnElement, Numeric, Select, case, func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, selectinload

from app.application import thing_query
from app.application.classes import state as class_state
from app.application.cursors import INTEGER_RANGE, BindableCursorCodec
from app.application.errors import (
    children_too_many,
    fields_invalid,
    filter_conflict,
    query_invalid,
    sort_field_invalid,
    thing_not_found,
)
from app.application.files import presenters as files
from app.application.maintenance import due as due_rules
from app.application.settings.commands import default_currency
from app.application.things import columns, presenters, tags, tree, value
from app.contracts.things import SortDirection, ThingOut, ThingSort, ThingStatus
from db.models import (
    Thing,
    ThingClass,
    ThingClassLink,
    ThingMaintenance,
    Workspace,
    name_key,
)

CURSOR_NAMESPACE = "thinginator.things"
ASC, DESC = SortDirection.ASC, SortDirection.DESC
# Beyond any price times quantity the columns hold; a cursor past it was not issued here.
PRICE_CENTS_LIMIT = 10**21
# The same for the sum of any number of them (``sort:sum(price)``).
SUM_CENTS_LIMIT = 10**36


@dataclass(frozen=True)
class _SortKeys:
    columns: tuple[ColumnElement[Any], ...]
    types: tuple[type, ...]
    # The keys of a listed Thing; ``None``: the database's, selected with it.
    key: Callable[[Thing], tuple] | None
    # With the database's keys, how each travels in a cursor: ``rank`` 0 or 1
    # (missing last), ``number`` a field's number as text, ``cents`` a price
    # total, ``plain`` as it is.
    kinds: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Order:
    keys: _SortKeys
    codec: BindableCursorCodec
    # One direction per sort column.
    directions: tuple[str, ...]
    # What its keys read beside the Thing (a ``total(...)``'s sums), each
    # joined by its ``root_id``.
    joins: tuple[Any, ...] = ()


def _order(keys: _SortKeys, sort: str, *directions: str, joins: tuple[Any, ...] = ()) -> _Order:
    # A price total in whole cents passes int64 (PRICE_CENTS_LIMIT, SUM_CENTS_LIMIT), so
    # its order leaves the kit's int64 bound off; _cursor_values bounds it.
    priced = keys is _BY_PRICE or "cents" in keys.kinds
    codec = BindableCursorCodec(
        namespace=CURSOR_NAMESPACE,
        sort=sort,
        key_types=keys.types,
        int_bits=None if priced else 64,
    )
    return _Order(keys, codec, directions, joins)


def _price_key(thing: Thing) -> tuple:
    if thing.price is None:
        return 1, 0, thing.id
    return 0, int((thing.price * thing.quantity * 100).to_integral_value()), thing.id


_BY_NAME = _SortKeys((Thing.name_key, Thing.id), (str, UUID), lambda t: (t.name_key, t.id))
_BY_CREATED = _SortKeys(
    (Thing.created_at, Thing.id), (datetime, UUID), lambda t: (t.created_at, t.id)
)
_BY_UPDATED = _SortKeys(
    (Thing.updated_at, Thing.id), (datetime, UUID), lambda t: (t.updated_at, t.id)
)
# A price is compared by the pieces there are at it, in whole cents, whatever its currency:
# exact as a cursor value, on PostgreSQL at any size. SQLite, used only by the
# tests, computes it in floats, so there it is exact up to 2^53 cents.
# No price: a NULL has no place in a keyset, so those rows rank after all others.
_BY_PRICE = _SortKeys(
    (
        case((Thing.price.is_(None), 1), else_=0),
        func.coalesce(func.round(value.latest_value() * 100, type_=Numeric()), 0),
        Thing.id,
    ),
    (int, int, UUID),
    _price_key,
)
# No warranty: after all others in both directions, as with no price.
_BY_WARRANTY = _SortKeys(
    (
        case((Thing.warranty_until.is_(None), 1), else_=0),
        func.coalesce(Thing.warranty_until, date.min),
        Thing.id,
    ),
    (int, date, UUID),
    lambda t: (1, date.min, t.id) if t.warranty_until is None else (0, t.warranty_until, t.id),
)

# Each sort's cursor name is the one it has always had: a page begun before
# a release goes on after it.
THING_ORDERS = {
    (ThingSort.NAME, ASC): _order(_BY_NAME, "name", "asc", "asc"),
    (ThingSort.NAME, DESC): _order(_BY_NAME, "name_desc", "desc", "desc"),
    (ThingSort.ADDED, ASC): _order(_BY_CREATED, "created_asc", "asc", "asc"),
    (ThingSort.ADDED, DESC): _order(_BY_CREATED, "created_desc", "desc", "desc"),
    (ThingSort.CHANGED, ASC): _order(_BY_UPDATED, "updated_asc", "asc", "asc"),
    (ThingSort.CHANGED, DESC): _order(_BY_UPDATED, "updated_desc", "desc", "desc"),
    (ThingSort.PRICE, ASC): _order(_BY_PRICE, "price_asc", "asc", "asc", "asc"),
    (ThingSort.PRICE, DESC): _order(_BY_PRICE, "price_desc", "asc", "desc", "desc"),
    (ThingSort.WARRANTY, ASC): _order(_BY_WARRANTY, "warranty_asc", "asc", "asc", "asc"),
    (ThingSort.WARRANTY, DESC): _order(_BY_WARRANTY, "warranty_desc", "asc", "desc", "desc"),
}
# What a sort means when the request names no direction.
DEFAULT_DIRECTIONS = {
    ThingSort.NAME: ASC,
    ThingSort.ADDED: DESC,
    # The one edited last first.
    ThingSort.CHANGED: DESC,
    ThingSort.PRICE: DESC,
    # The warranty that ends soonest first.
    ThingSort.WARRANTY: ASC,
}
MAINTENANCE_DUE_SHOWN = 8
# Two rows of the dashboard's tiles at four a row, as the wide column holds them
# from about 1400px; three a row (3 + 3 + 2) at 1280, two on a phone.
RECENTLY_ADDED_SHOWN = 8


def _column_order(
    sort: ThingSort,
    direction: SortDirection,
    workspace_id: UUID,
    found: tuple | None,
) -> _Order:
    missing, value_key, value_type, numeric = columns.sort_columns(sort, workspace_id, found)
    keys = _SortKeys(
        (missing, value_key, Thing.name_key, Thing.id),
        (int, value_type, str, UUID),
        None,
        ("rank", "number" if numeric else "plain", "plain", "plain"),
    )
    # Missing last either way; equal values by name, A to Z.
    return _order(keys, f"{sort.value}_{direction.value}", "asc", direction.value, "asc", "asc")


def _term_keys(
    term: thing_query.SortTerm, workspace_id: UUID, totals: thing_query.Totals, joins: list
) -> tuple[ColumnElement[Any], ColumnElement[Any], type, str]:
    """A ``sort:`` term's ``(missing, value)`` keys, the value's cursor type
    and kind; what they read beside the Thing goes into ``joins``."""

    if term.total is not None:
        sums, missing, value_key, kind = thing_query.sort_keys(totals, term.total)
        if sums not in joins:
            joins.append(sums)
        return missing, value_key, int if kind == "cents" else str, kind
    if term.found is not None:
        missing, value_key, value_type, numeric = columns.sort_columns(
            ThingSort.FIELD, workspace_id, term.found
        )
        return missing, value_key, value_type, "number" if numeric else "plain"
    if term.key == "name":
        return literal(0), Thing.name_key, str, "plain"
    if term.key == "added":
        return literal(0), Thing.created_at, datetime, "plain"
    if term.key == "changed":
        return literal(0), Thing.updated_at, datetime, "plain"
    if term.key == "price":
        missing, cents, _ = _BY_PRICE.columns
        return missing, cents, int, "cents"
    if term.key == "warranty":
        missing, until, _ = _BY_WARRANTY.columns
        return missing, until, date, "plain"
    # The table's columns, each the column sort of its name.
    missing, value_key, value_type, _ = columns.sort_columns(
        ThingSort(term.key), workspace_id, None
    )
    return missing, value_key, value_type, "plain"


def query_order(
    terms: list[thing_query.SortTerm],
    workspace_id: UUID,
    totals: thing_query.Totals | None = None,
) -> _Order:
    """How the query's ``sort:`` terms order Things: by each in turn, those
    without its value after the rest in both directions, then by name and id.
    ``totals``: the walk the query's own ``total(...)`` filters read, which its
    sorts share (``thing_query.Query.totals``); a statement ordered so is
    read through ``joined``."""

    totals = totals or thing_query.Totals(workspace_id)
    joins: list[Any] = []
    found: list[ColumnElement[Any]] = []
    types: list[type] = []
    kinds: list[str] = []
    directions: list[str] = []
    for term in terms:
        missing, value_key, value_type, kind = _term_keys(term, workspace_id, totals, joins)
        found += [missing, value_key]
        types += [int, value_type]
        kinds += ["rank", kind]
        directions += ["asc", "desc" if term.descending else "asc"]
    keys = _SortKeys(
        (*found, Thing.name_key, Thing.id),
        (*types, str, UUID),
        None,
        (*kinds, "plain", "plain"),
    )
    # The query is in the cursor's own query; its sort is named by its keys.
    return _order(keys, f"query_{len(terms)}", *directions, "asc", "asc", joins=tuple(joins))


def joined(statement: Select, order: _Order) -> Select:
    """``statement`` (of ``Thing``) with what ``order``'s keys read beside
    the Thing: each ``total(...)``'s sums, one row per Thing at most."""

    for sums in order.joins:
        statement = statement.outerjoin(sums, sums.c.root_id == Thing.id)
    return statement


def _cursor_values(order: _Order, cursor: str, query: dict) -> tuple:
    values = order.codec.decode(cursor, query=query)
    if order.keys.key is None:
        out = list(values)
        for at, kind in enumerate(order.keys.kinds):
            if kind == "rank" and out[at] not in (0, 1):
                raise CursorShapeMismatch("Column cursor rank is out of range")
            # A whole number as it is: the quantity or the asset id, Integer columns.
            if kind == "plain" and isinstance(out[at], int) and out[at] not in INTEGER_RANGE:
                raise CursorShapeMismatch("Column cursor value is out of range")
            if kind == "number":
                number = columns.number_from_cursor(out[at])
                if number is None:
                    raise CursorShapeMismatch("Column cursor number is out of range")
                out[at] = number
            if kind == "cents":
                if not 0 <= out[at] < SUM_CENTS_LIMIT:
                    raise CursorShapeMismatch("Price cursor keys are out of range")
                out[at] = Decimal(out[at])
        return tuple(out)
    if order.keys is _BY_WARRANTY:
        if values[0] not in (0, 1):
            raise CursorShapeMismatch("Warranty cursor rank is out of range")
        return values
    if order.keys is not _BY_PRICE:
        return values
    rank, cents, thing_id = values
    if rank not in (0, 1) or not 0 <= cents < PRICE_CENTS_LIMIT:
        raise CursorShapeMismatch("Price cursor keys are out of range")
    # As a number: a total can pass what the driver binds as an integer.
    return rank, Decimal(cents), thing_id


def like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def text_matches(q: str, *columns: ColumnElement[str | None]) -> list[ColumnElement[bool]]:
    """Conditions for a search box: the name by its stored case-folded key
    (``name_key``, folded in Python, so "кабель" finds "Кабель" whatever the
    database's character type), the other ``columns`` with ILIKE."""

    text = q.strip()
    matches: list[ColumnElement[bool]] = [
        Thing.name_key.like(like_pattern(name_key(text)), escape="\\")
    ]
    pattern = like_pattern(text)
    matches.extend(column.ilike(pattern, escape="\\") for column in columns)
    return matches


async def get_owned_thing(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, *, for_update: bool = False
) -> Thing:
    return await workspace_owned_row_or_error(
        db,
        Thing,
        thing_id,
        workspace_id,
        error_factory=lambda _detail: thing_not_found(),
        detail="Thing not found",
        options=(selectinload(Thing.tags),),
        for_update=for_update,
    )


async def reloaded_thing(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> ThingOut:
    """The Thing's page as it is now, read past the rows the session holds."""

    thing = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(Thing.id == thing_id, Thing.workspace_id == workspace_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return ThingOut.model_validate(await presenters.detail(db, workspace_id, thing))


def checked_fields(fields: list[str] | None) -> list[str]:
    """The class fields a list asks to see (``fields=server.ram``), each once."""

    field_paths = list(dict.fromkeys(fields or ()))
    if len(field_paths) > columns.MAX_FIELDS or not all(map(columns.is_column_path, field_paths)):
        raise fields_invalid(columns.MAX_FIELDS)
    return field_paths


async def thing_order(
    db: AsyncSession,
    workspace_id: UUID,
    sort: ThingSort,
    direction: SortDirection | None,
    sort_field: str | None,
) -> _Order:
    """How Things sort by ``sort`` (with its class field, ``sort_field``) in
    ``direction``, or in the sort's own direction when none is named."""

    if (sort == ThingSort.FIELD) != (sort_field is not None) or (
        sort_field is not None and not columns.is_field_path(sort_field)
    ):
        raise sort_field_invalid()
    found = None
    if sort_field is not None:
        catalog = await thing_query.load_catalog(db, workspace_id)
        found = thing_query.find_path(catalog, sort_field)
        # A built-in column by its path (``details.manufacturer``) sorts as
        # ``sort:details.manufacturer`` does; one with no sort of its own
        # (``purchase.link``) as a field no Thing has, as before.
        builtin = thing_query.builtin_sort(catalog, sort_field)
        if builtin:
            sort, sort_field = ThingSort(builtin), None
    if sort in columns.COLUMN_SORTS:
        return _column_order(sort, direction or ASC, workspace_id, found)
    return THING_ORDERS[sort, direction or DEFAULT_DIRECTIONS[sort]]


def order_by(order: _Order) -> list[ColumnElement[Any]]:
    """``order`` as an ORDER BY of a whole list, read with no cursor."""

    return [
        column.asc() if way == "asc" else column.desc()
        for column, way in zip(order.keys.columns, order.directions, strict=True)
    ]


async def filtered(
    statement: Select,
    db: AsyncSession,
    workspace_id: UUID,
    *,
    q: str | thing_query.Query | None,
    within: UUID | None = None,
    statuses: list[str] | None = None,
    tag: str | None = None,
) -> Select:
    """``statement`` (of ``Thing``) narrowed to the workspace's Things the
    Things page's search and filters find: the search ``q`` (a
    ``thing_query.QueryError`` where it does not read; a ``thing_query.Query``
    a caller has read already), inside ``within``, of one of ``statuses``,
    tagged ``tag``. A dynamic list's Things are these."""

    statement = statement.where(Thing.workspace_id == workspace_id)
    if isinstance(q, str) and q:
        q = await thing_query.read(db, workspace_id, q)
    if isinstance(q, thing_query.Query):
        statement = statement.where(q.condition())
    if within is not None:
        inside = tree.descendants_cte(workspace_id, [within])
        statement = statement.where(Thing.id.in_(select(inside.c.id)))
    if statuses:
        statement = statement.where(Thing.status.in_(statuses))
    if tag:
        # The tag's Things and those of every tag below it.
        statement = statement.where(Thing.id.in_(tags.tagged_things(workspace_id, [name_key(tag)])))
    return statement


async def searched(
    statement: Select,
    db: AsyncSession,
    workspace_id: UUID,
    *,
    q: str | None,
    parent_id: UUID | None = None,
    top_level: bool = False,
    within: UUID | None = None,
    holds: bool | None = None,
    statuses: list[str] | None = None,
    tag: str | None = None,
    class_id: UUID | None = None,
    slotted: bool | None = None,
) -> tuple[Select, thing_query.Query | None]:
    """``statement`` (of ``Thing``) narrowed to what the Things page finds with
    this search and these filters (``GET /things``), and the search as read
    (its own sort terms for the list's order). The same Things for the page and
    for an action over all it finds (``POST /things:bulk-search``). A search
    that does not read answers 422 thing.query_invalid; ``parent_id`` with
    ``top_level`` 400 thing.filter_conflict."""

    if parent_id is not None and top_level:
        raise filter_conflict()
    try:
        # Read once: the filter and the query's own sort share its parse and catalog.
        query = await thing_query.read(db, workspace_id, q) if q else None
        statement = await filtered(
            statement, db, workspace_id, q=query, within=within, statuses=statuses, tag=tag
        )
    except thing_query.QueryError as error:
        raise query_invalid(error.message, error.start, error.end) from None
    if parent_id is not None:
        statement = statement.where(Thing.parent_id == parent_id)
    if top_level:
        statement = statement.where(Thing.parent_id.is_(None))
    if holds is not None:
        holding = holds_things(workspace_id)
        statement = statement.where(holding if holds else ~holding)
    if class_id is not None:
        statement = statement.where(
            Thing.id.in_(
                select(ThingClassLink.thing_id).where(
                    ThingClassLink.workspace_id == workspace_id,
                    ThingClassLink.class_id == class_id,
                )
            )
        )
    if slotted is not None:
        statement = statement.where(
            Thing.slot_field_id.is_not(None) if slotted else Thing.slot_field_id.is_(None)
        )
    return statement, query


async def list_things(
    *,
    q: str | None,
    parent_id: UUID | None,
    top_level: bool,
    within: UUID | None,
    status: list[ThingStatus] | None,
    holds: bool | None = None,
    tag: str | None,
    class_id: UUID | None = None,
    slotted: bool | None = None,
    sort: ThingSort,
    direction: SortDirection | None = None,
    sort_field: str | None = None,
    fields: list[str] | None = None,
    limit: int,
    cursor: str | None,
    counted: bool = True,
    workspace: OperationContext,
    db: AsyncSession,
) -> dict:
    """A page of the Things found, and with ``counted`` how many there are in all."""

    if parent_id is not None and top_level:
        raise filter_conflict()
    workspace_id = workspace.workspace_id
    order = await thing_order(db, workspace_id, sort, direction, sort_field)
    field_paths = checked_fields(fields)
    statuses = sorted({item.value for item in status or ()})
    statement, query = await searched(
        select(Thing),
        db,
        workspace_id,
        q=q,
        parent_id=parent_id,
        top_level=top_level,
        within=within,
        holds=holds,
        statuses=statuses,
        tag=tag,
        class_id=class_id,
        slotted=slotted,
    )
    # The query's own sort comes before the one asked beside it.
    order = _own_order(query, workspace_id) or order

    total = None
    if counted:
        found = statement.order_by(None).subquery()
        total = (await db.execute(select(func.count()).select_from(found))).scalar_one()

    query = _cursor_query(
        q=q,
        parent_id=parent_id,
        top_level=top_level,
        within=within,
        statuses=statuses,
        tag=tag,
        class_id=class_id,
        slotted=slotted,
    )
    if sort_field is not None:
        # A cursor of one field's order is no cursor of another's.
        query["sort_field"] = sort_field.casefold()
    by_columns = order.keys.key is None
    page = apply_keyset(
        joined(statement, order)
        .options(selectinload(Thing.tags))
        .add_columns(*(order.keys.columns if by_columns else ())),
        columns=order.keys.columns,
        values=_cursor_values(order, cursor, query) if cursor else None,
        page_size=limit,
        direction=order.directions,
    )
    rows = list((await db.execute(page)).all())
    items = [row[0] for row in rows[:limit]]
    has_more = len(rows) > limit
    next_cursor = None
    if has_more and items:
        next_cursor = _cursor_after(order, rows[limit - 1], query)
    return {
        "items": await presenters.summaries(db, workspace_id, items, field_paths),
        "next_cursor": next_cursor,
        "has_more": has_more,
        "total": total,
    }


def _own_order(query: thing_query.Query | None, workspace_id: UUID) -> _Order | None:
    """How the query's own ``sort:`` terms order Things; None where it has none."""

    try:
        terms = query.sorts() if query else []
    except thing_query.QueryError as error:
        raise query_invalid(error.message, error.start, error.end) from None
    if not terms:
        return None
    assert query is not None
    return query_order(terms, workspace_id, query.totals)


def _cursor_after(order: _Order, row: Any, query: dict) -> str:
    """The cursor that goes on after ``row`` (the Thing, then the keys an
    order by columns reads beside it), bound to the filters ``query``."""

    if order.keys.key is None:
        *found, last_id = row[1:]
        firsts = [
            int(value)
            if kind in ("rank", "cents")
            else columns.number_for_cursor(value)
            if kind == "number"
            else value
            for value, kind in zip(found, order.keys.kinds, strict=False)
        ]
    else:
        *firsts, last_id = order.keys.key(row[0])
    return order.codec.encode(*firsts, UUID(str(last_id)), query=query)


def _cursor_query(
    *,
    q: str | None = None,
    parent_id: UUID | None = None,
    top_level: bool = False,
    within: UUID | None = None,
    statuses: list[str],
    tag: str | None = None,
    class_id: UUID | None = None,
    slotted: bool | None = None,
) -> dict:
    """The filters a list's cursor is bound to: it pages on only where they are the same."""

    return {
        # What it finds, in its order: a change of its layout alone is no other listing.
        "q": thing_query.without_layout(q) if q else "",
        "parent_id": parent_id,
        "top_level": top_level,
        "within": within,
        # One status reads as it did before several could be asked for: its cursors hold.
        "status": ",".join(statuses) or None,
        "tag": name_key(tag) if tag else None,
        "class_id": class_id,
        "slotted": slotted,
    }


# How many Things one request opens at most (``GET /things/children``), and
# how many it lists in all: ten single lists' worth, whatever the shape.
MAX_PARENTS = 100
MAX_CHILDREN = 2000


async def list_children(
    *,
    parent_ids: list[UUID],
    q: str | None = None,
    status: list[ThingStatus] | None,
    slotted: bool | None,
    limit: int,
    workspace: OperationContext,
    db: AsyncSession,
) -> dict:
    """What each of ``parent_ids`` directly holds, each its own first page:
    as ``list_things(parent_id=…)`` lists it, with the same search ``q`` (its
    ``sort:`` terms the order, else by name) and filters, and with a cursor
    that one goes on from. A parent the workspace does not have holds nothing
    here, as there. ``limit`` times the parents named (each once) is at most
    ``MAX_CHILDREN``."""

    workspace_id = workspace.workspace_id
    parents = list(dict.fromkeys(parent_ids))
    if len(parents) * limit > MAX_CHILDREN:
        raise children_too_many(MAX_CHILDREN)
    statuses = sorted({item.value for item in status or ()})
    statement, query = await searched(
        select(Thing), db, workspace_id, q=q, statuses=statuses, slotted=slotted
    )
    order = _own_order(query, workspace_id) or THING_ORDERS[ThingSort.NAME, ASC]
    statement = statement.where(Thing.parent_id.in_(parents))
    matched = statement.subquery()
    totals = dict(
        (
            await db.execute(
                select(matched.c.parent_id, func.count()).group_by(matched.c.parent_id)
            )
        ).all()
    )
    # Each parent's first ``limit`` in the list's own order, in one query;
    # an order by columns reads its keys beside each Thing, for the cursor.
    ranked = (
        joined(statement, order)
        .with_only_columns(
            Thing.id,
            func.row_number()
            .over(partition_by=Thing.parent_id, order_by=order_by(order))
            .label("rank"),
        )
        .subquery()
    )
    rows = (
        await db.execute(
            joined(select(Thing), order)
            .add_columns(*(order.keys.columns if order.keys.key is None else ()))
            .options(selectinload(Thing.tags))
            .join(ranked, ranked.c.id == Thing.id)
            .where(Thing.workspace_id == workspace_id, ranked.c.rank <= limit)
            .order_by(*order_by(order))
        )
    ).all()
    things = [row[0] for row in rows]
    summaries = dict(
        zip(
            (thing.id for thing in things),
            await presenters.summaries(db, workspace_id, list(things), []),
            strict=True,
        )
    )
    held: dict[UUID, list[Any]] = {parent: [] for parent in parents}
    for row in rows:
        held[row[0].parent_id].append(row)
    out = []
    for parent in parents:
        items, total = held[parent], totals.get(parent, 0)
        has_more = total > len(items)
        next_cursor = None
        if has_more:
            next_cursor = _cursor_after(
                order,
                items[-1],
                _cursor_query(q=q, parent_id=parent, statuses=statuses, slotted=slotted),
            )
        out.append(
            {
                "parent_id": parent,
                "items": [summaries[row[0].id] for row in items],
                "next_cursor": next_cursor,
                "has_more": has_more,
                "total": total,
            }
        )
    return {"parents": out}


async def get_thing(thing_id: UUID, workspace: OperationContext, db: AsyncSession) -> dict:
    thing = await get_owned_thing(db, workspace.workspace_id, thing_id)
    return await presenters.detail(db, workspace.workspace_id, thing)


async def list_tags(workspace: OperationContext, db: AsyncSession) -> list[dict]:
    """Tags at least one Thing carries and every tag above one, by name."""

    return await tags.list_tags(workspace=workspace, db=db)


def holds_things(workspace_id: UUID) -> ColumnElement[bool]:
    """The Thing holds something: a Thing's parent is it."""

    child = aliased(Thing)
    return Thing.id.in_(
        select(child.parent_id).where(
            child.workspace_id == workspace_id, child.parent_id.is_not(None)
        )
    )


async def _shape(
    db: AsyncSession, workspace_id: UUID
) -> list[tuple[UUID, UUID | None, str, str, str | None, str]]:
    """``(id, parent_id, name, name_key, currency, status)`` of every Thing in
    the workspace."""

    return [
        tuple(row)
        for row in await db.execute(
            select(
                Thing.id,
                Thing.parent_id,
                Thing.name,
                Thing.name_key,
                Thing.currency,
                Thing.status,
            )
            .where(Thing.workspace_id == workspace_id)
            .order_by(Thing.name_key, Thing.id)
        )
    ]


def _counts(shape) -> tuple[dict[UUID, list], dict[UUID, int]]:
    """Each Thing's direct children (by name) and how many Things sit below it."""

    children: dict[UUID, list] = {}
    for row in shape:
        if row[1] is not None:
            children.setdefault(row[1], []).append(row)
    descendants: dict[UUID, int] = {}
    for row in shape:
        stack, seen = [(row[0], False)], set()
        while stack:
            thing_id, expanded = stack.pop()
            if thing_id in descendants:
                continue
            kids = [child[0] for child in children.get(thing_id, [])]
            if expanded:
                descendants[thing_id] = sum(1 + descendants.get(kid, 0) for kid in kids)
            elif thing_id not in seen:
                seen.add(thing_id)
                stack.append((thing_id, True))
                stack.extend((kid, False) for kid in kids)
    return children, descendants


async def top_level_places(workspace: OperationContext, db: AsyncSession) -> dict:
    """The Things at the top level that hold Things."""

    shape = await _shape(db, workspace.workspace_id)
    children, descendants = _counts(shape)
    top_level = [row for row in shape if row[1] is None and row[0] in children]
    covers = await files.covers(db, workspace.workspace_id, [row[0] for row in top_level])
    return {
        "items": [
            {
                "id": row[0],
                "name": row[2],
                "children_count": len(children[row[0]]),
                "descendants_count": descendants[row[0]],
                "preview": [child[2] for child in children[row[0]][:3]],
                "cover": covers.get(row[0]),
            }
            for row in top_level
        ]
    }


async def place_tree(workspace: OperationContext, db: AsyncSession) -> dict:
    """Every Thing that holds Things, as a tree: each under the one that
    holds it (which holds a Thing, so is in the tree too), by name."""

    shape = await _shape(db, workspace.workspace_id)
    children, descendants = _counts(shape)
    by_id = {row[0]: row for row in shape}

    def path(row) -> list[dict]:
        """Where it is, top first."""

        steps, parent_id, seen = [], row[1], set()
        while parent_id is not None and parent_id not in seen:
            parent = by_id[parent_id]
            steps.append({"id": parent[0], "name": parent[2], "status": parent[5]})
            seen.add(parent_id)
            parent_id = parent[1]
        return steps[::-1]

    holders = [row for row in shape if row[0] in children]
    holder_ids = [row[0] for row in holders]
    covers = await files.covers(db, workspace.workspace_id, holder_ids)
    counts = await tree.children_counts(db, workspace.workspace_id, holder_ids)
    default = await default_currency(db, workspace.workspace_id)
    values = await value.contents_values(
        db,
        workspace.workspace_id,
        holder_ids,
        first_currency={row[0]: row[4] or default for row in holders},
    )
    held: dict[UUID | None, list] = {}
    for row in holders:
        held.setdefault(row[1], []).append(row)

    items: list[dict] = []
    # A Thing in a loop of parents (``things.tree``) has no top: none of it shows.
    stack = [(row, None) for row in reversed(held.get(None, []))]
    while stack:
        row, parent_id = stack.pop()
        items.append(
            {
                "id": row[0],
                "parent_id": parent_id,
                "name": row[2],
                "path": path(row),
                "status": row[5],
                "children_count": len(children.get(row[0], [])),
                "inside_count": counts[row[0]][1],
                "descendants_count": descendants[row[0]],
                "contents_value": values[row[0]],
                "cover": covers.get(row[0]),
            }
        )
        stack.extend((child, row[0]) for child in reversed(held.get(row[0], [])))
    return {"items": items}


def reader_today(today: date | None) -> date:
    """The reader's day (their browser's calendar), so a header's "N overdue"
    and each row's "overdue 3 days" agree after local midnight. Every clock on
    Earth (UTC-12..UTC+14) is within a day of UTC; a further one is wrong."""

    utc_today = datetime.now(UTC).date()
    return min(
        max(today or utc_today, utc_today - timedelta(days=1)), utc_today + timedelta(days=1)
    )


async def dashboard(
    workspace: OperationContext, db: AsyncSession, today: date | None = None
) -> dict:
    workspace_id = workspace.workspace_id
    in_workspace = Thing.workspace_id == workspace_id
    today = reader_today(today)
    # "Things" and its status counts are every Thing, rooms and boxes too;
    # "places" are the Things that hold Things.
    holding = holds_things(workspace_id)

    status_counts = dict.fromkeys((status.value for status in ThingStatus), 0)
    status_counts.update(
        {
            status: count
            for status, count in await db.execute(
                select(Thing.status, func.count()).where(in_workspace).group_by(Thing.status)
            )
        }
    )
    places, top_places = (
        await db.execute(
            select(
                func.count().filter(holding),
                func.count().filter(holding, Thing.parent_id.is_(None)),
            ).where(in_workspace)
        )
    ).one()
    added_last_7_days = (
        await db.execute(
            select(func.count()).where(
                in_workspace, Thing.created_at >= datetime.now(UTC) - timedelta(days=7)
            )
        )
    ).scalar_one()

    async def things(statement: Select, limit: int) -> list[Thing]:
        return list(
            (await db.execute(statement.options(selectinload(Thing.tags)).limit(limit)))
            .scalars()
            .all()
        )

    recent = await things(
        select(Thing).where(in_workspace).order_by(Thing.created_at.desc(), Thing.id.desc()),
        RECENTLY_ADDED_SHOWN,
    )
    # A workspace that hides "Warranty until" sees no warranty anywhere.
    warranty_hidden = "warranty_until" in await class_state.hidden_columns(db, workspace_id)
    # Its own windows: ending within ``soon`` days, or ended within ``ended``.
    soon, ended = (
        await db.execute(
            select(Workspace.warranty_soon_days, Workspace.warranty_ended_days).where(
                Workspace.id == workspace_id
            )
        )
    ).one()
    warranties = (
        []
        if warranty_hidden
        else await things(
            select(Thing)
            .where(
                in_workspace,
                Thing.status == ThingStatus.OWNED.value,
                Thing.warranty_until >= today - timedelta(days=ended),
                Thing.warranty_until <= today + timedelta(days=soon),
            )
            .order_by(Thing.warranty_until, Thing.id),
            8,
        )
    )
    due_filter = (
        ThingMaintenance.workspace_id == workspace_id,
        *due_rules.OPEN,
        due_rules.due_by(today),
        Thing.status == ThingStatus.OWNED.value,
    )
    due_from = select(ThingMaintenance, Thing).join(
        Thing,
        (Thing.id == ThingMaintenance.thing_id)
        & (Thing.workspace_id == ThingMaintenance.workspace_id),
    )
    due_count, overdue_count = (
        await db.execute(
            due_from.where(*due_filter).with_only_columns(
                func.count(), func.count().filter(due_rules.overdue_on(today))
            )
        )
    ).one()
    due = list(
        await db.execute(
            due_from.where(*due_filter)
            .options(selectinload(Thing.tags))
            .order_by(ThingMaintenance.scheduled_on, ThingMaintenance.id)
            .limit(MAINTENANCE_DUE_SHOWN)
        )
    )
    attention_filter = (
        in_workspace,
        Thing.status == ThingStatus.OWNED.value,
        class_state.needs_attention_clause(workspace_id),
    )
    attention_count = (await db.execute(select(func.count()).where(*attention_filter))).scalar_one()
    attention = await things(
        select(Thing).where(*attention_filter).order_by(Thing.created_at.desc(), Thing.id.desc()),
        5,
    )

    class_counts = list(
        await db.execute(
            select(ThingClass.id, ThingClass.name, func.count(ThingClassLink.thing_id))
            .outerjoin(
                ThingClassLink,
                (ThingClassLink.class_id == ThingClass.id)
                & (ThingClassLink.workspace_id == ThingClass.workspace_id),
            )
            .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))
            .group_by(ThingClass.id, ThingClass.name, ThingClass.name_key)
            .order_by(func.count(ThingClassLink.thing_id).desc(), ThingClass.name_key)
        )
    )

    default = await default_currency(db, workspace_id)
    paid = await db.execute(
        value.with_purchases(
            select(value.cost_currency(), func.sum(value.cost()), value.counted()).select_from(
                Thing
            )
        )
        .where(in_workspace, value.owned(), value.costed())
        .group_by(value.cost_currency())
    )

    summaries = await presenters.summaries(
        db,
        workspace_id,
        list(
            {
                thing.id: thing
                for thing in recent + warranties + attention + [thing for _entry, thing in due]
            }.values()
        ),
    )
    by_id = {summary["id"]: summary for summary in summaries}
    return {
        "things": sum(status_counts.values()),
        "status_counts": status_counts,
        "places": places,
        "top_level_places": top_places,
        "added_last_7_days": added_last_7_days,
        "recently_added": [by_id[thing.id] for thing in recent],
        "warranties_ending": [
            {"thing": by_id[thing.id], "days_left": (thing.warranty_until - today).days}
            for thing in warranties
        ],
        "warranty_soon_days": soon,
        "maintenance_due": [
            {
                "id": entry.id,
                "title": entry.title,
                "scheduled_on": entry.scheduled_on,
                "cost": entry.cost,
                "currency": entry.currency,
                "days_left": (entry.scheduled_on - today).days,
                "thing": by_id[thing.id],
            }
            for entry, thing in due
        ],
        "maintenance_due_count": due_count,
        "maintenance_overdue_count": overdue_count,
        "needs_attention_count": attention_count,
        "needs_attention": [by_id[thing.id] for thing in attention],
        "classes": [
            {"id": class_id, "name": name, "things_count": count}
            for class_id, name, count in class_counts
        ],
        "paid_by_currency": value.currency_lines(paid, default),
    }


async def inside_count(
    ids: list[UUID], status: ThingStatus, workspace: OperationContext, db: AsyncSession
) -> int:
    """How many Things inside ``ids``, at any depth and not named themselves,
    are not ``status`` yet (``POST /things:inside``)."""

    walk = tree.descendants_cte(workspace.workspace_id, ids)
    return (
        await db.execute(
            select(func.count()).where(
                Thing.workspace_id == workspace.workspace_id,
                Thing.id.in_(select(walk.c.id)),
                Thing.id.not_in(ids),
                Thing.status != status,
            )
        )
    ).scalar_one()
