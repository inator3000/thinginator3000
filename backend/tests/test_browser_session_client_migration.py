"""0048: the browser a session was last used from. Existing sessions keep
working and show no device until their next refresh; a session holds a
User-Agent and an address; the downgrade takes both away and keeps every
session signed in.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0047_digest_zone_preferences"
USER = (
    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
    " VALUES (:id, :name, '!', 'en-US', false)"
)
SESSION = (
    "INSERT INTO browser_sessions (id, user_id, current_jti_hash, expires_at)"
    " VALUES (:id, :user, :jti, :expires)"
)


async def test_a_session_keeps_working_and_learns_its_browser_after_the_upgrade(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    user, old, new = uuid4(), uuid4(), uuid4()
    expires = datetime.now(UTC) + timedelta(days=30)
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(USER), {"id": user, "name": "alice"})
            await connection.execute(
                sa.text(SESSION), {"id": old, "user": user, "jti": "a" * 64, "expires": expires}
            )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            before = await connection.execute(
                sa.text(
                    "SELECT user_agent, ip_address, revoked_at FROM browser_sessions WHERE id = :id"
                ),
                {"id": old},
            )
            assert before.one() == (None, None, None)
            await connection.execute(
                sa.text(SESSION), {"id": new, "user": user, "jti": "b" * 64, "expires": expires}
            )
            await connection.execute(
                sa.text(
                    "UPDATE browser_sessions SET user_agent = :agent, ip_address = :ip"
                    " WHERE id = :id"
                ),
                {"id": new, "agent": "Mozilla/5.0 " + "x" * 500, "ip": "2001:db8::1"},
            )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            kept = await connection.execute(
                sa.text("SELECT count(*) FROM browser_sessions WHERE revoked_at IS NULL")
            )
            assert kept.scalar_one() == 2
            columns = await connection.execute(
                sa.text(
                    "SELECT count(*) FROM information_schema.columns"
                    " WHERE table_name = 'browser_sessions'"
                    " AND column_name IN ('user_agent', 'ip_address')"
                )
            )
            assert columns.scalar_one() == 0
    finally:
        await engine.dispose()
