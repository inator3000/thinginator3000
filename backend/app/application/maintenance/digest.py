"""The daily maintenance digest over Web Push: one notification per
workspace an account is a member of ("3 overdue, 2 due today"), at the time
the account picked on its own zone's clock. Only accounts that turned it on
get one, and only on a day something is due.

A day's digest is claimed (``maintenance_notice_state``) before it is sent,
so a restart, a second run or a second replica never sends it twice; a send
that fails after the claim is that day's lost digest, not a repeat.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.contracts.maintenance import MaintenanceDigestIn, MaintenanceDigestOut
from app.contracts.things import ThingStatus
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    DIGEST_DEFAULT_AT,
    DIGEST_DEFAULT_ZONE,
    MaintenanceDigestSetting,
    MaintenanceNoticeState,
    Thing,
    ThingMaintenance,
    User,
    Workspace,
    WorkspaceMembership,
)

LOGGER = logging.getLogger(__name__)
# How often the job looks for digests whose time has come.
DIGEST_INTERVAL_SECONDS = 300.0
# A time in the day's last minutes can have no look between it and midnight:
# the looks this soon after it, on the next day, still send that day's digest.
LATE_LOOK = timedelta(seconds=2 * DIGEST_INTERVAL_SECONDS)


def tag(workspace_id: UUID) -> str:
    """One notification per workspace: each day's replaces the one before."""

    return f"maintenance:{workspace_id}"


def zone_of(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except ZoneInfoNotFoundError, ValueError:
        return ZoneInfo(DIGEST_DEFAULT_ZONE)


def _out(row: MaintenanceDigestSetting | None, push_available: bool) -> MaintenanceDigestOut:
    if row is None:
        return MaintenanceDigestOut(
            enabled=False,
            send_at=DIGEST_DEFAULT_AT,
            time_zone=DIGEST_DEFAULT_ZONE,
            push_available=push_available,
        )
    return MaintenanceDigestOut(
        enabled=row.enabled,
        send_at=row.send_at,
        time_zone=row.time_zone,
        push_available=push_available,
    )


async def get_setting(
    db: AsyncSession, user_id: UUID, *, push_available: bool
) -> MaintenanceDigestOut:
    return _out(await db.get(MaintenanceDigestSetting, user_id), push_available)


async def put_setting(
    payload: MaintenanceDigestIn,
    user_id: UUID,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    *,
    push_available: bool,
) -> MaintenanceDigestOut:
    async with uow_factory() as uow:
        row = await db.get(MaintenanceDigestSetting, user_id, with_for_update=True)
        if row is None:
            row = MaintenanceDigestSetting(user_id=user_id)
            db.add(row)
        row.enabled, row.send_at, row.time_zone = (
            payload.enabled,
            payload.send_at,
            payload.time_zone,
        )
        await db.flush()
        result = _out(row, push_available)
        await uow.commit()
        return result


async def due_counts(db: AsyncSession, workspace_id: UUID, today: date) -> tuple[int, int]:
    """Open entries of the workspace's owned Things: overdue, and due today."""

    rows = (
        select(ThingMaintenance.scheduled_on)
        .join(
            Thing,
            (Thing.id == ThingMaintenance.thing_id)
            & (Thing.workspace_id == ThingMaintenance.workspace_id),
        )
        .where(
            ThingMaintenance.workspace_id == workspace_id,
            ThingMaintenance.done_on.is_(None),
            ThingMaintenance.skipped_on.is_(None),
            ThingMaintenance.scheduled_on <= today,
            Thing.status == ThingStatus.OWNED.value,
        )
        .subquery()
    )
    overdue, due_today = (
        await db.execute(
            select(
                func.count().filter(rows.c.scheduled_on < today),
                func.count().filter(rows.c.scheduled_on == today),
            )
        )
    ).one()
    return overdue, due_today


def body_text(overdue: int, due_today: int) -> str:
    parts = []
    if overdue:
        parts.append(f"{overdue} overdue")
    if due_today:
        parts.append(f"{due_today} due today")
    return ", ".join(parts)


async def claim(
    session_factory: async_sessionmaker[AsyncSession], user_id, workspace_id, day
) -> bool:
    """Takes `day`'s digest of this account and workspace; false when some
    run already took it."""

    async with session_factory() as db:
        db.add(MaintenanceNoticeState(user_id=user_id, workspace_id=workspace_id, last_sent_on=day))
        try:
            await db.commit()
            return True
        except IntegrityError:
            await db.rollback()
        taken = await db.execute(
            update(MaintenanceNoticeState)
            .where(
                MaintenanceNoticeState.user_id == user_id,
                MaintenanceNoticeState.workspace_id == workspace_id,
                MaintenanceNoticeState.last_sent_on < day,
            )
            .values(last_sent_on=day)
        )
        await db.commit()
        return taken.rowcount == 1


class Sender(Protocol):
    def send(self, user_id: Any, title: str, body: str = "", **options: Any) -> Awaitable[Any]: ...


def link(workspace_id: UUID, overdue: int) -> str:
    """The digest's maintenance page, in its own workspace: an account gets one
    per workspace, and the tab it opens in may be working in another."""
    due = "overdue" if overdue else "7"
    return f"/maintenance?{urlencode({'due': due, 'workspace': str(workspace_id)})}"


async def run_digest(
    session_factory: async_sessionmaker[AsyncSession],
    sender: Sender,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """Sends every digest whose time has come today; returns how many."""

    instant = now()
    async with session_factory() as db:
        due_accounts = list(
            await db.execute(
                select(MaintenanceDigestSetting)
                .join(User, User.id == MaintenanceDigestSetting.user_id)
                # A disabled account gets nothing, though its devices keep their subscriptions.
                .where(MaintenanceDigestSetting.enabled.is_(True), User.disabled_at.is_(None))
            )
        )
        plans = []
        for (setting,) in due_accounts:
            zone = zone_of(setting.time_zone)
            local = instant.astimezone(zone)
            day = local.date()
            if local.time().replace(tzinfo=None) < setting.send_at:
                day -= timedelta(days=1)
                if instant - datetime.combine(day, setting.send_at, tzinfo=zone) > LATE_LOOK:
                    continue
            memberships = await db.execute(
                select(Workspace.id, Workspace.name)
                .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
                .where(WorkspaceMembership.user_id == setting.user_id)
                .order_by(Workspace.name)
            )
            for workspace_id, name in memberships:
                # Counted as of the look: a digest sent past midnight says what is due now.
                overdue, due_today = await due_counts(db, workspace_id, local.date())
                if overdue or due_today:
                    plans.append((setting.user_id, workspace_id, name, day, overdue, due_today))
    sent = 0
    for user_id, workspace_id, name, day, overdue, due_today in plans:
        if not await claim(session_factory, user_id, workspace_id, day):
            continue
        try:
            await sender.send(
                user_id,
                f"Maintenance · {name}",
                body_text(overdue, due_today),
                tag=tag(workspace_id),
                url=link(workspace_id, overdue),
            )
            sent += 1
        except Exception:
            LOGGER.exception("The maintenance digest could not be sent")
    return sent
