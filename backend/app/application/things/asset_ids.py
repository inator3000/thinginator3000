"""Asset ids of a workspace's Things: the next free one, and who holds one."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.errors import asset_id_taken, thing_not_found
from app.application.things import presenters
from app.contracts.asset_ids import MAX_ASSET_ID, asset_label, parse_asset_id
from db.models import Thing


async def next_free(db: AsyncSession, workspace_id: UUID) -> int | None:
    """One past the workspace's highest number (Homebox's rule: gaps stay
    gaps); ``None`` when the highest is the largest there is."""

    highest = (
        await db.execute(select(func.max(Thing.asset_id)).where(Thing.workspace_id == workspace_id))
    ).scalar_one()
    following = (highest or 0) + 1
    return following if following <= MAX_ASSET_ID else None


async def check_free(
    db: AsyncSession, workspace_id: UUID, asset_id: int, thing_id: UUID | None
) -> None:
    """Refuse ``asset_id`` when another of the workspace's Things has it."""

    holder = (
        await db.execute(
            select(Thing).where(
                Thing.workspace_id == workspace_id,
                Thing.asset_id == asset_id,
                *([Thing.id != thing_id] if thing_id is not None else []),
            )
        )
    ).scalar_one_or_none()
    if holder is not None:
        raise asset_id_taken(asset_id, asset_label(asset_id), holder.id, holder.name)


async def next_asset_id(workspace: OperationContext, db: AsyncSession) -> dict:
    asset_id = await next_free(db, workspace.workspace_id)
    return {"asset_id": asset_id, "asset_label": asset_label(asset_id)}


async def thing_by_asset(label: str, workspace: OperationContext, db: AsyncSession) -> dict:
    """The Thing whose asset id ``label`` names (``000-001``, ``000001`` or ``1``)."""

    asset_id = parse_asset_id(label)
    if asset_id is None:
        raise thing_not_found()
    thing = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(Thing.workspace_id == workspace.workspace_id, Thing.asset_id == asset_id)
        )
    ).scalar_one_or_none()
    if thing is None:
        raise thing_not_found()
    return await presenters.detail(db, workspace.workspace_id, thing)
