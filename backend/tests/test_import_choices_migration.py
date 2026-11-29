"""0053: an import keeps what its classes and fields do here. An import from
before has no choices (everything it brings is added) and keeps all it had;
the downgrade keeps every import.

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

BEFORE = "0052_tag_tree"
WORKSPACE = "INSERT INTO workspaces (id, name, kind) VALUES (:id, :name, 'shared')"
IMPORT = (
    "INSERT INTO thing_imports (id, workspace_id, source, file_name, size_bytes, preview, result)"
    " VALUES (:id, :workspace, 'thinginator', 'export.zip', 1, '{}', '{}')"
)


async def test_an_earlier_import_has_no_choices_and_keeps_what_it_had(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, earlier = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(WORKSPACE), {"id": workspace, "name": "Home"})
            await connection.execute(sa.text(IMPORT), {"id": earlier, "workspace": workspace})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            rows = await connection.execute(sa.text("SELECT file_name, choices FROM thing_imports"))
            assert rows.all() == [("export.zip", None)]
            await connection.execute(
                sa.text("UPDATE thing_imports SET choices = :choices WHERE id = :id"),
                {"choices": '{"classes": {"c1": "skip"}, "fields": {}}', "id": earlier},
            )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT file_name FROM thing_imports"))
            assert names.scalars().all() == ["export.zip"]
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'thing_imports' AND column_name = 'choices'"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
