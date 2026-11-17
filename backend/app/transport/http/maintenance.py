"""A Thing's maintenance entries: planned, done and skipped, with what they
cost, and the series that repeat them."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.maintenance import commands, queries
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
)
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
