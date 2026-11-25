"""A workspace's settings: its default currency, warranty windows and the
default search of its Things page."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.settings import workspace_defaults
from app.contracts.settings import WorkspaceSettingsIn, WorkspaceSettingsOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import DEFAULT_SEARCH, Workspace


async def default_currency(db: AsyncSession, workspace_id: UUID) -> str:
    """What a price that names no currency is in, in this workspace."""

    return (
        await db.execute(select(Workspace.default_currency).where(Workspace.id == workspace_id))
    ).scalar_one()


async def _out(db: AsyncSession, row: Workspace) -> WorkspaceSettingsOut:
    classes = await workspace_defaults.default_classes(db, row.id)
    return WorkspaceSettingsOut(
        default_currency=row.default_currency,
        warranty_soon_days=row.warranty_soon_days,
        warranty_ended_days=row.warranty_ended_days,
        default_search=default_search(row),
        default_classes=[{"id": cls.id, "name": cls.name} for cls in classes],
    )


def default_search(row: Workspace) -> str:
    """The query the workspace's Things page lays its search box over."""

    return DEFAULT_SEARCH if row.default_search is None else row.default_search


async def get_settings(workspace: OperationContext, db: AsyncSession) -> WorkspaceSettingsOut:
    return await _out(
        db,
        (
            await db.execute(select(Workspace).where(Workspace.id == workspace.workspace_id))
        ).scalar_one(),
    )


async def update_settings(
    payload: WorkspaceSettingsIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> WorkspaceSettingsOut:
    """Prices already recorded keep their own currency: nothing is converted."""

    async with uow_factory() as uow:
        row = (
            await db.execute(
                select(Workspace).where(Workspace.id == workspace.workspace_id).with_for_update()
            )
        ).scalar_one()
        row.default_currency = payload.default_currency
        if payload.warranty_soon_days is not None:
            row.warranty_soon_days = payload.warranty_soon_days
        if payload.warranty_ended_days is not None:
            row.warranty_ended_days = payload.warranty_ended_days
        await db.flush()
        result = await _out(db, row)
        await uow.commit()
        return result
