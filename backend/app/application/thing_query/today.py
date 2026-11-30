"""Which day ``today`` is for a search: the account's own day, as the pages
read it (``todayKey()``: the zone chosen in Preferences, else the one its
browser reported), else the UTC day. ``-7d`` and ``+60d`` on a date count
from it too.

The request's account is noted once its workspace is verified
(``searching_as``, from the transport's workspace dependencies), so every
search of the request (the Things page, a list, a card, an export, the API)
reads the same day without each caller passing it. A search outside a
request (a background job) passes its own day to ``thing_query.read``.
"""

from __future__ import annotations

from contextvars import ContextVar
from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.ext.asyncio import AsyncSession

from db.models import UserPreferences

_ACCOUNT: ContextVar[object | None] = ContextVar("thing_query_account", default=None)


def searching_as(account_id: object) -> None:
    """Notes the account whose searches this request runs."""

    _ACCOUNT.set(account_id)


def zone_of(chosen: str | None, detected: str | None) -> ZoneInfo:
    """The account's zone: the one it chose, else the one its browser
    reported; UTC without one this server can read."""

    for name in (chosen, detected):
        if name:
            try:
                return ZoneInfo(name)
            except ZoneInfoNotFoundError, ValueError:
                continue
    return ZoneInfo("UTC")


async def account_today(db: AsyncSession, account_id: object, now: datetime | None = None) -> date:
    """The account's day at ``now`` (this moment by default)."""

    instant = now or datetime.now(UTC)
    prefs = await db.get(UserPreferences, account_id) if isinstance(account_id, UUID) else None
    zone = zone_of(prefs.time_zone, prefs.detected_time_zone) if prefs else ZoneInfo("UTC")
    return instant.astimezone(zone).date()


async def search_today(db: AsyncSession) -> date:
    """``today`` for this request's searches."""

    account = _ACCOUNT.get()
    if account is None:
        return datetime.now(UTC).date()
    return await account_today(db, account)
