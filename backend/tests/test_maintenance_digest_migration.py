"""0029: three new tables and no row written; an account's push
subscriptions, digest setting and notice days go with it; the downgrade
removes the tables and leaves every other row as it was.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]
REVISION = "0029_maintenance_digest"
BEFORE = "0028_maintenance_series"
TABLES = ("push_subscriptions", "maintenance_digest_settings", "maintenance_notice_state")


def _alembic(database_url: str, *command: str) -> subprocess.CompletedProcess:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *command],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    return done


async def _tables(connection) -> set[str]:
    rows = await connection.execute(
        sa.text("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
    )
    return {row[0] for row in rows}


async def test_the_digest_tables_come_and_go_and_follow_their_account(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "upgrade", BEFORE)
    engine = create_async_engine(database_url)
    user, workspace = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                    " VALUES (:id, 'alice', 'x', 'en', false)"
                ),
                {"id": user},
            )
            await connection.execute(
                sa.text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace},
            )
            users_before = (await connection.execute(sa.text("SELECT count(*) FROM users"))).one()

        _alembic(database_url, "upgrade", REVISION)

        async with engine.begin() as connection:
            assert set(TABLES) <= await _tables(connection)
            for table in TABLES:
                count = (await connection.execute(sa.text(f"SELECT count(*) FROM {table}"))).one()
                assert count == (0,), table
            await connection.execute(
                sa.text(
                    "INSERT INTO maintenance_digest_settings (user_id, send_at)"
                    " VALUES (:id, '09:00')"
                ),
                {"id": user},
            )
            defaults = (
                await connection.execute(
                    sa.text(
                        "SELECT enabled, send_at::text, time_zone FROM maintenance_digest_settings"
                    )
                )
            ).one()
            assert tuple(defaults) == (False, "09:00:00", "Europe/Kyiv")
            await connection.execute(
                sa.text(
                    "INSERT INTO maintenance_notice_state (user_id, workspace_id, last_sent_on)"
                    " VALUES (:user, :workspace, '2026-11-17')"
                ),
                {"user": user, "workspace": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO push_subscriptions (id, user_id, endpoint, endpoint_sha256,"
                    " p256dh, auth, saved_at) VALUES (:id, :user, 'https://fcm.googleapis.com/x',"
                    " :sha, 'k', 'a', now())"
                ),
                {"id": uuid4(), "user": user, "sha": "0" * 64},
            )
            # Gone with the account.
            await connection.execute(sa.text("DELETE FROM users WHERE id = :id"), {"id": user})
            for table in TABLES:
                count = (await connection.execute(sa.text(f"SELECT count(*) FROM {table}"))).one()
                assert count == (0,), table

        _alembic(database_url, "downgrade", BEFORE)

        async with engine.begin() as connection:
            assert not set(TABLES) & await _tables(connection)
            workspaces = (
                await connection.execute(sa.text("SELECT count(*) FROM workspaces"))
            ).one()
        assert workspaces == (1,) and users_before == (1,)
    finally:
        await engine.dispose()
