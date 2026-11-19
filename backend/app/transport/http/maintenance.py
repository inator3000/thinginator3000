"""A Thing's maintenance entries: planned, done and skipped, with what they
cost, and the series that repeat them."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from inator_backend_kit.dependency_error_responses import cursor_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.maintenance import commands, queries
from app.application.maintenance import workspace as workspace_maintenance
from app.contracts.maintenance import (
    MaintenanceDeletedOut,
    MaintenanceDoneIn,
    MaintenanceDoneOut,
    MaintenanceIn,
    MaintenanceListOut,
    MaintenanceOut,
    MaintenancePatch,
    MaintenanceSeriesOut,
    MaintenanceSeriesPatch,
    MaintenanceSkipIn,
    MaintenanceSkippedOut,
    MaintenanceSummaryOut,
    WorkspaceMaintenancePageOut,
)
from app.contracts.query_text import QueryText
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["maintenance"])


@router.get(
    "/things/{thing_id}/maintenance",
    response_model=MaintenanceListOut,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def list_maintenance(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.list_maintenance(thing_id, workspace, db)


@router.post(
    "/things/{thing_id}/maintenance",
    response_model=MaintenanceOut,
    status_code=201,
    responses=error_responses(
        errors.THING_NOT_FOUND, errors.MAINTENANCE_LIMIT, errors.MAINTENANCE_SERIES_LIMIT
    ),
)
async def add_maintenance(
    thing_id: UUID,
    payload: MaintenanceIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.add_entry(thing_id, payload, workspace, db, mutation_uow_factory(db))


@router.patch(
    "/things/{thing_id}/maintenance/{entry_id}",
    response_model=MaintenanceOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.MAINTENANCE_NOT_FOUND,
        errors.MAINTENANCE_NOT_OPEN,
        errors.MAINTENANCE_LIMIT,
        errors.MAINTENANCE_SERIES_OPEN_EXISTS,
    ),
)
async def update_maintenance(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenancePatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.update_entry(
        thing_id, entry_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.delete(
    "/things/{thing_id}/maintenance/{entry_id}",
    response_model=MaintenanceDeletedOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.MAINTENANCE_NOT_FOUND),
)
async def delete_maintenance(
    thing_id: UUID,
    entry_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.remove_entry(thing_id, entry_id, workspace, db, mutation_uow_factory(db))


@router.post(
    "/things/{thing_id}/maintenance/{entry_id}/done",
    response_model=MaintenanceDoneOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.MAINTENANCE_NOT_FOUND,
        errors.MAINTENANCE_NOT_OPEN,
        errors.MAINTENANCE_LIMIT,
    ),
)
async def mark_maintenance_done(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenanceDoneIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.mark_done(
        thing_id, entry_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.post(
    "/things/{thing_id}/maintenance/{entry_id}/skip",
    response_model=MaintenanceSkippedOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.MAINTENANCE_NOT_FOUND,
        errors.MAINTENANCE_NOT_OPEN,
        errors.MAINTENANCE_NOT_REPEATING,
        errors.MAINTENANCE_LIMIT,
    ),
)
async def skip_maintenance(
    thing_id: UUID,
    entry_id: UUID,
    payload: MaintenanceSkipIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.skip_entry(
        thing_id, entry_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.patch(
    "/things/{thing_id}/maintenance-series/{series_id}",
    response_model=MaintenanceSeriesOut,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.MAINTENANCE_SERIES_NOT_FOUND,
        errors.MAINTENANCE_SERIES_OPEN_EXISTS,
        errors.MAINTENANCE_LIMIT,
    ),
)
async def update_maintenance_series(
    thing_id: UUID,
    series_id: UUID,
    payload: MaintenanceSeriesPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.update_series(
        thing_id, series_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.delete(
    "/things/{thing_id}/maintenance-series/{series_id}",
    response_model=MaintenanceDeletedOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.MAINTENANCE_SERIES_NOT_FOUND),
)
async def delete_maintenance_series(
    thing_id: UUID,
    series_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.remove_series(
        thing_id, series_id, workspace, db, mutation_uow_factory(db)
    )


_TODAY = Query(
    description=(
        "The reader's calendar day: what is overdue counts from it. A day further than "
        "one from the server's UTC day reads as the nearest such day."
    )
)


@router.get(
    "/maintenance",
    response_model=WorkspaceMaintenancePageOut,
    responses=cursor_error_responses(error_responses(errors.THING_NOT_FOUND)),
)
async def list_workspace_maintenance(
    view: workspace_maintenance.View = "upcoming",
    due: workspace_maintenance.Due = "all",
    q: Annotated[QueryText | None, Query(max_length=200)] = None,
    place_id: UUID | None = None,
    tag: Annotated[QueryText | None, Query(max_length=100)] = None,
    repeating: bool | None = None,
    from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
    today: Annotated[date | None, _TODAY] = None,
    cursor: str | None = Query(default=None, max_length=2048),
    limit: int = Query(default=50, ge=1, le=200),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await workspace_maintenance.list_workspace(
        workspace,
        db,
        view=view,
        due=due,
        q=q,
        place_id=place_id,
        tag=tag,
        repeating=repeating,
        from_=from_,
        to=to,
        today=today,
        cursor=cursor,
        limit=limit,
    )


@router.get("/maintenance/summary", response_model=MaintenanceSummaryOut)
async def maintenance_summary(
    today: Annotated[date | None, _TODAY] = None,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await workspace_maintenance.summary(workspace, db, today)
