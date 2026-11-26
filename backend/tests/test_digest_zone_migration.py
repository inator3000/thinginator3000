"""0047: the maintenance digest's own zone goes; its time is on the account's
Preferences zone. Every digest setting stays (on or off, its time); the
downgrade brings the column back on Kyiv, the default it had.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_digest_migration import _alembic

pytestmark = pytest.mark.asyncio

REVISION = "0047_digest_zone_from_preferences"
BEFORE = "0046_label_templates"


async def _columns(connection) -> set[str]:
    rows = await connection.execute(
        sa.text(
            "SELECT column_name FROM information_schema.columns"
            " WHERE table_schema = current_schema() AND table_name = 'maintenance_digest_settings'"
        )
    )
    return {row[0] for row in rows}


async def test_the_digest_zone_goes_and_comes_back_on_kyiv_keeping_each_setting(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "upgrade", BEFORE)
    engine = create_async_engine(database_url)
    user = uuid4()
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
                sa.text(
                    "INSERT INTO maintenance_digest_settings (user_id, enabled, send_at, time_zone)"
                    " VALUES (:id, true, '07:15', 'America/New_York')"
                ),
                {"id": user},
            )

        _alembic(database_url, "upgrade", REVISION)

        async with engine.begin() as connection:
            assert "time_zone" not in await _columns(connection)
            kept = (
                await connection.execute(
                    sa.text("SELECT enabled, send_at::text FROM maintenance_digest_settings")
                )
            ).one()
            assert tuple(kept) == (True, "07:15:00")

        _alembic(database_url, "downgrade", BEFORE)

        async with engine.begin() as connection:
            assert "time_zone" in await _columns(connection)
            back = (
                await connection.execute(
                    sa.text(
                        "SELECT enabled, send_at::text, time_zone FROM maintenance_digest_settings"
                    )
                )
            ).one()
            assert tuple(back) == (True, "07:15:00", "Europe/Kyiv")
    finally:
        await engine.dispose()
