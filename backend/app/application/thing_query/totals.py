"""``total(...)``: what a Thing and everything inside it add up to.

``total(price)``, ``total(qty)`` and ``total(server.ram)`` sum over the
Thing's whole subtree, itself included, however deep (in a slot or not):

- what was paid for each Thing (``things.value``: its purchases), a number
  field once per piece (times the Thing's quantity), ``total(qty)`` the pieces;
- over the Things of the Thing's own status: an owned Thing's total is what
  it and its owned contents cost (the value its page shows "with itself"), a
  wanted build's its wanted parts, a sold PC's what went with it;
- a number field over the Things that have its class and a value;
- prices per currency, never added across: ``total(price)`` has a value
  only where everything priced in the subtree shares one currency;
  ``total(price)>50eur`` compares the euro part alone.

Only numbers add up: a text field, a slot or any other key is refused.

One recursive walk (``Totals.closure``: each Thing with itself and every
Thing below it) serves every ``total(...)`` of a statement, its filters and
its sorts; each total is a ``GROUP BY`` over it, joined, never a subquery per
row. The walk and its sums are named the same every time (``subtree``,
``subtree_price``…), so a query sends the same SQL text on every request
and the compiled-statement and prepared-statement caches keep it. A
statement reads one ``Totals`` (``Query.totals``, shared by its filters and
its sorts): two would name two walks alike.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CTE, ColumnElement, Numeric, case, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.application.thing_query.catalog import Catalog, ClassRef, FieldRef, ref_key
from app.application.thing_query.sections import PRICE, QUANTITY, TOP_LEVEL, resolve
from app.application.thing_query.syntax import TOTAL, QueryError, Span
from app.application.things import value as cost
from db.models import Thing, ThingFieldValue

# A column of the Things table, ``GET /things?fields=sum(price)`` (or ``total(price)``).
TOTAL_PATH = re.compile(r"^(?:sum|total)\([\w-]{1,200}(?:\.[\w-]{1,200})?\)$", re.IGNORECASE)
_KINDS = {
    "text": "a text field",
    "url": "a link field",
    "date": "a date field",
    "choice": "a choice field",
    "boolean": "a yes/no field",
    "item": "a slot",
}


def _fail(message: str, span: Span) -> QueryError:
    return QueryError(message, span.start, span.end)


@dataclass(frozen=True)
class Total:
    """What ``total(...)`` adds up: ``price``, ``quantity`` or a number
    field (``found``)."""

    what: str
    found: tuple[ClassRef, FieldRef] | None = None

    @property
    def label(self) -> str:
        """The column's header: "Price (sum)"."""

        if self.found is not None:
            cls, item = self.found
            name = f"{cls.name} · {item.name}"
            return f"{name} ({item.unit}, sum)" if item.unit else f"{name} (sum)"
        return "Price (sum)" if self.what == "price" else "Qty (sum)"


def resolve_total(
    catalog: Catalog, key: tuple[str, ...], spans: tuple[Span, ...], summed: str = "sum"
) -> Total:
    """The total ``sum(key)`` names. Raises ``QueryError`` for anything
    that is no number, or a name the workspace does not have; its message
    names ``sum( )`` or ``total( )`` as the query wrote it (``summed``)."""

    whole = Span(spans[0].start, spans[-1].end)
    written = ".".join(key)
    refused = f"{summed}( ) adds up price, qty or a number field (class.field), not {written}"
    if len(key) == 1:
        column = TOP_LEVEL.get(key[0].casefold())
        if column is PRICE:
            return Total("price")
        if column is QUANTITY:
            return Total("quantity")
        raise _fail(refused, whole)
    resolved = resolve(catalog, key[0], key[1], spans[0], spans[1])
    if resolved.column is PRICE:
        return Total("price")
    if resolved.column is QUANTITY:
        return Total("quantity")
    if resolved.column is not None:
        raise _fail(refused, whole)
    assert resolved.found is not None
    cls, item = resolved.found
    if item.type != "number":
        kind = _KINDS.get(item.type, f"a {item.type} field")
        raise _fail(f"{summed}( ) adds up numbers: {cls.name}.{item.name} is {kind}", whole)
    return Total("field", (cls, item))


def total_of_path(catalog: Catalog, path: str) -> Total | None:
    """The total a column key names (``sum(price)``, ``total(server.ram)``);
    ``None`` for one that names none."""

    match = TOTAL.fullmatch(path)
    if match is None:
        return None
    parts = tuple(match.group(1).split("."))
    spans = tuple(Span(0, 0) for _ in parts)
    try:
        return resolve_total(catalog, parts, spans)
    except QueryError:
        return None


def is_total_path(path: str) -> bool:
    return bool(TOTAL_PATH.match(path))


@dataclass
class Totals:
    """The totals one statement reads, over one walk of the workspace's
    tree (or of ``roots`` and what is below them)."""

    workspace_id: UUID
    roots: tuple[UUID, ...] | None = None
    _closure: CTE | None = None
    _sums: dict[tuple, CTE] = field(default_factory=dict)

    def closure(self) -> CTE:
        """``(root_id, id, status, workspace_id)``: each root with itself and
        every Thing below it, and the root's status."""

        if self._closure is None:
            self._closure = self._walk()
        return self._closure

    def _walk(self) -> CTE:
        start = select(
            Thing.id.label("root_id"),
            Thing.id.label("id"),
            Thing.status.label("status"),
            Thing.workspace_id.label("workspace_id"),
        ).where(Thing.workspace_id == self.workspace_id)
        if self.roots is not None:
            start = start.where(Thing.id.in_(self.roots))
        walk = start.cte("subtree" if self.roots is None else "subtree_of", recursive=True)
        child = aliased(Thing)
        # ``UNION``: a cycle in the table ends the walk (``things.tree``).
        # The workspace as the walk carries it (every row's is the start's,
        # held to the workspace): both halves of the index on
        # ``(workspace_id, parent_id)`` then come from the row walked from, so
        # SQLite looks children up by it instead of reading the whole
        # workspace for each row (10 s to 50 ms over 5,000 Things).
        return walk.union(
            select(walk.c.root_id, child.id, walk.c.status, walk.c.workspace_id).where(
                child.workspace_id == walk.c.workspace_id,
                child.parent_id == walk.c.id,
            )
        )

    def sums(self, total: Total, currency: str | None = None) -> CTE:
        """``(root_id, value)`` for each root with something to add up;
        ``value`` is NULL for a price total of several currencies (none
        asked for)."""

        cls_id, field_id = (total.found[0].id, total.found[1].id) if total.found else (None, None)
        key = (total.what, cls_id, field_id, currency)
        if key not in self._sums:
            self._sums[key] = self._sum(total, currency)
        return self._sums[key]

    def _sum(self, total: Total, currency: str | None) -> CTE:
        walk = self.closure()
        statement = (
            select(walk.c.root_id)
            .join(Thing, Thing.id == walk.c.id)
            .where(Thing.workspace_id == self.workspace_id, Thing.status == walk.c.status)
            .group_by(walk.c.root_id)
        )
        if total.what == "price":
            amount = func.sum(cost.cost(), type_=Numeric())
            statement = cost.with_purchases(statement).where(cost.costed())
            if currency is not None:
                statement = statement.where(cost.cost_currency() == currency)
                value = amount
            else:
                one = func.count(func.distinct(cost.cost_currency())) == 1
                value = case((one, amount), else_=None)
        elif total.what == "quantity":
            value = func.sum(Thing.quantity, type_=Numeric())
        else:
            assert total.found is not None
            cls, item = total.found
            statement = statement.join(
                ThingFieldValue,
                (ThingFieldValue.thing_id == Thing.id)
                & (ThingFieldValue.workspace_id == self.workspace_id)
                & (ThingFieldValue.field_id == item.id),
            ).where(ThingFieldValue.number_value.is_not(None), cls.carried(self.workspace_id))
            value = func.sum(ThingFieldValue.number_value * Thing.quantity, type_=Numeric())
        name = total.what if total.found is None else f"field_{total.found[1].id.hex}"
        if currency is not None:
            name += f"_in_{currency.encode().hex()}"
        return statement.add_columns(value.label("value")).cte(f"{walk.name}_{name}")


def _lines(rows: Iterable[tuple[str, Decimal, int]], first: str | None) -> str:
    """``107.00 EUR + 30.00 USD``: the Thing's own currency first, then
    those most Things are priced in."""

    ordered = sorted(rows, key=lambda row: (row[0] != first, -row[2], row[0]))
    return " + ".join(
        f"{Decimal(total).quantize(Decimal('0.01'))} {code}" for code, total, _n in ordered
    )


def _number_text(value: object) -> str:
    """``128``, ``2.5``: a sum without its trailing zeros."""

    return format(Decimal(str(value)).normalize(), "f")


async def column_values(
    db: AsyncSession,
    workspace_id: UUID,
    things: list[Thing],
    paths: list[str],
    catalog: Catalog,
) -> dict[UUID, dict[str, str | None]]:
    """Each Thing's value of each ``total(...)`` column of ``paths``, as a
    table shows it: ``1760.00 EUR`` (each currency, ``107.00 EUR + 30.00
    USD``), a number without trailing zeros; ``None`` where there is nothing
    to add up or the path names no total. One query per total."""

    out: dict[UUID, dict[str, str | None]] = {thing.id: dict.fromkeys(paths) for thing in things}
    if not things:
        return out
    own = {thing.id: thing.currency for thing in things}
    totals = Totals(workspace_id, tuple(own))
    for path in paths:
        total = total_of_path(catalog, path)
        if total is None:
            continue
        if total.what == "price":
            walk = totals.closure()
            rows = await db.execute(
                cost.with_purchases(
                    select(
                        walk.c.root_id,
                        cost.cost_currency(),
                        func.sum(cost.cost(), type_=Numeric()),
                        cost.counted(),
                    ).join(Thing, Thing.id == walk.c.id)
                )
                .where(
                    Thing.workspace_id == workspace_id,
                    Thing.status == walk.c.status,
                    cost.costed(),
                )
                .group_by(walk.c.root_id, cost.cost_currency())
            )
            by_root: dict[UUID, list[tuple[str, Decimal, int]]] = {}
            for root_id, code, amount, count in rows:
                by_root.setdefault(root_id, []).append((code, amount, count))
            for root_id, lines in by_root.items():
                out[root_id][path] = _lines(lines, own.get(root_id))
            continue
        sums = totals.sums(total)
        for root_id, value in await db.execute(select(sums.c.root_id, sums.c.value)):
            if value is not None:
                out[root_id][path] = _number_text(value)
    return out


def sort_keys(totals: Totals, total: Total) -> tuple[CTE, ColumnElement, ColumnElement, str]:
    """A ``sort:total(...)``'s joined sums and its ``(missing, value)`` keys,
    with how the value travels in a cursor: a price in whole cents, others as
    a number."""

    sums = totals.sums(total)
    missing = case((sums.c.value.is_(None), 1), else_=0)
    if total.what == "price":
        cents = func.coalesce(func.round(sums.c.value * 100, type_=Numeric()), 0)
        return sums, missing, cents, "cents"
    return sums, missing, func.coalesce(sums.c.value, 0), "number"


def total_key(total: Total) -> str:
    """What a ``total(...)`` term is about, however written (``compiler.term_key``)."""

    if total.found is not None:
        cls, item = total.found
        return f"total({cls.section or ref_key(cls.name)}.{ref_key(item.name)})"
    return f"total({total.what})"


__all__ = [
    "TOTAL_PATH",
    "Total",
    "Totals",
    "column_values",
    "is_total_path",
    "resolve_total",
    "sort_keys",
    "total_key",
    "total_of_path",
]
