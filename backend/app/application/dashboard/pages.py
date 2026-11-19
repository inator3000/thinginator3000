"""A workspace's dashboards (pages): the shared ones, which owners and editors
add, rename, put in order and delete, and each member's own, which only they
see and change (viewers too). The last shared one stays; a dashboard's cards
go with it. The one a member opened last is remembered for them.
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.dashboard.cards import (
    WRITE_ROLES,
    dashboard_out,
    dashboards_out,
    editable_dashboard,
    lock_dashboards,
    visible_dashboard,
)
from app.contracts.dashboard import (
    DASHBOARDS_MAX,
    DashboardIn,
    DashboardOrderIn,
    DashboardPageOut,
    DashboardPatch,
    DashboardsOut,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import Dashboard, DashboardLastOpened

# The shared dashboards at most, and a member's own.
MAX_DASHBOARDS = DASHBOARDS_MAX


def _scope(workspace_id: UUID, owner_id: UUID | None):
    owner = Dashboard.owner_id.is_(None) if owner_id is None else Dashboard.owner_id == owner_id
    return (Dashboard.workspace_id == workspace_id) & owner


async def held_dashboards(db: AsyncSession, workspace_id: UUID, owner_id: UUID | None) -> int:
    return (
        await db.execute(select(func.count()).where(_scope(workspace_id, owner_id)))
    ).scalar_one()


async def end_position(db: AsyncSession, workspace_id: UUID, owner_id: UUID | None) -> int:
    return (
        await db.execute(
            select(func.coalesce(func.max(Dashboard.position) + 1, 0)).where(
                _scope(workspace_id, owner_id)
            )
        )
    ).scalar_one()


async def create_dashboard(
    payload: DashboardIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardPageOut:
    workspace_id = workspace.workspace_id
    shared = payload.scope == "shared"
    if shared and workspace.role not in WRITE_ROLES:
        raise errors.workspace_editor_required()
    owner_id = None if shared else workspace.actor_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        if await held_dashboards(db, workspace_id, owner_id) >= MAX_DASHBOARDS:
            raise errors.dashboard_limit(MAX_DASHBOARDS)
        dashboard = Dashboard(
            workspace_id=workspace_id,
            owner_id=owner_id,
            name=payload.name,
            position=await end_position(db, workspace_id, owner_id),
        )
        db.add(dashboard)
        await db.flush()
        out = dashboard_out(workspace, dashboard)
        await uow.commit()
        return out


async def update_dashboard(
    dashboard_id: UUID,
    payload: DashboardPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardPageOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        if payload.name is not None:
            dashboard.name = payload.name
        if payload.scope == "shared" and dashboard.owner_id is not None:
            # An owner's or editor's own, made the workspace's: last of the shared ones.
            if workspace.role not in WRITE_ROLES:
                raise errors.workspace_editor_required()
            if await held_dashboards(db, workspace_id, None) >= MAX_DASHBOARDS:
                raise errors.dashboard_limit(MAX_DASHBOARDS)
            dashboard.position = await end_position(db, workspace_id, None)
            dashboard.owner_id = None
        await db.flush()
        out = dashboard_out(workspace, dashboard)
        await uow.commit()
        return out


async def delete_dashboard(
    dashboard_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    """The dashboard and its cards; the workspace's last shared one stays."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        dashboard = await editable_dashboard(db, workspace, dashboard_id)
        if dashboard.owner_id is None and await held_dashboards(db, workspace_id, None) <= 1:
            raise errors.dashboard_last_shared()
        await db.delete(dashboard)
        await uow.commit()


async def order_dashboards(
    payload: DashboardOrderIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DashboardsOut:
    """The shared dashboards (owners and editors), or the member's own, in
    the order sent: each of them once, or 409 when they changed meanwhile."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_dashboards(db, workspace_id)
        first = await visible_dashboard(db, workspace, payload.ids[0])
        if first.owner_id is None and workspace.role not in WRITE_ROLES:
            raise errors.workspace_editor_required()
        rows = {
            dashboard.id: dashboard
            for dashboard in (
                await db.execute(select(Dashboard).where(_scope(workspace_id, first.owner_id)))
            ).scalars()
        }
        if len(set(payload.ids)) != len(payload.ids) or set(payload.ids) != set(rows):
            raise errors.dashboard_order_stale()
        for position, dashboard_id in enumerate(payload.ids):
            rows[dashboard_id].position = position
        await db.flush()
        # The answer before the commit: when it fails, nothing is saved.
        out = await dashboards_out(workspace, db)
        await uow.commit()
    return out


async def remember_dashboard(
    dashboard_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    """The dashboard the member opened last, opened first next time."""

    async with uow_factory() as uow:
        # Under the dashboard lock, as the other dashboard writes: two first
        # visits never both insert, and a page being deleted is not remembered.
        await lock_dashboards(db, workspace.workspace_id)
        dashboard = await visible_dashboard(db, workspace, dashboard_id)
        row = (
            await db.execute(
                select(DashboardLastOpened).where(
                    DashboardLastOpened.workspace_id == workspace.workspace_id,
                    DashboardLastOpened.user_id == workspace.actor_id,
                )
            )
        ).scalar_one_or_none()
        if row is None:
            db.add(
                DashboardLastOpened(
                    workspace_id=workspace.workspace_id,
                    user_id=workspace.actor_id,
                    dashboard_id=dashboard.id,
                )
            )
        else:
            row.dashboard_id = dashboard.id
        await uow.commit()
