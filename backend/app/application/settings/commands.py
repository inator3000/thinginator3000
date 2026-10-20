"""A workspace's settings: its default currency."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.settings import WorkspaceSettingsIn, WorkspaceSettingsOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import Workspace


async def default_currency(db: AsyncSession, workspace_id: UUID) -> str:
    """What a price that names no currency is in, in this workspace."""

    return (
        await db.execute(select(Workspace.default_currency).where(Workspace.id == workspace_id))
    ).scalar_one()


async def get_settings(workspace: OperationContext, db: AsyncSession) -> WorkspaceSettingsOut:
    return WorkspaceSettingsOut(default_currency=await default_currency(db, workspace.workspace_id))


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
        await db.flush()
        result = WorkspaceSettingsOut(default_currency=row.default_currency)
        await uow.commit()
        return result
