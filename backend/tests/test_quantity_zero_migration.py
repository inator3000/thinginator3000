"""0060: a Thing's quantity may be 0 (out of stock). Every Thing keeps its
quantity; 0 needs the upgrade; the downgrade stops while a Thing at 0 is
left, and goes through once none is.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0060_maintenance_rules"
NOON = datetime(2026, 11, 30, 12, tzinfo=UTC)
THING = (
    "INSERT INTO things (id, workspace_id, name, name_key, is_place, status,"
    " quantity, details_shown, purchase_shown, created_at, updated_at)"
    " VALUES (:id, :w, :name, :name, false, 'owned', :quantity, true, true, :at, :at)"
)


async def test_a_quantity_of_zero_needs_the_upgrade_and_stops_the_downgrade(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, used_up = uuid4(), uuid4()
    zero = {"id": used_up, "w": workspace, "name": "fuse", "quantity": 0, "at": NOON}
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(THING),
                {"id": uuid4(), "w": workspace, "name": "atom", "quantity": 7, "at": NOON},
            )
        with pytest.raises(sa.exc.IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(sa.text(THING), zero)

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            await connection.execute(sa.text(THING), zero)
            rows = await connection.execute(
                sa.text("SELECT name, quantity FROM things ORDER BY name")
            )
            assert rows.all() == [("atom", 7), ("fuse", 0)]
        with pytest.raises(sa.exc.IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text("UPDATE things SET quantity = -1 WHERE id = :id"), {"id": used_up}
                )

        # A Thing at 0 left: the narrower check refuses the downgrade.
        with pytest.raises(subprocess.CalledProcessError) as refused:
            _downgrade(migrated_url, BEFORE)
        assert "ck_things_quantity" in refused.value.stderr
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("UPDATE things SET quantity = 1 WHERE id = :id"), {"id": used_up}
            )
        _downgrade(migrated_url, BEFORE)
        with pytest.raises(sa.exc.IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(sa.text(THING), {**zero, "id": uuid4(), "name": "again"})
    finally:
        await engine.dispose()
