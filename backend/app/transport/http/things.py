from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from inator_backend_kit.dependency_error_responses import cursor_error_responses
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import commands, queries
from app.contracts.things import (
    ChildrenPolicy,
    DashboardOut,
    PlacesOut,
    PlaceTreeOut,
    TagOut,
    ThingDeletedOut,
    ThingEventPageOut,
    ThingIn,
    ThingMoveIn,
    ThingOut,
    ThingPageOut,
    ThingPatch,
    ThingSort,
    ThingStatus,
)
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
        description="Matches name, manufacturer, model or serial number",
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
    responses=_errors(errors.PARENT_NOT_FOUND),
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
    "/things/{thing_id}", response_model=ThingOut, responses=_errors(errors.THING_NOT_FOUND)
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
    responses=_errors(errors.THING_NOT_FOUND, errors.PARENT_NOT_FOUND, errors.MOVE_CYCLE),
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
):
    return await commands.delete_thing(
        thing_id=thing_id,
        children=children,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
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
