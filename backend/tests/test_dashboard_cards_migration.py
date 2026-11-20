"""0024: the dashboard's cards are a table of their own. A workspace made
before it has no rows and keeps the dashboard it had; the table refuses a
card of no shape the API makes, and goes again on a downgrade.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_records_migration import BACKEND, _alembic

pytestmark = pytest.mark.asyncio

INSERT = (
    "INSERT INTO dashboard_cards (id, workspace_id, kind, builtin_key, list_id, aggregate,"
    " field, top_n, title, position) VALUES (:id, :workspace, :kind, :builtin_key, :list_id,"
    " :aggregate, :field, :top_n, :title, 0)"
)


def _downgrade(database_url: str, revision: str, *, dashboards_lost: bool = False) -> None:
    # Below 0030 the dashboards a test made are deleted: say that is meant.
    lost = {"THING_DOWNGRADE_DELETES_DASHBOARDS": "1"} if dashboards_lost else {}
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "downgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url, **lost},
        check=True,
        capture_output=True,
        text=True,
    )


async def test_cards_have_a_table_that_refuses_shapes_no_card_has(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0023_workspace_default_search")
    engine = create_async_engine(migrated_url)
    workspace, list_id = uuid4(), uuid4()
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
                    "INSERT INTO lists (id, workspace_id, kind, name, name_key)"
                    " VALUES (:id, :workspace, 'dynamic', 'Servers', 'servers')"
                ),
                {"id": list_id, "workspace": workspace},
            )
        _alembic(migrated_url, "0024_dashboard_cards")

        base = {
            "workspace": workspace,
            "kind": "list",
            "builtin_key": None,
            "list_id": list_id,
            "aggregate": "sum",
            "field": "price",
            "top_n": None,
            "title": None,
        }
        async with engine.begin() as connection:
            assert (
                await connection.execute(sa.text("SELECT count(*) FROM dashboard_cards"))
            ).scalar_one() == 0
            await connection.execute(sa.text(INSERT), {**base, "id": uuid4()})
            await connection.execute(
                sa.text(INSERT),
                {**base, "id": uuid4(), "aggregate": "top", "top_n": 5},
            )
            await connection.execute(
                sa.text(INSERT),
                {
                    **base,
                    "id": uuid4(),
                    "kind": "builtin",
                    "builtin_key": "paid",
                    "list_id": None,
                    "aggregate": None,
                    "field": None,
                },
            )
        refused = (
            {"aggregate": "count"},  # a count with a field
            {"field": None},  # a sum without one
            {"aggregate": "top", "top_n": None},
            {"top_n": 3},  # a sum with a top
            {"aggregate": "top", "top_n": 21},
            {"aggregate": "median"},
            {
                "kind": "builtin",
                "builtin_key": "weather",
                "list_id": None,
                "aggregate": None,
                "field": None,
            },
            {"kind": "builtin", "builtin_key": "classes"},  # a built-in card with a list
            # The same built-in card twice in one workspace.
            {
                "kind": "builtin",
                "builtin_key": "paid",
                "list_id": None,
                "aggregate": None,
                "field": None,
            },
            {"list_id": uuid4()},  # no such list in the workspace
        )
        for change in refused:
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(INSERT), {**base, "id": uuid4(), **change})

        # The list goes, and its cards with it; the built-in row stays.
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM lists WHERE id = :id"), {"id": list_id})
            kinds = (
                await connection.execute(sa.text("SELECT kind FROM dashboard_cards"))
            ).scalars()
            assert list(kinds) == ["builtin"]

        _downgrade(migrated_url, "0023_workspace_default_search")
        async with engine.connect() as connection:
            assert (
                await connection.execute(sa.text("SELECT to_regclass('dashboard_cards')"))
            ).scalar_one() is None
    finally:
        await engine.dispose()
