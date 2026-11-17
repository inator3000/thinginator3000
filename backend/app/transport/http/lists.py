"""Routes of lists: every member reads them, owners and editors change them."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.lists import commands, reservations, shares
from app.contracts.bulk import BulkOut, ListItemsBulkIn
from app.contracts.lists import (
    ListDeletedOut,
    ListIn,
    ListItemIn,
    ListItemOut,
    ListItemPatch,
    ListItemRemovedOut,
    ListItemsOut,
    ListListOut,
    ListOrderIn,
    ListOrderOut,
    ListOut,
    ListPatch,
    ListReservationsOut,
    ListShareOut,
    ListSort,
    ThingListsOut,
)
from app.contracts.things import SortDirection
from app.transport.dependencies import (
    SECURITY,
    get_db,
    get_thing_context,
    mutation_uow_factory,
)
from app.transport.http_errors import error_responses

router = APIRouter(tags=["lists"])


@router.get("/lists", response_model=ListListOut)
async def list_lists(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's lists of its Things, dynamic and static, by name."""

    return await commands.list_lists(workspace=workspace, db=db)


@router.post(
    "/lists",
    response_model=ListOut,
    status_code=201,
    responses=error_responses(
        errors.LIST_NAME_TAKEN,
        errors.LIST_LIMIT,
        errors.LIST_STATIC_FILTERS,
        errors.LIST_MANUAL_SORT,
        errors.THING_NOT_FOUND,
    ),
)
async def create_list(
    payload: ListIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A dynamic list: a search, its filters, rows, cards or a table with its
    columns, and a sort. A static list: no search or filters, the Things put
    in it later, in its own order (``sort: manual``) unless another is named.
    Under a name the workspace's lists do not have yet (any case)."""

    return await commands.create_list(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/lists/{list_id}", response_model=ListOut, responses=error_responses(errors.LIST_NOT_FOUND)
)
async def get_list(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.get_list(list_id=list_id, workspace=workspace, db=db)


@router.patch(
    "/lists/{list_id}",
    response_model=ListOut,
    responses=error_responses(
        errors.LIST_NOT_FOUND,
        errors.LIST_NAME_TAKEN,
        errors.LIST_STATIC_FILTERS,
        errors.LIST_MANUAL_SORT,
        errors.LIST_RESERVATIONS_STATIC,
        errors.THING_NOT_FOUND,
    ),
)
async def update_list(
    list_id: UUID,
    payload: ListPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Renames the list or saves another state into it: only the fields sent
    change. A list keeps its kind."""

    return await commands.update_list(
        list_id=list_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/lists/{list_id}",
    response_model=ListDeletedOut,
    responses=error_responses(errors.LIST_NOT_FOUND),
)
async def delete_list(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The list goes; the Things in it stay as they are."""

    return await commands.delete_list(
        list_id=list_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get(
    "/lists/{list_id}/items",
    response_model=ListItemsOut,
    responses=error_responses(
        errors.LIST_NOT_FOUND,
        errors.LIST_NOT_STATIC,
        errors.FIELDS_INVALID,
        errors.SORT_FIELD_INVALID,
        errors.SORT_CONFLICT,
    ),
)
async def list_items(
    list_id: UUID,
    fields: list[str] | None = Query(
        default=None,
        description=(
            "Class fields whose values each Thing carries in fields, as on GET /things: "
            "fields=server.ram&fields=server.cpu"
        ),
    ),
    sort: ListSort | None = Query(
        default=None,
        description="Another sort than the list's, for this once: manual or a sort of GET /things",
    ),
    sort_field: str | None = Query(default=None, max_length=401),
    direction: SortDirection | None = Query(default=None),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Every Thing a static list holds, with its note, in the list's sort
    (or in ``sort``, with its ``sort_field`` and ``direction``)."""

    return await commands.list_items(
        list_id=list_id,
        fields=fields,
        sort=str(sort) if sort is not None else None,
        sort_field=sort_field,
        direction=direction.value if direction else None,
        workspace=workspace,
        db=db,
    )


@router.post(
    "/lists/{list_id}/items",
    response_model=ListItemOut,
    status_code=201,
    responses=error_responses(
        errors.LIST_NOT_FOUND,
        errors.LIST_NOT_STATIC,
        errors.LIST_ITEM_EXISTS,
        errors.LIST_ITEM_LIMIT,
        errors.THING_NOT_FOUND,
    ),
)
async def add_list_item(
    list_id: UUID,
    payload: ListItemIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Puts a Thing in a static list, last, with an optional note."""

    return await commands.add_item(
        list_id=list_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/lists/{list_id}/items:bulk",
    response_model=BulkOut,
    responses=error_responses(errors.LIST_NOT_FOUND, errors.LIST_NOT_STATIC),
)
async def add_list_items(
    list_id: UUID,
    payload: ListItemsBulkIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Puts up to 200 Things in a static list, last, in the order named, each
    as ``POST /lists/{id}/items`` puts one, in its own transaction. One the
    list holds already is ``unchanged`` (its note stays); one the workspace
    does not have, or the list has no room for, fails alone
    (thing.not_found, list.item_limit)."""

    return await commands.add_items(
        list_id=list_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.patch(
    "/lists/{list_id}/items/{thing_id}",
    response_model=ListItemOut,
    responses=error_responses(
        errors.LIST_NOT_FOUND, errors.LIST_NOT_STATIC, errors.LIST_ITEM_NOT_FOUND
    ),
)
async def update_list_item(
    list_id: UUID,
    thing_id: UUID,
    payload: ListItemPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Another note for the Thing in this list; blank or ``null``: none."""

    return await commands.update_item(
        list_id=list_id,
        thing_id=thing_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/lists/{list_id}/items/{thing_id}",
    response_model=ListItemRemovedOut,
    responses=error_responses(
        errors.LIST_NOT_FOUND, errors.LIST_NOT_STATIC, errors.LIST_ITEM_NOT_FOUND
    ),
)
async def remove_list_item(
    list_id: UUID,
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Takes the Thing out of the list; the Thing stays."""

    return await commands.remove_item(
        list_id=list_id,
        thing_id=thing_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


_SHARE_ERRORS = (errors.LIST_NOT_FOUND, errors.WORKSPACE_EDITOR_REQUIRED)


@router.get(
    "/lists/{list_id}/share",
    response_model=ListShareOut,
    responses=error_responses(*_SHARE_ERRORS, errors.LIST_NOT_SHARED),
)
async def get_list_share(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The list's public link, for owners and editors; a viewer sees only
    ``shared`` on the list."""

    return await shares.get_share(list_id, workspace, db, SECURITY.secret)


@router.put(
    "/lists/{list_id}/share",
    response_model=ListShareOut,
    responses=error_responses(*_SHARE_ERRORS),
)
async def share_list(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Turns the list's public link on: anyone holding it reads the list's
    name and its Things' names, statuses, covers and notes, without an
    account. A list that has one keeps it."""

    return await shares.share_on(list_id, workspace, db, mutation_uow_factory(db), SECURITY.secret)


@router.post(
    "/lists/{list_id}/share/regenerate",
    response_model=ListShareOut,
    responses=error_responses(*_SHARE_ERRORS, errors.LIST_NOT_SHARED),
)
async def regenerate_list_share(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A new link in place of the list's link; the old one stops working at once."""

    return await shares.regenerate(
        list_id, workspace, db, mutation_uow_factory(db), SECURITY.secret
    )


@router.delete(
    "/lists/{list_id}/share",
    status_code=204,
    response_class=Response,
    responses=error_responses(*_SHARE_ERRORS),
)
async def unshare_list(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Turns the list's public link off; it stops working at once."""

    await shares.share_off(list_id, workspace, db, mutation_uow_factory(db))
    return Response(status_code=204)


@router.get(
    "/lists/{list_id}/reservations",
    response_model=ListReservationsOut,
    responses=error_responses(errors.LIST_NOT_FOUND),
)
async def get_list_reservations(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """What visitors of the list's link reserved: each reservation, with
    the name a visitor gave, in ``shown`` mode; only how many in
    ``surprise`` mode, for every member alike."""

    return await reservations.list_reservations(list_id, workspace, db)


@router.delete(
    "/lists/{list_id}/reservations/{reservation_id}",
    status_code=204,
    response_class=Response,
    responses=error_responses(errors.LIST_NOT_FOUND, errors.RESERVATION_NOT_FOUND),
)
async def remove_list_reservation(
    list_id: UUID,
    reservation_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """One reservation gone: its Thing is free to reserve again."""

    await reservations.remove_reservation(
        list_id, reservation_id, workspace, db, mutation_uow_factory(db)
    )
    return Response(status_code=204)


@router.delete(
    "/lists/{list_id}/reservations",
    status_code=204,
    response_class=Response,
    responses=error_responses(errors.LIST_NOT_FOUND),
)
async def clear_list_reservations(
    list_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Every reservation of the list gone."""

    await reservations.clear_reservations(list_id, workspace, db, mutation_uow_factory(db))
    return Response(status_code=204)


@router.put(
    "/lists/{list_id}/order",
    response_model=ListOrderOut,
    responses=error_responses(
        errors.LIST_NOT_FOUND, errors.LIST_NOT_STATIC, errors.LIST_ORDER_STALE
    ),
)
async def reorder_list(
    list_id: UUID,
    payload: ListOrderIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The static list's own order: every Thing it holds, each once. An
    order naming other Things than it holds now is refused (list.order_stale)."""

    return await commands.reorder_items(
        list_id=list_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get(
    "/things/{thing_id}/lists",
    response_model=ThingListsOut,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def lists_of_thing(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The static lists the Thing is in, by name."""

    return await commands.lists_of_thing(thing_id=thing_id, workspace=workspace, db=db)
