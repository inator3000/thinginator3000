"""0043: Scan several kept on the server. The upgrade adds the tables and
writes nothing; a Thing in a session goes with the Thing, a session with
its member's membership; the tables go again on a downgrade.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

ITEM = (
    "INSERT INTO scan_session_items (workspace_id, user_id, thing_id, position)"
    " VALUES (:workspace, :user, :thing, :position)"
)


async def _count(connection, table: str) -> int:
    return (await connection.execute(sa.text(f"SELECT count(*) FROM {table}"))).scalar_one()


async def test_scan_sessions_go_with_their_things_and_members(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0042_workspace_avatars")
    engine = create_async_engine(migrated_url)
    workspace, user, drill, lamp = uuid4(), uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                    " VALUES (:id, 'scanner', 'x', 'en', false)"
                ),
                {"id": user},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO workspace_memberships (workspace_id, user_id, role)"
                    " VALUES (:workspace, :user, 'editor')"
                ),
                {"workspace": workspace, "user": user},
            )
            for thing, name in ((drill, "Drill"), (lamp, "Lamp")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO things (id, workspace_id, name, name_key, is_place, status,"
                        " quantity, details_shown, purchase_shown, created_at, updated_at)"
                        " VALUES (:id, :workspace, :name, :key, false, 'owned', 1, true, true,"
                        " now(), now())"
                    ),
                    {"id": thing, "workspace": workspace, "name": name, "key": name.lower()},
                )
        _alembic(migrated_url, "head")
        # Rerun-safe: a second upgrade over the tables leaves them as they are.
        _alembic(migrated_url, "head")
        ids = {"workspace": workspace, "user": user}
        async with engine.begin() as connection:
            assert await _count(connection, "scan_sessions") == 0
            await connection.execute(
                sa.text(
                    "INSERT INTO scan_sessions (workspace_id, user_id) VALUES (:workspace, :user)"
                ),
                ids,
            )
            for position, thing in enumerate((drill, lamp)):
                await connection.execute(
                    sa.text(ITEM), {**ids, "thing": thing, "position": position}
                )
        # A Thing once per session.
        with pytest.raises(IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(sa.text(ITEM), {**ids, "thing": drill, "position": 2})
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM things WHERE id = :id"), {"id": drill})
            assert await _count(connection, "scan_session_items") == 1, "goes with its Thing"
            await connection.execute(
                sa.text("DELETE FROM workspace_memberships WHERE user_id = :user"), ids
            )
            assert await _count(connection, "scan_sessions") == 0, "goes with the membership"
            assert await _count(connection, "scan_session_items") == 0

        _downgrade(migrated_url, "0042_workspace_avatars")
        async with engine.begin() as connection:
            for table in ("scan_sessions", "scan_session_items"):
                found = await connection.execute(sa.text(f"SELECT to_regclass('{table}')"))
                assert found.scalar_one() is None, table
    finally:
        await engine.dispose()
