"""0048: a saved search keeps its pinned columns (``pins``) beside its
columns. The upgrade adds the column on top of
0047_digest_zone_preferences: every list kept has none pinned, its
columns as they were; the downgrade back to 0047_digest_zone_preferences
drops it and leaves the lists and their columns.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

COLUMNS = ["name", "status", "price"]


async def _list_columns(connection) -> set[str]:
    found = await connection.execute(
        sa.text("SELECT column_name FROM information_schema.columns WHERE table_name = 'lists'")
    )
    return set(found.scalars())


async def test_lists_keep_their_pins_beside_their_columns(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0047_digest_zone_preferences")
    engine = create_async_engine(migrated_url)
    workspace, saved = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            assert "pins" not in await _list_columns(connection)
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO lists (id, workspace_id, kind, name, name_key, columns)"
                    " VALUES (:id, :workspace, 'dynamic', 'Gear', 'gear', CAST(:columns AS jsonb))"
                ),
                {"id": saved, "workspace": workspace, "columns": json.dumps(COLUMNS)},
            )

        _alembic(migrated_url, "0048_list_pins")
        # Rerun-safe: a second upgrade over the column leaves it as it is.
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            row = (
                await connection.execute(
                    sa.text("SELECT columns, pins FROM lists WHERE id = :id"), {"id": saved}
                )
            ).one()
            assert row.columns == COLUMNS, "its columns as they were"
            assert row.pins == [], "an old saved search has none pinned"
            await connection.execute(
                sa.text("UPDATE lists SET pins = CAST(:pins AS jsonb) WHERE id = :id"),
                {"id": saved, "pins": json.dumps(["price"])},
            )
            pins = await connection.execute(
                sa.text("SELECT pins FROM lists WHERE id = :id"), {"id": saved}
            )
            assert pins.scalar_one() == ["price"]

        _downgrade(migrated_url, "0047_digest_zone_preferences")
        async with engine.begin() as connection:
            assert "pins" not in await _list_columns(connection)
            version = await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            assert version.scalar_one() == "0047_digest_zone_preferences", "one step down, not two"
            kept = await connection.execute(
                sa.text("SELECT columns FROM lists WHERE id = :id"), {"id": saved}
            )
            assert kept.scalar_one() == COLUMNS, "the list and its columns are kept"
    finally:
        await engine.dispose()
