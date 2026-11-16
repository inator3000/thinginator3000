"""0023: a workspace made before the default search existed keeps the page it
had, ``status:owned -is:place``, with nothing written to its row; it stores a
default of its own once someone sets one.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio


async def test_existing_workspaces_keep_the_built_in_default(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0022_slot_accepts_list")
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
        _alembic(migrated_url, "head")
        async with engine.connect() as connection:
            row = (
                await connection.execute(
                    sa.text(
                        "SELECT name, default_currency, default_search FROM workspaces"
                        " WHERE id = :id"
                    ),
                    {"id": workspace},
                )
            ).one()
    finally:
        await engine.dispose()
    assert tuple(row) == ("Home", "UAH", None)
