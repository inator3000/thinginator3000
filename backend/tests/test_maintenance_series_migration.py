"""0028: repeating maintenance comes in without touching an existing entry,
the database keeps a series to one open occurrence, and the downgrade never
turns a skipped entry into a planned one.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]
REVISION = "0028_maintenance_series"
BEFORE = (
    ScriptDirectory.from_config(Config(str(BACKEND / "alembic.ini")))
    .get_revision(REVISION)
    .down_revision
)
NOON = datetime(2025, 5, 4, 12, tzinfo=UTC)


def _alembic(database_url: str, *command: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", *command],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        capture_output=True,
        text=True,
        check=False,
    )


def _upgrade(database_url: str, revision: str) -> str:
    done = _alembic(database_url, "upgrade", revision)
    assert done.returncode == 0, done.stderr
    return done.stdout + done.stderr


async def _database(postgres_database: str):
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _upgrade(migrated_url, BEFORE)
    return migrated_url, create_async_engine(migrated_url)


async def _home(connection) -> tuple:
    workspace, thing = uuid4(), uuid4()
    await connection.execute(
        sa.text(
            "INSERT INTO workspaces (id, name, kind, default_currency)"
            " VALUES (:id, 'Home', 'shared', 'UAH')"
        ),
        {"id": workspace},
    )
    await connection.execute(
        sa.text(
            "INSERT INTO things (id, workspace_id, name, name_key, is_place, status,"
            " quantity, details_shown, purchase_shown, created_at, updated_at)"
            " VALUES (:id, :workspace, 'Boiler', 'boiler', false, 'owned', 1, true, true,"
            " :at, :at)"
        ),
        {"id": thing, "workspace": workspace, "at": NOON},
    )
    return workspace, thing


ENTRY = sa.text(
    "INSERT INTO thing_maintenance (id, workspace_id, thing_id, title, notes, cost, currency,"
    " scheduled_on, done_on, created_at, updated_at)"
    " VALUES (:id, :workspace, :thing, :title, :notes, :cost, :currency, :scheduled_on,"
    " :done_on, :at, :at)"
)
SERIES = sa.text(
    "INSERT INTO maintenance_series (id, workspace_id, thing_id, title, every, unit, anchor,"
    " starts_on) VALUES (:id, :workspace, :thing, 'Service', 1, 'year', 'done', '2026-01-01')"
)
OCCURRENCE = sa.text(
    "INSERT INTO thing_maintenance (id, workspace_id, thing_id, series_id, title, done_on,"
    " skipped_on) VALUES (:id, :workspace, :thing, :series, 'Service', :done_on, :skipped_on)"
)
ORIGINAL_ROWS = sa.text(
    "SELECT id, row(workspace_id, thing_id, title, notes, cost, currency, scheduled_on,"
    " done_on, created_at, updated_at, created_by_id, updated_by_id)::text"
    " FROM thing_maintenance ORDER BY id"
)


async def test_existing_entries_stay_as_they_were_as_one_offs(postgres_database: str) -> None:
    database_url, engine = await _database(postgres_database)
    try:
        async with engine.begin() as connection:
            workspace, thing = await _home(connection)
            for title, notes, cost, currency, scheduled_on, done_on in (
                ("Planned", "Call Petro\nfirst", "1500.00", "UAH", date(2026, 12, 1), None),
                ("Undated", None, None, None, None, None),
                ("Done", None, "80.50", "USD", date(2026, 1, 1), date(2026, 1, 3)),
                ("Done undated", "ok", None, None, None, date(2025, 6, 1)),
            ):
                await connection.execute(
                    ENTRY,
                    {
                        "id": uuid4(),
                        "workspace": workspace,
                        "thing": thing,
                        "title": title,
                        "notes": notes,
                        "cost": cost,
                        "currency": currency,
                        "scheduled_on": scheduled_on,
                        "done_on": done_on,
                        "at": NOON,
                    },
                )
            before = (await connection.execute(ORIGINAL_ROWS)).all()

        log = _upgrade(database_url, REVISION)

        async with engine.begin() as connection:
            after = (await connection.execute(ORIGINAL_ROWS)).all()
            added = (
                await connection.execute(
                    sa.text(
                        "SELECT count(*) FROM thing_maintenance"
                        " WHERE series_id IS NOT NULL OR skipped_on IS NOT NULL"
                    )
                )
            ).scalar_one()
            series = (
                await connection.execute(sa.text("SELECT count(*) FROM maintenance_series"))
            ).scalar_one()
        assert after == before and len(after) == 4
        assert (added, series) == (0, 0)
        assert "1 planned with a day, 1 planned without one, 2 done" in log
    finally:
        await engine.dispose()


async def test_the_database_keeps_one_open_occurrence_and_one_outcome(
    postgres_database: str,
) -> None:
    database_url, engine = await _database(postgres_database)
    try:
        _upgrade(database_url, REVISION)
        async with engine.begin() as connection:
            workspace, thing = await _home(connection)
            series = uuid4()
            await connection.execute(SERIES, {"id": series, "workspace": workspace, "thing": thing})
            row = {"workspace": workspace, "thing": thing, "series": series}
            await connection.execute(
                OCCURRENCE, {**row, "id": uuid4(), "done_on": None, "skipped_on": None}
            )
            # Done and skipped ones of the same series are history: as many as it had.
            for done_on, skipped_on in ((date(2025, 1, 1), None), (None, date(2025, 2, 1))):
                await connection.execute(
                    OCCURRENCE, {**row, "id": uuid4(), "done_on": done_on, "skipped_on": skipped_on}
                )
        for values, rule in (
            ({"done_on": None, "skipped_on": None}, "ux_thing_maintenance_series_open"),
            (
                {"done_on": date(2025, 3, 1), "skipped_on": date(2025, 3, 1)},
                "ck_thing_maintenance_one_outcome",
            ),
        ):
            with pytest.raises(Exception, match=rule):
                async with engine.begin() as connection:
                    await connection.execute(OCCURRENCE, {**row, "id": uuid4(), **values})
        for column, value, rule in (
            ("every", "0", "ck_maintenance_series_every"),
            ("unit", "'hour'", "ck_maintenance_series_unit"),
            ("anchor", "'moon'", "ck_maintenance_series_anchor"),
        ):
            with pytest.raises(Exception, match=rule):
                async with engine.begin() as connection:
                    await connection.execute(
                        sa.text(f"UPDATE maintenance_series SET {column} = {value}")
                    )
        # A removed series leaves its rows as one-offs, in their own workspace.
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "DELETE FROM thing_maintenance WHERE done_on IS NULL AND skipped_on IS NULL"
                )
            )
            await connection.execute(sa.text("DELETE FROM maintenance_series"))
            kept = (
                await connection.execute(
                    sa.text("SELECT series_id, workspace_id FROM thing_maintenance")
                )
            ).all()
        assert kept == [(None, workspace), (None, workspace)]
        # Its Thing's delete takes a series with it.
        async with engine.begin() as connection:
            await connection.execute(
                SERIES, {"id": uuid4(), "workspace": workspace, "thing": thing}
            )
            await connection.execute(sa.text("DELETE FROM things"))
            left = (
                await connection.execute(sa.text("SELECT count(*) FROM maintenance_series"))
            ).scalar_one()
        assert left == 0
    finally:
        await engine.dispose()


@pytest.mark.parametrize("kept", ["series", "skipped"])
async def test_the_downgrade_refuses_while_series_or_skipped_entries_exist(
    postgres_database: str, kept: str
) -> None:
    database_url, engine = await _database(postgres_database)
    try:
        _upgrade(database_url, REVISION)
        async with engine.begin() as connection:
            workspace, thing = await _home(connection)
            series = uuid4()
            await connection.execute(SERIES, {"id": series, "workspace": workspace, "thing": thing})
            await connection.execute(
                OCCURRENCE,
                {
                    "id": uuid4(),
                    "workspace": workspace,
                    "thing": thing,
                    "series": series,
                    "done_on": None,
                    "skipped_on": date(2025, 2, 1),
                },
            )
            if kept == "skipped":
                # Stopped repeating: the skipped entry stays, its series gone.
                await connection.execute(sa.text("DELETE FROM maintenance_series"))

        refused = _alembic(database_url, "downgrade", BEFORE)

        assert refused.returncode != 0
        assert "cannot be downgraded" in refused.stderr
        async with engine.begin() as connection:
            skipped = (
                await connection.execute(sa.text("SELECT skipped_on FROM thing_maintenance"))
            ).scalar_one()
            at = (
                await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            ).all()
        assert skipped == date(2025, 2, 1)
        assert at == [(REVISION,)]
    finally:
        await engine.dispose()


async def test_the_downgrade_without_series_brings_back_the_old_shape(
    postgres_database: str,
) -> None:
    database_url, engine = await _database(postgres_database)
    try:
        _upgrade(database_url, REVISION)
        async with engine.begin() as connection:
            workspace, thing = await _home(connection)
            await connection.execute(
                ENTRY,
                {
                    "id": uuid4(),
                    "workspace": workspace,
                    "thing": thing,
                    "title": "Done",
                    "notes": None,
                    "cost": None,
                    "currency": None,
                    "scheduled_on": None,
                    "done_on": date(2026, 1, 3),
                    "at": NOON,
                },
            )
            before = (await connection.execute(ORIGINAL_ROWS)).all()

        done = _alembic(database_url, "downgrade", BEFORE)

        assert done.returncode == 0, done.stderr
        async with engine.begin() as connection:
            after = (await connection.execute(ORIGINAL_ROWS)).all()
            columns = {
                row[0]
                for row in await connection.execute(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns"
                        " WHERE table_name = 'thing_maintenance'"
                    )
                )
            }
            tables = (
                await connection.execute(sa.text("SELECT to_regclass('maintenance_series')"))
            ).scalar_one()
        assert after == before
        assert not {"series_id", "skipped_on"} & columns and tables is None
    finally:
        await engine.dispose()
