"""A Thing's maintenance entries: planned and done, with what they cost."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.maintenance import commands, queries
from app.contracts.maintenance import (
    MaintenanceDeletedOut,
    MaintenanceIn,
    MaintenanceListOut,
    MaintenanceOut,
    MaintenancePatch,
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
    responses=error_responses(errors.THING_NOT_FOUND, errors.MAINTENANCE_LIMIT),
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
    responses=error_responses(errors.THING_NOT_FOUND, errors.MAINTENANCE_NOT_FOUND),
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
