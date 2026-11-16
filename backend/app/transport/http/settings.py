"""A workspace's settings: every member reads them, its owners change them."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.settings import commands
from app.contracts.settings import WorkspaceSettingsIn, WorkspaceSettingsOut
from app.transport.dependencies import get_db, get_settings_context, mutation_uow_factory

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=WorkspaceSettingsOut)
async def get_settings(
    workspace: OperationContext = Depends(get_settings_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's settings: ``default_currency`` (ISO 4217), its
    warranty windows (``warranty_soon_days``, ``warranty_ended_days``) and the
    ``default_search`` of its Things page."""

    return await commands.get_settings(workspace, db)


@router.put("/settings", response_model=WorkspaceSettingsOut)
async def update_settings(
    payload: WorkspaceSettingsIn,
    workspace: OperationContext = Depends(get_settings_context),
    db: AsyncSession = Depends(get_db),
):
    """Change the workspace's settings (its owners only). A new default
    currency applies to what is added from now on; recorded prices keep theirs."""

    return await commands.update_settings(payload, workspace, db, mutation_uow_factory(db))
