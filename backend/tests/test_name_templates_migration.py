"""0055: classes get a name template, Things a flag for a name nobody typed.
Every existing Thing keeps its name and stays named by hand; every class has
no template (the default); the downgrade keeps every name.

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

BEFORE = "0054_oidc_identity_picture"


async def test_existing_things_keep_their_names_and_classes_have_no_template(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, thing, cls = uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO things (id, workspace_id, name, name_key, created_at, updated_at)"
                    " VALUES (:id, :workspace, 'WD Red', 'wd red', now(), now())"
                ),
                {"id": thing, "workspace": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key, created_at,"
                    " updated_at) VALUES (:id, :workspace, 'HDD', 'hdd', now(), now())"
                ),
                {"id": cls, "workspace": workspace},
            )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            row = await connection.execute(
                sa.text("SELECT name, name_is_auto, name_stale FROM things WHERE id = :id"),
                {"id": thing},
            )
            assert row.one() == ("WD Red", False, False)
            template = await connection.execute(
                sa.text("SELECT name_template FROM thing_classes WHERE id = :id"), {"id": cls}
            )
            assert template.scalar_one() is None

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT name FROM things"))
            assert names.scalars().all() == ["WD Red"]
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns WHERE column_name IN"
                    " ('name_is_auto', 'name_stale', 'name_template')"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
