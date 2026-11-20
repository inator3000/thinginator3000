"""Downgrading below 0030 deletes every page but the first shared one and
every card v1 has no shape for, so on a database with workspaces it is
refused, whole, unless the operator says the loss is meant. Rollback is
restoring the backup.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``);
they do not run on SQLite.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).resolve().parents[1]
BEFORE = "0029_maintenance_digest"
ALLOW = "THING_DOWNGRADE_DELETES_DASHBOARDS"


@pytest.fixture
def database(postgres_database: str) -> str:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    return url.render_as_string(hide_password=False)


def _alembic(database_url: str, *args: str, **env: str) -> subprocess.CompletedProcess:
    environ = {k: v for k, v in os.environ.items() if k != ALLOW}
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *args],
        cwd=BACKEND,
        env={**environ, "DATABASE_URL": database_url, **env},
        check=False,
        capture_output=True,
        text=True,
    )


async def _state(database_url: str) -> tuple[str, int]:
    """The revision and the number of dashboards (-1: no such table)."""

    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            revision = (
                await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).scalar_one()
            try:
                pages = (
                    await connection.execute(sa.text("SELECT count(*) FROM dashboards"))
                ).scalar_one()
            except sa.exc.DBAPIError:
                pages = -1
        return revision, pages
    finally:
        await engine.dispose()


async def _workspace_with_two_pages(database_url: str) -> None:
    engine = create_async_engine(database_url)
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
            for position, name in enumerate(("Home", "Servers")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO dashboards (id, workspace_id, name, position)"
                        " VALUES (:id, :workspace, :name, :position)"
                    ),
                    {"id": uuid4(), "workspace": workspace, "name": name, "position": position},
                )
    finally:
        await engine.dispose()


async def test_a_downgrade_below_0030_with_data_is_refused_and_changes_nothing(database) -> None:
    assert _alembic(database, "upgrade", "head").returncode == 0
    head, _ = await _state(database)
    await _workspace_with_two_pages(database)

    refused = _alembic(database, "downgrade", BEFORE)
    assert refused.returncode != 0
    assert "Roll back by restoring the backup" in refused.stderr
    assert f"{ALLOW}=1" in refused.stderr
    # The steps above 0030 that ran before it are rolled back with it.
    assert await _state(database) == (head, 2)

    # Above 0030 nothing is lost: that downgrade goes ahead.
    assert _alembic(database, "downgrade", "0030_dashboards_v2").returncode == 0
    assert (await _state(database))[1] == 2

    meant = _alembic(database, "downgrade", BEFORE, **{ALLOW: "1"})
    assert meant.returncode == 0, meant.stderr
    assert "is deleted" in meant.stderr
    assert await _state(database) == (BEFORE, -1)


async def test_a_database_without_workspaces_downgrades_below_0030(database) -> None:
    assert _alembic(database, "upgrade", "head").returncode == 0

    done = _alembic(database, "downgrade", BEFORE)

    assert done.returncode == 0, done.stderr
    assert await _state(database) == (BEFORE, -1)
