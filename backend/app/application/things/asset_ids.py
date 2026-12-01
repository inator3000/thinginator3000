"""Asset ids of a workspace's Things: the next free one, and who holds one."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.errors import asset_id_taken, asset_ids_moved, thing_not_found
from app.application.things import presenters
from app.contracts.asset_ids import MAX_ASSET_ID, asset_label, parse_asset_id
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing, Workspace


async def issued_through(db: AsyncSession, workspace_id: UUID) -> int:
    """The highest number printed on a blank label in the workspace; 0 for none."""

    issued = (
        await db.execute(
            select(Workspace.asset_ids_issued_through).where(Workspace.id == workspace_id)
        )
    ).scalar_one_or_none()
    return issued or 0


async def next_free(db: AsyncSession, workspace_id: UUID) -> int | None:
    """One past the workspace's highest number, and past the highest printed
    on a blank label (Homebox's rule: gaps stay gaps); ``None`` when that is
    the largest there is."""

    highest = (
        await db.execute(select(func.max(Thing.asset_id)).where(Thing.workspace_id == workspace_id))
    ).scalar_one()
    following = max(highest or 0, await issued_through(db, workspace_id)) + 1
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


async def free_asset_ids(
    start: int, count: int, workspace: OperationContext, db: AsyncSession
) -> dict:
    """The first ``count`` numbers from ``start`` up that no Thing of the
    workspace has, in order (fewer when the largest number is reached)."""

    found: list[int] = []
    code = start
    while len(found) < count and code <= MAX_ASSET_ID:
        # Every number in the window is free but those held: the window takes
        # what is still wanted, and the numbers held in it push it further.
        last = min(MAX_ASSET_ID, code + (count - len(found)) * 2 + 64)
        held = set(
            (
                await db.execute(
                    select(Thing.asset_id).where(
                        Thing.workspace_id == workspace.workspace_id,
                        Thing.asset_id >= code,
                        Thing.asset_id <= last,
                    )
                )
            ).scalars()
        )
        for one in range(code, last + 1):
            if one not in held:
                found.append(one)
                if len(found) == count:
                    break
        code = last + 1
    return {"items": [{"asset_id": one, "asset_label": asset_label(one)} for one in found]}


async def issue_asset_ids(
    through: int,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    seen_next: int | None = None,
) -> dict:
    """Blank labels added up to ``through``: the next free number goes past
    it. The mark only rises (a lower one again leaves it). ``seen_next``, the
    next free number the codes were chosen against, must still be it, or
    another device's blank labels or a Thing made may hold them: nothing is
    kept (``asset_ids_moved``). Returns the next free number."""

    async with uow_factory() as uow:
        found = (
            await db.execute(
                select(Workspace).where(Workspace.id == workspace.workspace_id).with_for_update()
            )
        ).scalar_one()
        if seen_next is not None:
            following = await next_free(db, workspace.workspace_id)
            if following != seen_next:
                raise asset_ids_moved(following, asset_label(following))
        if through > (found.asset_ids_issued_through or 0):
            found.asset_ids_issued_through = through
            await db.flush()
        result = await next_asset_id(workspace, db)
        await uow.commit()
        return result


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
