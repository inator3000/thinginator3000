"""0061: ``thing_classes.counted``, false for every class there was; the
downgrade drops it and leaves the classes as they were.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0060_quantity_zero"


async def test_every_class_from_before_is_not_counted(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key)"
                    " VALUES (:id, :w, 'Fuse', 'fuse')"
                ),
                {"id": uuid4(), "w": workspace},
            )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            rows = await connection.execute(sa.text("SELECT name, counted FROM thing_classes"))
            assert rows.all() == [("Fuse", False)]
            await connection.execute(sa.text("UPDATE thing_classes SET counted = true"))

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT name FROM thing_classes"))
            assert names.scalars().all() == ["Fuse"]
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'thing_classes' AND column_name = 'counted'"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
