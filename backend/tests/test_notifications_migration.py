"""0036: four new tables; an account whose digest switch was on keeps it, as
the digest's push preference; everything goes with its account; the
downgrade removes the tables and the switch is still in its old column.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_digest_migration import _alembic, _tables

pytestmark = pytest.mark.asyncio

REVISION = "0036_notifications"
BEFORE = "0035_user_avatars"
TABLES = (
    "notifications",
    "notification_deliveries",
    "notification_preferences",
    "notification_settings",
)


async def test_the_digest_switch_survives_as_a_preference_and_the_tables_come_and_go(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "upgrade", BEFORE)
    engine = create_async_engine(database_url)
    on, off = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            for user, name, enabled in ((on, "alice", True), (off, "bob", False)):
                await connection.execute(
                    sa.text(
                        "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                        " VALUES (:id, :name, 'x', 'en', false)"
                    ),
                    {"id": user, "name": name},
                )
                await connection.execute(
                    sa.text(
                        "INSERT INTO maintenance_digest_settings (user_id, enabled, send_at)"
                        " VALUES (:id, :enabled, '09:00')"
                    ),
                    {"id": user, "enabled": enabled},
                )

        _alembic(database_url, "upgrade", REVISION)

        async with engine.begin() as connection:
            assert set(TABLES) <= await _tables(connection)
            prefs = (
                await connection.execute(
                    sa.text("SELECT user_id, event, channel, enabled FROM notification_preferences")
                )
            ).all()
            assert [tuple(row) for row in prefs] == [(on, "maintenance.digest", "push", True)]
            await connection.execute(
                sa.text(
                    "INSERT INTO notifications (id, user_id, event, title, dedupe_key)"
                    " VALUES (:id, :user, 'maintenance.due', 'Oil', 'due:1')"
                ),
                {"id": uuid4(), "user": on},
            )
            with pytest.raises(sa.exc.IntegrityError):
                async with connection.begin_nested():
                    await connection.execute(
                        sa.text(
                            "INSERT INTO notifications (id, user_id, event, title, dedupe_key)"
                            " VALUES (:id, :user, 'maintenance.due', 'Oil', 'due:1')"
                        ),
                        {"id": uuid4(), "user": on},
                    )
            with pytest.raises(sa.exc.IntegrityError):
                async with connection.begin_nested():
                    await connection.execute(
                        sa.text(
                            "INSERT INTO notification_settings (user_id, quiet_from)"
                            " VALUES (:user, '22:00')"
                        ),
                        {"user": off},
                    )
            await connection.execute(sa.text("DELETE FROM users WHERE id = :id"), {"id": on})
            for table in ("notifications", "notification_preferences"):
                count = (await connection.execute(sa.text(f"SELECT count(*) FROM {table}"))).one()
                assert count == (0,), table

        _alembic(database_url, "downgrade", BEFORE)

        async with engine.begin() as connection:
            assert not set(TABLES) & await _tables(connection)
            kept = (
                await connection.execute(
                    sa.text("SELECT enabled FROM maintenance_digest_settings WHERE user_id = :id"),
                    {"id": off},
                )
            ).one()
        assert kept == (False,)
    finally:
        await engine.dispose()
