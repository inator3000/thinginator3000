"""0045: Edit N things kept for its undo. The upgrade adds one table on top
of 0044_push_devices and writes nothing; an edit goes with its workspace;
the downgrade back to 0044_push_devices drops the table and leaves the push
devices as they were.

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


async def _count(connection, table: str) -> int:
    return (await connection.execute(sa.text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def _exists(connection, table: str) -> bool:
    found = await connection.execute(sa.text(f"SELECT to_regclass('{table}')"))
    return found.scalar_one() is not None


async def test_thing_bulk_edits_come_after_push_devices(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0044_push_devices")
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    try:
        async with engine.begin() as connection:
            assert not await _exists(connection, "thing_bulk_edits")
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
        _alembic(migrated_url, "0045_thing_bulk_edits")
        # Rerun-safe: a second upgrade over the table leaves it as it is.
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert await _count(connection, "thing_bulk_edits") == 0, "writes nothing"
            await connection.execute(
                sa.text(
                    "INSERT INTO thing_bulk_edits (id, workspace_id, count, things)"
                    " VALUES (:id, :workspace, 1, CAST(:things AS jsonb))"
                ),
                {"id": uuid4(), "workspace": workspace, "things": json.dumps([])},
            )
            await connection.execute(
                sa.text("DELETE FROM workspaces WHERE id = :id"), {"id": workspace}
            )
            assert await _count(connection, "thing_bulk_edits") == 0, "goes with its workspace"

        _downgrade(migrated_url, "0044_push_devices")
        async with engine.begin() as connection:
            assert not await _exists(connection, "thing_bulk_edits")
            version = await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            assert version.scalar_one() == "0044_push_devices", "one step down, not two"
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'push_subscriptions'"
                )
            )
            assert {"name", "last_sent_at", "removed_at"} <= set(columns.scalars()), (
                "push devices kept"
            )
    finally:
        await engine.dispose()
