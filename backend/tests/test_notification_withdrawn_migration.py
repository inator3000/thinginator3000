"""0051: a notification can be taken back (backend-kit 2.13.0 ``withdrawn_at``).

A notification sent before the upgrade still stands after it (not withdrawn,
still unread, so the bell keeps counting it); after it a notification records
when it was withdrawn, time zone and all; the downgrade drops the column and
keeps every notification.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0050_browser_session_sign_in"
USER = (
    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
    " VALUES (:id, :name, '!', 'en-US', false)"
)
NOTIFICATION = (
    "INSERT INTO notifications (id, user_id, event, title, dedupe_key, tag)"
    " VALUES (:id, :user, 'maintenance.due', 'Descale the coffee machine', :key, 'thing-1')"
)


async def test_a_notification_stands_after_the_upgrade_and_can_be_withdrawn(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    user, old, new = uuid4(), uuid4(), uuid4()
    withdrawn = datetime(2026, 11, 28, 7, 30, tzinfo=UTC)
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(USER), {"id": user, "name": "alice"})
            await connection.execute(sa.text(NOTIFICATION), {"id": old, "user": user, "key": "old"})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            standing = await connection.execute(
                sa.text("SELECT withdrawn_at, read_at FROM notifications WHERE id = :id"),
                {"id": old},
            )
            assert standing.one() == (None, None)
            await connection.execute(sa.text(NOTIFICATION), {"id": new, "user": user, "key": "new"})
            await connection.execute(
                sa.text(
                    "UPDATE notifications SET withdrawn_at = :at, read_at = :at WHERE id = :id"
                ),
                {"id": new, "at": withdrawn},
            )
            stored = await connection.execute(
                sa.text("SELECT withdrawn_at FROM notifications WHERE id = :id"), {"id": new}
            )
            assert stored.scalar_one() == withdrawn

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            kept = await connection.execute(sa.text("SELECT count(*) FROM notifications"))
            assert kept.scalar_one() == 2
            columns = await connection.execute(
                sa.text(
                    "SELECT count(*) FROM information_schema.columns"
                    " WHERE table_name = 'notifications' AND column_name = 'withdrawn_at'"
                )
            )
            assert columns.scalar_one() == 0
    finally:
        await engine.dispose()
