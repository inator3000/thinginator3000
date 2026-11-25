"""0042: workspace avatars. Existing workspaces keep everything and have no
picture; a workspace holds at most one, of at most 256 KiB, that goes with
the workspace; the downgrade takes the pictures away and keeps the
workspaces.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0041_user_preferences"
WORKSPACE = (
    "INSERT INTO workspaces (id, name, kind, default_currency) VALUES (:id, :name, 'shared', 'EUR')"
)
AVATAR = "INSERT INTO workspace_avatars (workspace_id, image, sha256) VALUES (:id, :image, :digest)"


async def test_a_workspace_holds_one_bounded_picture_that_goes_with_it(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    home, office = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(WORKSPACE), {"id": home, "name": "Home"})
            await connection.execute(sa.text(WORKSPACE), {"id": office, "name": "Office"})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert (
                await connection.execute(sa.text("SELECT count(*) FROM workspace_avatars"))
            ).scalar_one() == 0
            await connection.execute(
                sa.text(AVATAR), {"id": home, "image": b"w" * 262144, "digest": "a" * 64}
            )
            stored = await connection.execute(
                sa.text(
                    "SELECT updated_at IS NOT NULL FROM workspace_avatars WHERE workspace_id = :id"
                ),
                {"id": home},
            )
            assert stored.scalar_one() is True
        for refused in (
            {"id": home, "image": b"w", "digest": "b" * 64},  # a second picture
            {"id": office, "image": b"w" * 262145, "digest": "c" * 64},  # over 256 KiB
            {"id": office, "image": b"", "digest": "d" * 64},  # empty
            {"id": uuid4(), "image": b"w", "digest": "e" * 64},  # no such workspace
        ):
            with pytest.raises(DBAPIError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(AVATAR), refused)

        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM workspaces WHERE id = :id"), {"id": home})
            assert (
                await connection.execute(sa.text("SELECT count(*) FROM workspace_avatars"))
            ).scalar_one() == 0
            await connection.execute(
                sa.text(AVATAR), {"id": office, "image": b"w", "digest": "f" * 64}
            )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT name FROM workspaces"))
            assert names.scalars().all() == ["Office"]
            tables = await connection.execute(
                sa.text("SELECT to_regclass('workspace_avatars') IS NULL")
            )
            assert tables.scalar_one() is True
    finally:
        await engine.dispose()
