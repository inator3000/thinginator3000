"""A workspace's lists: listing, creating, changing and deleting them, and
the Things a static list holds, in its own order, each with a note.

``static_list_items`` reads a static list's Things knowing only its
workspace, not who asks: a later public link to a list (a wishlist) can
show them the same way once it has found the list by its link.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import ApplicationError
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import bulk, errors, stored_searches, thing_query
from app.application.things import presenters, tree
from app.application.things.queries import checked_fields, get_owned_thing, order_by, thing_order
from app.contracts.bulk import BulkOut, BulkOutcome, ListItemsBulkIn
from app.contracts.lists import (
    MANUAL,
    MAX_ITEMS,
    ListDeletedOut,
    ListIn,
    ListItemIn,
    ListItemOut,
    ListItemPatch,
    ListItemRemovedOut,
    ListItemsOut,
    ListKind,
    ListListOut,
    ListOrderIn,
    ListOrderOut,
    ListOut,
    ListPatch,
    ReservationMode,
    ThingListRefOut,
    ThingListsOut,
    ViewMode,
    shown_pins,
)
from app.contracts.things import SortDirection, ThingSort
from app.ports.persistence import UnitOfWorkFactory
from db.models import ListItem, ListShare, Thing, ThingList, name_key, utc_now

MAX_LISTS = 100


@dataclass(frozen=True)
class ListSortChoice:
    """A static list's sort: ``manual`` (its own order) or a Things sort."""

    sort: str
    sort_field: str | None = None
    direction: str | None = None


_STATE = (
    "q",
    "status",
    "place_id",
    "tag",
    "view",
    "columns",
    "pins",
    "sort",
    "sort_field",
    "direction",
)
_FILTERS = ("q", "status", "place_id", "tag")


def _out(the_list: ThingList, item_count: int | None, shared: bool) -> ListOut:
    return ListOut.model_validate(
        {
            "id": the_list.id,
            "kind": the_list.kind,
            "name": the_list.name,
            "description": the_list.description,
            **{name: getattr(the_list, name) for name in _STATE},
            "item_count": item_count if the_list.kind == ListKind.STATIC else None,
            "shared": shared,
            "reservations": the_list.reservations,
            "created_at": the_list.created_at,
            "updated_at": the_list.updated_at,
        }
    )


async def _owned(
    db: AsyncSession, workspace_id: UUID, list_id: UUID, *, for_update: bool = True
) -> ThingList:
    return await workspace_owned_row_or_error(
        db,
        ThingList,
        list_id,
        workspace_id,
        error_factory=lambda _detail: errors.list_not_found(),
        detail="List not found",
        for_update=for_update,
    )


async def _owned_static(
    db: AsyncSession, workspace_id: UUID, list_id: UUID, *, for_update: bool = True
) -> ThingList:
    # Locked for a change: what a list holds and in which order changes one request at a time.
    the_list = await _owned(db, workspace_id, list_id, for_update=for_update)
    if the_list.kind != ListKind.STATIC:
        raise errors.list_not_static()
    return the_list


async def _item_count(db: AsyncSession, list_id: UUID) -> int:
    return (await db.execute(select(func.count()).where(ListItem.list_id == list_id))).scalar_one()


async def _shared(db: AsyncSession, list_id: UUID) -> bool:
    found = await db.execute(select(ListShare.list_id).where(ListShare.list_id == list_id))
    return found.scalar_one_or_none() is not None


async def _name_free(
    db: AsyncSession, workspace_id: UUID, name: str, own_id: UUID | None = None
) -> None:
    taken = (
        await db.execute(
            select(ThingList.id).where(
                ThingList.workspace_id == workspace_id, ThingList.name_key == name_key(name)
            )
        )
    ).scalar_one_or_none()
    if taken is not None and taken != own_id:
        raise errors.list_name_taken()


async def _place_exists(db: AsyncSession, workspace_id: UUID, place_id: UUID | None) -> None:
    # Another workspace's Thing answers like one that never existed.
    if place_id is not None:
        await get_owned_thing(db, workspace_id, place_id)


def _check_kind(the_list: ThingList) -> None:
    if the_list.kind == ListKind.STATIC:
        if the_list.q or any(getattr(the_list, name) is not None for name in _FILTERS[1:]):
            raise errors.list_static_filters()
    elif the_list.sort == MANUAL:
        raise errors.list_manual_sort()
    _check_no_list_term(the_list.q)


def _check_no_list_term(q: str) -> None:
    """A list's search names no list (``list:``): a list of lists could loop.
    A search that does not read is left as it was saved before."""

    try:
        node = thing_query.parse(q)
    except thing_query.QueryError:
        return
    for item in thing_query.walk(node) if node is not None else ():
        if (
            isinstance(item, thing_query.Condition)
            and len(item.key) == 1
            and thing_query.KEYS.get(item.key[0].casefold()) == "list"
        ):
            raise errors.query_invalid(
                "A list's search cannot name a list (list:)", item.span.start, item.span.end
            )


def view_from_search(the_list: ThingList) -> None:
    """A search's ``layout:`` term is its list's view: a ``view`` written beside
    one that says another gives way to it, so the Things page, the Lists page
    and the public link all show the list as its search says. A search that
    does not read, or names no layout, leaves the view as sent."""

    try:
        layout = thing_query.layout_of(thing_query.parse(the_list.q))
    except thing_query.QueryError:
        return
    if layout is not None:
        # The tree is the first view, which a list keeps as ``rows``.
        the_list.view = ViewMode.ROWS if layout == "tree" else ViewMode(layout)


async def _check_search(db: AsyncSession, workspace_id: UUID, q: str) -> None:
    """A search sent to be saved reads, as the list's page will read it: its
    terms and its own sort. Naming a class or field the workspace has none of
    is no reason to refuse it (one of that name may be made, as a class
    renamed may come back); the list's page says so meanwhile. One saved
    before that no longer reads is left alone until it is changed."""

    if not q:
        return
    try:
        query = await thing_query.read(db, workspace_id, q)
        query.condition()
        query.sorts()
    except thing_query.NameNotFound:
        return
    except thing_query.QueryError as error:
        raise errors.query_invalid(error.message, error.start, error.end) from None


async def _flush(db: AsyncSession) -> None:
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        # Another request took the name first.
        raise errors.list_name_taken() from None


async def list_lists(workspace: OperationContext, db: AsyncSession) -> ListListOut:
    workspace_id = workspace.workspace_id
    lists = (
        await db.execute(
            select(ThingList)
            .where(ThingList.workspace_id == workspace_id)
            .order_by(ThingList.name_key, ThingList.id)
        )
    ).scalars()
    counts = dict(
        (
            await db.execute(
                select(ListItem.list_id, func.count())
                .where(ListItem.workspace_id == workspace_id)
                .group_by(ListItem.list_id)
            )
        ).all()
    )
    shared = set(
        (
            await db.execute(
                select(ListShare.list_id).where(ListShare.workspace_id == workspace_id)
            )
        ).scalars()
    )
    return ListListOut(items=[_out(one, counts.get(one.id, 0), one.id in shared) for one in lists])


async def get_list(list_id: UUID, workspace: OperationContext, db: AsyncSession) -> ListOut:
    the_list = await _owned(db, workspace.workspace_id, list_id, for_update=False)
    return _out(the_list, await _item_count(db, the_list.id), await _shared(db, the_list.id))


async def create_list(
    payload: ListIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # A rename under way (``stored_searches``) sees this list's search, or
        # is done before it is read; an edit has the list's row lock for that.
        await tree.lock_tree(db, workspace_id)
        held = (
            await db.execute(select(func.count()).where(ThingList.workspace_id == workspace_id))
        ).scalar_one()
        if held >= MAX_LISTS:
            raise errors.list_limit(MAX_LISTS)
        await _name_free(db, workspace_id, payload.name)
        the_list = ThingList(
            workspace_id=workspace_id,
            kind=payload.kind,
            name=payload.name,
            description=payload.description,
        )
        for name in _STATE:
            setattr(the_list, name, getattr(payload, name))
        _check_kind(the_list)
        await _check_search(db, workspace_id, the_list.q)
        view_from_search(the_list)
        await _place_exists(db, workspace_id, payload.place_id)
        db.add(the_list)
        await _flush(db)
        await db.refresh(the_list)
        result = _out(the_list, 0, False)
        await uow.commit()
        return result


async def update_list(
    list_id: UUID,
    payload: ListPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        sent = payload.model_fields_set
        names = None
        if "name" in sent:
            # The searches naming the list take its new name, under the lock
            # every rename takes first (``stored_searches``).
            await tree.lock_tree(db, workspace_id)
            names = await stored_searches.names_of(db, workspace_id)
        the_list = await _owned(db, workspace_id, list_id)
        if "name" in sent and payload.name is not None:
            await _name_free(db, workspace_id, payload.name, the_list.id)
            the_list.name = payload.name
        if "description" in sent:
            the_list.description = payload.description
        if "reservations" in sent:
            if the_list.kind != ListKind.STATIC and payload.reservations != ReservationMode.OFF:
                raise errors.list_reservations_static()
            the_list.reservations = payload.reservations
        saved_q = the_list.q
        for name in _STATE:
            if name in sent:
                setattr(the_list, name, getattr(payload, name))
        # Columns sent alone take the pins they leave out; pins sent alone
        # keep only the list's columns.
        the_list.pins = shown_pins(list(the_list.columns or []), list(the_list.pins or []))
        # A sort sent alone takes its own field and direction, not the old sort's.
        if "sort" in sent and "sort_field" not in sent:
            the_list.sort_field = None
        if "sort" in sent and "direction" not in sent:
            the_list.direction = None
        _check_kind(the_list)
        if the_list.q != saved_q:
            await _check_search(db, workspace_id, the_list.q)
        if "q" in sent or "view" in sent:
            view_from_search(the_list)
        if "place_id" in sent:
            await _place_exists(db, workspace_id, payload.place_id)
        await _flush(db)
        if names is not None:
            await stored_searches.follow_renames(db, workspace_id, names)
        await db.refresh(the_list)
        result = _out(the_list, await _item_count(db, the_list.id), await _shared(db, the_list.id))
        await uow.commit()
        return result


async def delete_list(
    list_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListDeletedOut:
    async with uow_factory() as uow:
        the_list = await _owned(db, workspace.workspace_id, list_id)
        # Its items go with it (the foreign key's cascade); the Things stay.
        await db.delete(the_list)
        await uow.commit()
        return ListDeletedOut(id=list_id)


async def static_list_items(
    db: AsyncSession,
    workspace_id: UUID,
    the_list: ThingList,
    field_paths: list[str],
    sort: ListSortChoice | None = None,
) -> ListItemsOut:
    """Every Thing of a static list, in its sort (or in ``sort``, a sort
    asked for this once), in a fixed number of statements however many it
    holds."""

    sort = sort or ListSortChoice(the_list.sort, the_list.sort_field, the_list.direction)

    statement = (
        select(ListItem, Thing)
        .join(
            Thing,
            (Thing.id == ListItem.thing_id) & (Thing.workspace_id == ListItem.workspace_id),
        )
        .where(ListItem.workspace_id == workspace_id, ListItem.list_id == the_list.id)
        .options(selectinload(Thing.tags))
    )
    if sort.sort == MANUAL:
        if sort.sort_field is not None or sort.direction is not None:
            raise errors.sort_field_invalid()
        statement = statement.order_by(ListItem.position, ListItem.id)
    else:
        order = await thing_order(
            db,
            workspace_id,
            ThingSort(sort.sort),
            SortDirection(sort.direction) if sort.direction else None,
            sort.sort_field,
        )
        statement = statement.order_by(*order_by(order))
    rows = list((await db.execute(statement)).all())
    things = await presenters.summaries(db, workspace_id, [thing for _, thing in rows], field_paths)
    # Its place in the list's own order, counted: a Thing deleted takes its
    # item with it (the foreign key's cascade) and leaves a gap in the stored ones.
    places = {
        item.id: place
        for place, item in enumerate(sorted((item for item, _ in rows), key=_in_order))
    }
    return ListItemsOut(
        items=[
            _item_out(item, summary, places[item.id])
            for (item, _thing), summary in zip(rows, things, strict=True)
        ],
        total=len(rows),
    )


def _in_order(item: ListItem) -> tuple:
    return item.position, item.id


def _item_out(item: ListItem, summary: dict, place: int) -> ListItemOut:
    return ListItemOut.model_validate(
        {
            "thing": summary,
            "note": item.note,
            "position": place,
            "added_at": item.created_at,
        }
    )


async def list_items(
    list_id: UUID,
    fields: list[str] | None,
    sort: str | None,
    sort_field: str | None,
    direction: str | None,
    workspace: OperationContext,
    db: AsyncSession,
) -> ListItemsOut:
    """The list's Things in its own sort, or in ``sort`` (with its
    ``sort_field`` and ``direction``) for this once; those two alone are refused."""

    if sort is None and (sort_field is not None or direction is not None):
        raise errors.sort_field_invalid()
    choice = ListSortChoice(sort, sort_field, direction) if sort is not None else None
    field_paths = checked_fields(fields)
    workspace_id = workspace.workspace_id
    the_list = await _owned_static(db, workspace_id, list_id, for_update=False)
    return await static_list_items(db, workspace_id, the_list, field_paths, choice)


async def _item(db: AsyncSession, list_id: UUID, thing_id: UUID) -> ListItem:
    item = (
        await db.execute(
            select(ListItem).where(ListItem.list_id == list_id, ListItem.thing_id == thing_id)
        )
    ).scalar_one_or_none()
    if item is None:
        raise errors.list_item_not_found()
    return item


async def _one_out(db: AsyncSession, workspace_id: UUID, item: ListItem) -> ListItemOut:
    thing = await get_owned_thing(db, workspace_id, item.thing_id)
    (summary,) = await presenters.summaries(db, workspace_id, [thing], [])
    before = (
        await db.execute(
            select(func.count()).where(
                ListItem.list_id == item.list_id,
                (ListItem.position < item.position)
                | ((ListItem.position == item.position) & (ListItem.id < item.id)),
            )
        )
    ).scalar_one()
    return _item_out(item, summary, before)


def _touch(the_list: ThingList) -> None:
    # What a static list holds is part of it: a change to its Things changes it.
    the_list.updated_at = utc_now()


async def add_item(
    list_id: UUID,
    payload: ListItemIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListItemOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        the_list = await _owned_static(db, workspace_id, list_id)
        await get_owned_thing(db, workspace_id, payload.thing_id)
        held, last = (
            await db.execute(
                select(func.count(), func.max(ListItem.position)).where(
                    ListItem.list_id == the_list.id
                )
            )
        ).one()
        if (
            await db.execute(
                select(ListItem.id).where(
                    ListItem.list_id == the_list.id, ListItem.thing_id == payload.thing_id
                )
            )
        ).scalar_one_or_none() is not None:
            raise errors.list_item_exists()
        if held >= MAX_ITEMS:
            raise errors.list_item_limit(MAX_ITEMS)
        # Put in last, after everything it already holds.
        item = ListItem(
            workspace_id=workspace_id,
            list_id=the_list.id,
            thing_id=payload.thing_id,
            position=0 if last is None else last + 1,
            note=payload.note,
        )
        try:
            # Added inside the savepoint: opening one flushes what is pending.
            async with db.begin_nested():
                db.add(item)
                _touch(the_list)
                await db.flush()
        except IntegrityError:
            # Deleted by another request since it was read above: its key is
            # gone with it, and the Thing is not found as if it were already.
            await get_owned_thing(db, workspace_id, payload.thing_id)
            raise
        await db.refresh(item)
        result = await _one_out(db, workspace_id, item)
        await uow.commit()
        return result


async def add_items(
    list_id: UUID,
    payload: ListItemsBulkIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> BulkOut:
    """Each Thing through ``add_item``, in its own transaction: one the list
    holds already is ``unchanged``, one it has no room for or the workspace
    does not have fails alone. A list that is not there, or not static, is the
    request's failure: nothing is tried."""

    await _owned_static(db, workspace.workspace_id, list_id, for_update=False)

    async def one(thing_id: UUID) -> BulkOutcome:
        try:
            await add_item(
                list_id=list_id,
                payload=ListItemIn(thing_id=thing_id, note=payload.note),
                workspace=workspace,
                db=db,
                uow_factory=uow_factory,
            )
        except ApplicationError as error:
            if error.code == errors.LIST_ITEM_EXISTS:
                return BulkOutcome.UNCHANGED
            raise
        return BulkOutcome.DONE

    return bulk.summed(await bulk.each(payload.thing_ids, one))


async def update_item(
    list_id: UUID,
    thing_id: UUID,
    payload: ListItemPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListItemOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        the_list = await _owned_static(db, workspace_id, list_id)
        item = await _item(db, the_list.id, thing_id)
        item.note = payload.note
        _touch(the_list)
        await db.flush()
        result = await _one_out(db, workspace_id, item)
        await uow.commit()
        return result


async def remove_item(
    list_id: UUID,
    thing_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListItemRemovedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        the_list = await _owned_static(db, workspace_id, list_id)
        item = await _item(db, the_list.id, thing_id)
        position = item.position
        await db.delete(item)
        await db.flush()
        # The ones after it move up: the positions stay 0, 1, 2…
        await db.execute(
            update(ListItem)
            .where(ListItem.list_id == the_list.id, ListItem.position > position)
            .values(position=ListItem.position - 1)
            .execution_options(synchronize_session=False)
        )
        _touch(the_list)
        await uow.commit()
        return ListItemRemovedOut(list_id=list_id, thing_id=thing_id)


async def reorder_items(
    list_id: UUID,
    payload: ListOrderIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ListOrderOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        the_list = await _owned_static(db, workspace_id, list_id)
        items = {
            item.thing_id: item
            for item in (
                await db.execute(select(ListItem).where(ListItem.list_id == the_list.id))
            ).scalars()
        }
        # An order made before another member added or removed a Thing is refused, not guessed at.
        if set(items) != set(payload.thing_ids):
            raise errors.list_order_stale()
        for position, thing_id in enumerate(payload.thing_ids):
            items[thing_id].position = position
        _touch(the_list)
        await uow.commit()
        return ListOrderOut(thing_ids=payload.thing_ids)


async def lists_of_thing(
    thing_id: UUID, workspace: OperationContext, db: AsyncSession
) -> ThingListsOut:
    workspace_id = workspace.workspace_id
    await get_owned_thing(db, workspace_id, thing_id)
    rows = (
        await db.execute(
            select(ThingList.id, ThingList.name)
            .join(
                ListItem,
                (ListItem.list_id == ThingList.id)
                & (ListItem.workspace_id == ThingList.workspace_id),
            )
            .where(ThingList.workspace_id == workspace_id, ListItem.thing_id == thing_id)
            .order_by(ThingList.name_key, ThingList.id)
        )
    ).all()
    return ThingListsOut(items=[ThingListRefOut(id=row.id, name=row.name) for row in rows])
