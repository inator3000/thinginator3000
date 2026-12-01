"""0065: a workspace's highest code printed on a blank label, none before it."""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0064_maintenance_rule_muted"


async def test_workspaces_start_with_no_blank_labels_printed_and_the_downgrade_forgets_them(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    mark = sa.text("SELECT asset_ids_issued_through FROM workspaces WHERE id = :id")
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace},
            )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert (await connection.execute(mark, {"id": workspace})).scalar_one() is None
            await connection.execute(
                sa.text("UPDATE workspaces SET asset_ids_issued_through = 44 WHERE id = :id"),
                {"id": workspace},
            )
            assert (await connection.execute(mark, {"id": workspace})).scalar_one() == 44

        _downgrade(migrated_url, BEFORE)
        with pytest.raises(sa.exc.ProgrammingError):
            async with engine.begin() as connection:
                await connection.execute(mark, {"id": workspace})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert (await connection.execute(mark, {"id": workspace})).scalar_one() is None
    finally:
        await engine.dispose()
