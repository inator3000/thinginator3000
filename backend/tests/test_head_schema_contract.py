"""A database the migrations build from nothing is the one the app runs on.

The deploy's entrypoint refuses to start when the migrated schema differs from
the models (``scripts.entrypoint._assert_head_schema``: tables, columns,
indexes, constraints). Checked here on PostgreSQL, so that a migration
missing an index the models declare fails the tests, not the release.
"""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from scripts.entrypoint import ALEMBIC_INI, _assert_head_schema
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio


async def test_the_migrated_schema_matches_the_models(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    rendered = url.render_as_string(hide_password=False)
    _alembic(rendered, "head")
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    engine = create_async_engine(rendered)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(lambda sync: _assert_head_schema(sync, head))
            assert (
                await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).scalar_one() == head
    finally:
        await engine.dispose()
