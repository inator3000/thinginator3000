from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path, Query
from inator_backend_kit.context import OperationContext
from inator_backend_kit.dependency_error_responses import cursor_error_responses
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import (
    asset_ids,
    builtin,
    class_links,
    commands,
    field_values,
    queries,
    slot_queries,
    slots,
)
from app.contracts.things import (
    BuiltinBlock,
    ChildrenPolicy,
    DashboardOut,
    NextAssetIdOut,
    PlacesOut,
    PlaceTreeOut,
    SlotCandidatesOut,
    SlotOverrideIn,
    TagOut,
    ThingClassIn,
    ThingDeletedOut,
    ThingEventPageOut,
    ThingFieldValuesIn,
    ThingIn,
    ThingMoveIn,
    ThingOut,
    ThingPageOut,
    ThingPatch,
    ThingSlotIn,
    ThingSort,
    ThingStatus,
)
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["things"])


def _errors(*codes: str) -> dict:
    return application_error_responses(APPLICATION_ERROR_CATALOG, *codes)


@router.get(
    "/things",
    response_model=ThingPageOut,
    responses=cursor_error_responses(_errors(errors.FILTER_CONFLICT)),
)
async def list_things(
    q: str | None = Query(
        default=None,
        max_length=200,
        description=(
            "Matches name, manufacturer, model or serial number; an asset id "
            "(000-001, 000001 or 1) also matches that asset"
        ),
    ),
    parent_id: UUID | None = Query(
        default=None, description="Only the Things directly inside this one"
    ),
    top_level: bool = Query(default=False, description="Only the Things inside nothing"),
    within: UUID | None = Query(
        default=None, description="Only the Things anywhere inside this one"
    ),
    is_place: bool | None = None,
    status: ThingStatus | None = None,
    tag: str | None = Query(default=None, max_length=64),
    class_id: UUID | None = Query(default=None, description="Only the Things of this class"),
    slotted: bool | None = Query(
        default=None,
        description="true: only Things filling a slot of their parent; false: only the others",
    ),
    sort: ThingSort = ThingSort.NAME,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=2048),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_things(
        q=q,
        parent_id=parent_id,
        top_level=top_level,
        within=within,
        is_place=is_place,
        status=status,
        tag=tag,
        class_id=class_id,
        slotted=slotted,
        sort=sort,
        limit=limit,
        cursor=cursor,
        workspace=workspace,
        db=db,
    )


@router.post(
    "/things",
    response_model=ThingOut,
    status_code=201,
    responses=_errors(
        errors.PARENT_NOT_FOUND,
        errors.ASSET_ID_TAKEN,
        errors.CLASS_NOT_FOUND,
        errors.SLOT_NOT_IN_CLASS,
        errors.SLOT_FULL,
        errors.FIELD_NOT_APPLICABLE,
        errors.INVALID_NUMBER,
    ),
)
async def create_thing(
    payload: ThingIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.create_thing(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.get("/things/tags", response_model=list[TagOut])
async def list_tags(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_tags(workspace=workspace, db=db)


@router.get("/things/asset-ids/next", response_model=NextAssetIdOut)
async def next_asset_id(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The number a Thing created now without one named gets."""

    return await asset_ids.next_asset_id(workspace=workspace, db=db)


@router.get(
    "/things/by-asset/{asset}",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND),
)
async def get_thing_by_asset(
    asset: str = Path(max_length=32, description="000-001, 000001 or 1, as Homebox reads it"),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The Thing a printed label (``/a/000-001``) points at."""

    return await asset_ids.thing_by_asset(label=asset, workspace=workspace, db=db)


@router.get(
    "/things/{thing_id}", response_model=ThingOut, responses=_errors(errors.THING_NOT_FOUND)
)
async def get_thing(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.get_thing(thing_id=thing_id, workspace=workspace, db=db)


@router.patch(
    "/things/{thing_id}",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.ASSET_ID_TAKEN),
)
async def update_thing(
    thing_id: UUID,
    payload: ThingPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.update_thing(
        thing_id=thing_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/things/{thing_id}/move",
    response_model=ThingOut,
    responses=_errors(
        errors.THING_NOT_FOUND,
        errors.PARENT_NOT_FOUND,
        errors.MOVE_CYCLE,
        errors.SLOT_NOT_IN_CLASS,
        errors.SLOT_FULL,
    ),
)
async def move_thing(
    thing_id: UUID,
    payload: ThingMoveIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.move_thing(
        thing_id=thing_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}",
    response_model=ThingDeletedOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.HAS_CHILDREN),
)
async def delete_thing(
    thing_id: UUID,
    children: ChildrenPolicy | None = Query(
        default=None,
        description=(
            "Required when the Thing holds others: move them to its parent, or delete "
            "them with it. Without it such a delete answers 409 thing.has_children."
        ),
    ),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """Its photos and documents (and those of a deleted subtree) go with it."""

    return await commands.delete_thing(
        thing_id=thing_id,
        children=children,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
        store=store,
    )


@router.get(
    "/things/{thing_id}/events",
    response_model=ThingEventPageOut,
    responses=cursor_error_responses(_errors(errors.THING_NOT_FOUND)),
)
async def list_thing_events(
    thing_id: UUID,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, max_length=2048),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_events(
        thing_id=thing_id, limit=limit, cursor=cursor, workspace=workspace, db=db
    )


@router.delete(
    "/things/{thing_id}/events/{event_id}",
    status_code=204,
    responses=_errors(errors.THING_NOT_FOUND, errors.EVENT_NOT_FOUND),
)
async def delete_thing_event(
    thing_id: UUID,
    event_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Remove one history entry. The Thing itself does not change, and the
    delete is not recorded as a new entry."""

    await commands.delete_event(
        thing_id=thing_id,
        event_id=event_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get("/places", response_model=PlacesOut)
async def top_level_places(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.top_level_places(workspace=workspace, db=db)


@router.get("/places/tree", response_model=PlaceTreeOut)
async def place_tree(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.place_tree(workspace=workspace, db=db)


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.dashboard(workspace=workspace, db=db)


@router.post(
    "/things/{thing_id}/classes",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.CLASS_NOT_FOUND),
)
async def apply_class(
    thing_id: UUID,
    payload: ThingClassIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Apply a class after the Thing's others; applying one it carries changes nothing."""

    return await class_links.apply_class(
        thing_id=thing_id,
        class_id=payload.class_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/classes/{class_id}",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.CLASS_NOT_FOUND, errors.CLASS_NOT_APPLIED),
)
async def remove_class(
    thing_id: UUID,
    class_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Its values of the class's fields go; Things in its slots stay inside, slot cleared."""

    return await class_links.remove_class(
        thing_id=thing_id,
        class_id=class_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.post(
    "/things/{thing_id}/builtin/{block}",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND),
)
async def add_builtin_class(
    thing_id: UUID,
    block: BuiltinBlock,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Show a built-in class again, empty; one already shown changes nothing."""

    return await builtin.add_block(
        thing_id=thing_id,
        block_key=block,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/builtin/{block}",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.BUILTIN_NOT_SHOWN),
)
async def remove_builtin_class(
    thing_id: UUID,
    block: BuiltinBlock,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Clear the built-in class's values (quantity back to 1) and hide it.

    A later create or patch that writes a value into a hidden one shows it again.
    """

    return await builtin.remove_block(
        thing_id=thing_id,
        block_key=block,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/things/{thing_id}/fields",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.FIELD_NOT_APPLICABLE, errors.INVALID_NUMBER),
)
async def set_field_values(
    thing_id: UUID,
    payload: ThingFieldValuesIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await field_values.set_values(
        thing_id=thing_id,
        values=payload.values,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/things/{thing_id}/slot",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_FULL),
)
async def set_slot(
    thing_id: UUID,
    payload: ThingSlotIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Put the Thing in one of its parent's slots, or (``null``) just inside it."""

    return await slots.set_slot(
        thing_id=thing_id,
        slot_field_id=payload.slot_field_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/things/{thing_id}/slots/{field_id}",
    response_model=ThingOut,
    responses=_errors(
        errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_MAX_BELOW_COUNT
    ),
)
async def set_slot_override(
    thing_id: UUID,
    field_id: UUID,
    payload: SlotOverrideIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """This Thing's own min/max for one of its slots (the class's stay as they are)."""

    return await slots.set_override(
        thing_id=thing_id,
        field_id=field_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/slots/{field_id}",
    response_model=ThingOut,
    responses=_errors(
        errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_MAX_BELOW_COUNT
    ),
)
async def clear_slot_override(
    thing_id: UUID,
    field_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Back to the class's min/max."""

    return await slots.set_override(
        thing_id=thing_id,
        field_id=field_id,
        payload=None,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get(
    "/things/{thing_id}/slots/{field_id}/candidates",
    response_model=SlotCandidatesOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS),
)
async def slot_candidates(
    thing_id: UUID,
    field_id: UUID,
    q: str | None = Query(default=None, max_length=200),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Things that could fill the slot, the accepted class first (50 of each group)."""

    return await slot_queries.candidates(
        thing_id=thing_id, field_id=field_id, q=q, workspace=workspace, db=db
    )
