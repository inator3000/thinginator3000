"""The day's maintenance notifications, at the time the account picked
(09:00 until it picks one) on its Preferences zone's clock: the zone chosen
in Preferences, else the one its browser last reported, else Kyiv. The
digest has no zone of its own:

- ``maintenance.due``: an open entry whose day is today;
- ``maintenance.overdue``: one still open after its day (up to a week back);
- ``maintenance.rule``: the Things a maintenance rule newly finds, once each
  (``rules.tell_rules``);
- ``maintenance.digest``: per workspace, "3 overdue, 2 due today, 5
  matching rules (1 new)", the rules' overdue and due-today Things counted
  in the first two. "Matching rules" is the Rules badge of the Maintenance
  view switch (``workspace.rule_badge_things``), so a Thing a rule found on
  an earlier day is still told each day it matches; "new" is how many of
  them a rule found since the last digest. A day with nothing to tell sends
  no digest.

Each goes to the inbox and the account's devices as its notification
preferences say (backend-kit's notifications); the old digest switch is the
digest's push preference. A workspace's day is claimed
(``maintenance_notice_state``) in the same transaction that stores its
notifications, so a restart or a second replica never tells it twice, and a
failure stores neither. The outbox worker sends the pushes, with retries.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from inator_backend_kit.notifications import Channel, Notifier
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application import zones
from app.application.maintenance import rules
from app.application.maintenance.notices import (
    MAINTENANCE_DIGEST,
    MAINTENANCE_DUE,
    MAINTENANCE_OVERDUE,
)
from app.application.maintenance.workspace import rule_badge_things
from app.contracts.maintenance import MaintenanceDigestIn, MaintenanceDigestOut
from app.contracts.things import ThingStatus
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    DIGEST_DEFAULT_AT,
    DIGEST_DEFAULT_ZONE,
    MaintenanceDigestSetting,
    MaintenanceNoticeState,
    NotificationPreference,
    Thing,
    ThingMaintenance,
    User,
    UserPreferences,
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


def zone_name(chosen: str | None, detected: str | None) -> str:
    """The account's Preferences zone (``zones.zone_name``), else Kyiv."""

    return zones.zone_name(chosen, detected, DIGEST_DEFAULT_ZONE)


async def account_zone(db: AsyncSession, user_id: UUID) -> str:
    prefs = await db.get(UserPreferences, user_id)
    return zone_name(prefs.time_zone, prefs.detected_time_zone) if prefs else DIGEST_DEFAULT_ZONE


# How far back an open entry is still told as overdue.
OVERDUE_LOOKBACK = timedelta(days=7)


async def _digest_pref(
    db: AsyncSession, user_id: UUID, *, for_update: bool = False
) -> NotificationPreference | None:
    query = select(NotificationPreference).where(
        NotificationPreference.user_id == user_id,
        NotificationPreference.event == MAINTENANCE_DIGEST,
        NotificationPreference.channel == Channel.PUSH.value,
    )
    if for_update:
        query = query.with_for_update()
    return (await db.execute(query)).scalar_one_or_none()


async def _digest_pushed(db: AsyncSession, user_id: UUID) -> bool:
    """The digest switch: the digest's push preference (off without a row)."""

    row = await _digest_pref(db, user_id)
    return bool(row and row.enabled)


def _out(
    row: MaintenanceDigestSetting | None, enabled: bool, push_available: bool, zone: str
) -> MaintenanceDigestOut:
    return MaintenanceDigestOut(
        enabled=enabled,
        send_at=row.send_at if row else DIGEST_DEFAULT_AT,
        time_zone=zone,
        push_available=push_available,
    )


async def get_setting(
    db: AsyncSession, user_id: UUID, *, push_available: bool
) -> MaintenanceDigestOut:
    row = await db.get(MaintenanceDigestSetting, user_id)
    return _out(
        row, await _digest_pushed(db, user_id), push_available, await account_zone(db, user_id)
    )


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
        # This route still writes ``enabled``, so after a rollback the release
        # before reads the switch as set here. Settings → Notifications'
        # preferences PUT does not write it. This release reads the preference.
        row.enabled, row.send_at = payload.enabled, payload.send_at
        pref = await _digest_pref(db, user_id, for_update=True)
        if payload.enabled and pref is None:
            db.add(
                NotificationPreference(
                    user_id=user_id,
                    event=MAINTENANCE_DIGEST,
                    channel=Channel.PUSH.value,
                    enabled=True,
                )
            )
        elif pref is not None:
            if payload.enabled:
                pref.enabled = True
            else:
                await db.delete(pref)
        await db.flush()
        result = _out(row, payload.enabled, push_available, await account_zone(db, user_id))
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


def body_text(overdue: int, due_today: int, matching: int = 0, new: int = 0) -> str:
    parts = []
    if overdue:
        parts.append(f"{overdue} overdue")
    if due_today:
        parts.append(f"{due_today} due today")
    if matching:
        found = f"{matching} matching {'a rule' if matching == 1 else 'rules'}"
        parts.append(f"{found} ({new} new)" if new else found)
    return ", ".join(parts)


async def claim(db: AsyncSession, user_id: UUID, workspace_id: UUID, day: date) -> bool:
    """Takes ``day``'s notices of this account and workspace inside the
    caller's transaction; false when some run already took them."""

    try:
        async with db.begin_nested():
            db.add(
                MaintenanceNoticeState(user_id=user_id, workspace_id=workspace_id, last_sent_on=day)
            )
            await db.flush()
        return True
    except IntegrityError:
        pass
    taken = await db.execute(
        update(MaintenanceNoticeState)
        .where(
            MaintenanceNoticeState.user_id == user_id,
            MaintenanceNoticeState.workspace_id == workspace_id,
            MaintenanceNoticeState.last_sent_on < day,
        )
        .values(last_sent_on=day)
    )
    return taken.rowcount == 1


def link(workspace_id: UUID, overdue: int) -> str:
    """The digest's maintenance page, in its own workspace: an account gets one
    per workspace, and the tab it opens in may be working in another."""
    due = "overdue" if overdue else "7"
    return f"/maintenance?{urlencode({'due': due, 'workspace': str(workspace_id)})}"


def thing_link(thing_id: UUID, workspace_id: UUID) -> str:
    return f"/things/{thing_id}?{urlencode({'workspace': str(workspace_id)})}"


async def open_entries(db: AsyncSession, workspace_id: UUID, today: date) -> list[Any]:
    """Open entries of the workspace's owned Things from a week back to today."""

    return list(
        await db.execute(
            select(
                ThingMaintenance.id,
                ThingMaintenance.title,
                ThingMaintenance.scheduled_on,
                Thing.id.label("thing_id"),
                Thing.name.label("thing_name"),
            )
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
                ThingMaintenance.scheduled_on >= today - OVERDUE_LOOKBACK,
                Thing.status == ThingStatus.OWNED.value,
            )
            .order_by(ThingMaintenance.scheduled_on, ThingMaintenance.id)
        )
    )


async def tell_workspace(
    db: AsyncSession,
    notifier: Notifier,
    *,
    user_id: UUID,
    workspace_id: UUID,
    name: str,
    day: date,
    today: date,
    instant: datetime,
) -> bool:
    """Stores the day's notices of one workspace for one account; whether a
    digest was among them."""

    for entry in await open_entries(db, workspace_id, today):
        due = entry.scheduled_on == today
        await notifier.notify(
            db,
            user_id=user_id,
            event=MAINTENANCE_DUE if due else MAINTENANCE_OVERDUE,
            # The names are data, not template (a brace in one is written as
            # it is); the day is written in the account's date format.
            title="{entry} · {thing}",
            body="Due today" if due else "Overdue since {since:date}",
            texts={"entry": entry.title, "thing": entry.thing_name},
            dates={"since": entry.scheduled_on},
            url=thing_link(entry.thing_id, workspace_id),
            dedupe_key=f"{'due' if due else 'overdue'}:{entry.id}:{entry.scheduled_on}",
            tag=f"maintenance.entry:{entry.id}",
            workspace_id=workspace_id,
            now=instant,
        )
    overdue, due_today = await due_counts(db, workspace_id, today)
    rules_overdue, rules_due_today, fresh = await rules.tell_rules(
        db, notifier, user_id=user_id, workspace_id=workspace_id, today=today, instant=instant
    )
    # The Rules badge: what the rules find now, new or not.
    matching = await rule_badge_things(db, workspace_id, today, today)
    # The link opens the entries where there are any, else the rules.
    url = link(workspace_id, overdue) if overdue or due_today else rules.rule_link(workspace_id)
    overdue, due_today = overdue + rules_overdue, due_today + rules_due_today
    # A new Thing left out of the badge has an overdue entry: it is in ``overdue``.
    if not (overdue or due_today or matching):
        return False
    told = await notifier.notify(
        db,
        user_id=user_id,
        event=MAINTENANCE_DIGEST,
        title="Maintenance · {workspace}",
        texts={"workspace": name},
        body=body_text(overdue, due_today, len(matching), len(fresh & matching)),
        url=url,
        dedupe_key=f"digest:{workspace_id}:{day}",
        tag=tag(workspace_id),
        workspace_id=workspace_id,
        now=instant,
    )
    return told is not None


async def run_digest(
    session_factory: async_sessionmaker[AsyncSession],
    notifier: Notifier,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> int:
    """Stores every account's notices whose time has come today; returns
    how many digests that made."""

    instant = now()
    async with session_factory() as db:
        accounts = list(
            await db.execute(
                select(
                    User.id,
                    MaintenanceDigestSetting.send_at,
                    UserPreferences.time_zone,
                    UserPreferences.detected_time_zone,
                )
                .outerjoin(MaintenanceDigestSetting, MaintenanceDigestSetting.user_id == User.id)
                .outerjoin(UserPreferences, UserPreferences.user_id == User.id)
                # A disabled account gets nothing, though its devices keep their subscriptions.
                .where(User.disabled_at.is_(None))
            )
        )
        plans = []
        for user_id, send_at, chosen, detected in accounts:
            send_at = send_at or DIGEST_DEFAULT_AT
            zone = zone_of(zone_name(chosen, detected))
            local = instant.astimezone(zone)
            day = local.date()
            if local.time().replace(tzinfo=None) < send_at:
                day -= timedelta(days=1)
                if instant - datetime.combine(day, send_at, tzinfo=zone) > LATE_LOOK:
                    continue
            memberships = await db.execute(
                select(Workspace.id, Workspace.name)
                .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
                .where(WorkspaceMembership.user_id == user_id)
                .order_by(Workspace.name)
            )
            for workspace_id, name in memberships:
                # Counted as of the look: notices stored past midnight say what is due now.
                if await due_counts(db, workspace_id, local.date()) != (
                    0,
                    0,
                ) or await rules.has_rules(db, workspace_id):
                    plans.append((user_id, workspace_id, name, day, local.date()))
    digests = 0
    for user_id, workspace_id, name, day, today in plans:
        try:
            async with session_factory() as db, db.begin():
                if not await claim(db, user_id, workspace_id, day):
                    continue
                digests += await tell_workspace(
                    db,
                    notifier,
                    user_id=user_id,
                    workspace_id=workspace_id,
                    name=name,
                    day=day,
                    today=today,
                    instant=instant,
                )
        except Exception:
            LOGGER.exception("The maintenance notices could not be stored")
    return digests
