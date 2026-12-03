"""Which day ``today`` is for a search: the account's own day, as the pages
read it (``todayKey()``: the zone chosen in Preferences, else the one its
browser reported), else the UTC day. ``-7d`` and ``+60d`` on a date count
from it too.

The request's account is noted once its workspace is verified
(``searching_as``, from the transport's workspace dependencies, inside the
``request_scope`` each request opens), so every
search of the request (the Things page, a list, a card, an export, the API)
reads the same day without each caller passing it. A search outside a
request (a background job) passes its own day to ``thing_query.read``.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from inator_backend_kit.preferences import preferred_time_zone
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import UserPreferences

_ACCOUNT: ContextVar[object | None] = ContextVar("thing_query_account", default=None)


@contextmanager
def request_scope() -> Iterator[None]:
    """One request's searches: no account until its workspace dependency
    notes one, and none left behind for whatever runs next in this task (a
    test client runs every request in the test's own task)."""

    token = _ACCOUNT.set(None)
    try:
        yield
    finally:
        _ACCOUNT.reset(token)


def searching_as(account_id: object) -> None:
    """Notes the account whose searches this request runs (inside
    ``request_scope``)."""

    _ACCOUNT.set(account_id)


async def account_today(db: AsyncSession, account_id: object, now: datetime | None = None) -> date:
    """The account's day at ``now`` (this moment by default)."""

    instant = now or datetime.now(UTC)
    prefs = await db.get(UserPreferences, account_id) if isinstance(account_id, UUID) else None
    name = preferred_time_zone(prefs.time_zone, prefs.detected_time_zone, "UTC") if prefs else "UTC"
    return instant.astimezone(ZoneInfo(name)).date()


async def search_today(db: AsyncSession) -> date:
    """``today`` for this request's searches."""

    account = _ACCOUNT.get()
    if account is None:
        return datetime.now(UTC).date()
    return await account_today(db, account)
