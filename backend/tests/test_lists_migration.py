"""0021: every saved view becomes a dynamic list, the same name, search,
filters, view, columns and sort; a downgrade turns the dynamic lists back
into saved views and drops the static ones.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_records_migration import BACKEND, _alembic

pytestmark = pytest.mark.asyncio


def _downgrade(database_url: str, revision: str, *, dashboards_lost: bool = False) -> None:
    # Below 0030 the dashboards a test made are deleted: say that is meant.
    lost = {"THING_DOWNGRADE_DELETES_DASHBOARDS": "1"} if dashboards_lost else {}
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "downgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url, **lost},
        check=True,
        capture_output=True,
    )


_COLUMNS = "name, q, status, place_id, tag, view, columns, sort, sort_field, direction"


async def test_saved_views_become_dynamic_lists_and_come_back(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0020_saved_views")
    engine = create_async_engine(migrated_url)
    workspace, view, place = uuid4(), uuid4(), uuid4()
    saved = {
        "name": "Servers by RAM",
        "q": "class:server",
        "status": "owned",
        "place_id": place,
        "tag": "homelab",
        "view": "table",
        "columns": ["name", "server.ram"],
        "sort": "field",
        "sort_field": "server.ram",
        "direction": "desc",
    }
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
                    "INSERT INTO saved_views (id, workspace_id, name_key,"
                    f" {_COLUMNS}) VALUES (:id, :workspace, 'servers by ram', :name, :q,"
                    " :status, :place_id, :tag, :view, CAST(:columns AS jsonb), :sort,"
                    " :sort_field, :direction)"
                ),
                {
                    **saved,
                    "columns": json.dumps(saved["columns"]),
                    "id": view,
                    "workspace": workspace,
                },
            )
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            row = (
                await connection.execute(
                    sa.text(f"SELECT id, kind, {_COLUMNS} FROM lists WHERE workspace_id = :w"),
                    {"w": workspace},
                )
            ).one()
            # A static list of the same workspace, with a Thing in it, for the way back.
            static = uuid4()
            await connection.execute(
                sa.text(
                    "INSERT INTO lists (id, workspace_id, kind, name, name_key, sort)"
                    " VALUES (:id, :w, 'static', 'Wishlist', 'wishlist', 'manual')"
                ),
                {"id": static, "w": workspace},
            )
            lens = uuid4()
            await connection.execute(
                sa.text(
                    "INSERT INTO things (id, workspace_id, name, name_key, created_at, updated_at)"
                    " VALUES (:id, :w, 'Lens', 'lens', now(), now())"
                ),
                {"id": lens, "w": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO list_items (id, workspace_id, list_id, thing_id, position, note)"
                    " VALUES (:id, :w, :list, :thing, 0, 'the 50mm one')"
                ),
                {"id": uuid4(), "w": workspace, "list": static, "thing": lens},
            )
            # The new rules hold on the migrated table: no manual sort for a dynamic list.
            with pytest.raises(sa.exc.IntegrityError):
                async with connection.begin_nested():
                    await connection.execute(
                        sa.text("UPDATE lists SET sort = 'manual' WHERE id = :id"), {"id": view}
                    )
        _downgrade(migrated_url, "0020_saved_views", dashboards_lost=True)
        async with engine.connect() as connection:
            back = (await connection.execute(sa.text("SELECT id, name FROM saved_views"))).all()
            things = (await connection.execute(sa.text("SELECT id FROM things"))).scalars().all()
    finally:
        await engine.dispose()
    assert row.id == view and row.kind == "dynamic"
    assert {key: getattr(row, key) for key in saved} == saved
    assert [tuple(one) for one in back] == [(view, "Servers by RAM")]
    # The static list and its Thing's place in it go; the Thing stays.
    assert things == [lens]
