"""0014: the ``maintenance`` history entries a Homebox import wrote become
maintenance entries; what cannot become one stays in the history.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]

EVENTS = sa.table(
    "thing_events",
    sa.column("id", sa.Uuid()),
    sa.column("workspace_id", sa.Uuid()),
    sa.column("thing_id", sa.Uuid()),
    sa.column("event_type", sa.String()),
    sa.column("payload", sa.JSON()),
    sa.column("created_by_id", sa.Uuid()),
    sa.column("created_at", sa.DateTime(timezone=True)),
)
NOON = datetime(2025, 5, 4, 12, tzinfo=UTC)
ENTRY_COLUMNS = (
    "title, notes, cost, currency, scheduled_on, done_on, created_at, updated_at, created_by_id"
)


def _alembic(database_url: str, revision: str) -> str:
    done = subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout + done.stderr


async def _database(postgres_database: str):
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0013_maintenance")
    return migrated_url, create_async_engine(migrated_url)


async def _home(connection, workspace, *things) -> None:
    await connection.execute(
        sa.text(
            "INSERT INTO workspaces (id, name, kind, default_currency)"
            " VALUES (:id, 'Home', 'shared', 'UAH')"
        ),
        {"id": workspace},
    )
    for thing in things:
        await connection.execute(
            sa.text(
                "INSERT INTO things (id, workspace_id, name, name_key, is_place, status,"
                " quantity, details_shown, purchase_shown, created_at, updated_at)"
                " VALUES (:id, :workspace, 'Boiler', 'boiler', false, 'owned', 1, true, true,"
                " :at, :at)"
            ),
            {"id": thing, "workspace": workspace, "at": NOON},
        )


def _event(workspace, thing, payload, **fields) -> dict:
    return {
        "id": uuid4(),
        "workspace_id": workspace,
        "thing_id": thing,
        "event_type": "maintenance",
        "payload": payload,
        "created_at": NOON,
        "created_by_id": None,
        **fields,
    }


async def test_homebox_maintenance_history_becomes_entries(postgres_database: str) -> None:
    migrated_url, engine = await _database(postgres_database)
    workspace, boiler, gone, user = uuid4(), uuid4(), uuid4(), uuid4()
    events = {
        "done": {
            "name": "New brushes",
            "description": "Both sides",
            "cost": "12.50",
            "currency": "EUR",
            "date": "2025-05-04",
            "scheduled": False,
            "source": "homebox",
        },
        "planned": {
            "name": "Next descale",
            "description": None,
            "cost": None,
            "currency": None,
            "date": "2099-12-01",
            "scheduled": True,
            "source": "homebox",
        },
        "undated": {
            "name": "",
            "description": "  Filter  ",
            "cost": 7,
            "currency": "usd",
            "date": None,
            "scheduled": False,
        },
        "odd": {
            "name": "Two\nlines " + "x" * 300,
            "description": 5,
            "cost": "-5",
            "currency": "EUR",
            "date": "not a day",
            "scheduled": "yes",
        },
        "huge": {"name": "Gold", "cost": "1000000000000", "currency": "EUR", "date": "2025-01-01"},
        "free": {"name": "Free", "cost": 0, "currency": "EUR", "date": "2025-01-02T09:30:00"},
        "words": {"name": "Words", "cost": "lots", "description": "н" * 20_010},
        "nan": {"name": "Not a number", "cost": "NaN", "currency": "EUR"},
    }
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                    " VALUES (:id, 'importer', 'x', 'en', false)"
                ),
                {"id": user},
            )
            await _home(connection, workspace, boiler)
            rows = [
                _event(workspace, boiler, payload, created_by_id=user)
                for payload in events.values()
            ]
            # Homebox imports dated a planned entry on its own, future, day.
            # Far enough ahead that it stays in the future on every run.
            rows[1]["created_at"] = datetime(2099, 12, 1, 12, tzinfo=UTC)
            kept = [
                # Not an object: nothing to read.
                _event(workspace, boiler, ["not", "an", "object"]),
                # Its Thing was deleted: no Thing to hang an entry on.
                _event(workspace, gone, events["done"]),
                # Another kind of history entry.
                {**_event(workspace, boiler, {"name": "Boiler"}), "event_type": "created"},
            ]
            await connection.execute(sa.insert(EVENTS), rows + kept)

        started = datetime.now(UTC)
        log = _alembic(migrated_url, "head")

        async with engine.begin() as connection:
            made = (
                await connection.execute(
                    sa.text(
                        f"SELECT {ENTRY_COLUMNS} FROM thing_maintenance"
                        " WHERE thing_id = :thing AND workspace_id = :ws"
                    ),
                    {"thing": boiler, "ws": workspace},
                )
            ).all()
            left_ids = set((await connection.execute(sa.select(EVENTS.c.id))).scalars())
    finally:
        await engine.dispose()

    by_title = {row.title: row for row in made}
    assert len(made) == len(events)
    done = by_title["New brushes"]
    assert (done.notes, done.cost, done.currency) == ("Both sides", Decimal("12.50"), "EUR")
    assert (done.scheduled_on, done.done_on) == (None, date(2025, 5, 4))
    # Written when the history entry was dated, by who wrote it.
    assert done.created_at == done.updated_at == NOON
    assert all(row.created_by_id == user for row in made)
    planned = by_title["Next descale"]
    assert (planned.cost, planned.currency, planned.notes) == (None, None, None)
    # Not written later than the migration ran.
    assert started <= planned.created_at == planned.updated_at <= datetime.now(UTC)
    assert (planned.scheduled_on, planned.done_on) == (date(2099, 12, 1), None)
    # No name, no day: planned some day, called "Maintenance"; a currency that
    # is no ISO code is the workspace's.
    undated = by_title["Maintenance"]
    assert (undated.notes, undated.cost, undated.currency) == ("Filter", Decimal("7.00"), "UAH")
    assert (undated.scheduled_on, undated.done_on) == (None, None)
    odd = by_title["Two lines " + "x" * 190]
    assert (odd.notes, odd.cost, odd.currency) == (None, None, None)
    assert (odd.scheduled_on, odd.done_on) == (None, None)
    gold = by_title["Gold"]
    assert (gold.cost, gold.currency, gold.done_on) == (None, None, date(2025, 1, 1))
    free = by_title["Free"]
    assert (free.cost, free.currency, free.done_on) == (Decimal("0.00"), "EUR", date(2025, 1, 2))
    words = by_title["Words"]
    assert (words.cost, words.currency, len(words.notes)) == (None, None, 20_000)
    assert (by_title["Not a number"].cost, by_title["Not a number"].currency) == (None, None)
    assert left_ids == {row["id"] for row in kept}
    assert (
        f"{len(events)} became maintenance entries, 2 kept"
        " (not an object: 1; their thing deleted: 1)"
    ) in log


async def test_many_entries_page_through_and_what_stays_is_counted_once(
    postgres_database: str,
) -> None:
    migrated_url, engine = await _database(postgres_database)
    workspace, boiler = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await _home(connection, workspace, boiler)
            # Ids in order, a history entry that stays every 97th: some of them
            # end a page of the migration's reads.
            ids = sorted(uuid4() for _ in range(1300))
            rows = [
                _event(
                    workspace,
                    boiler,
                    ["kept"] if n % 97 == 0 else {"name": f"Entry {n}", "date": "2025-01-01"},
                    id=row_id,
                )
                for n, row_id in enumerate(ids)
            ]
            await connection.execute(sa.insert(EVENTS), rows)

        log = _alembic(migrated_url, "head")

        async with engine.begin() as connection:
            titles = (
                await connection.execute(sa.text("SELECT title FROM thing_maintenance"))
            ).scalars()
            made = sorted(titles)
            left = (
                await connection.execute(sa.select(sa.func.count()).select_from(EVENTS))
            ).scalar_one()
    finally:
        await engine.dispose()

    kept = len(range(0, 1300, 97))
    assert len(made) == len(set(made)) == 1300 - kept
    assert left == kept
    assert (
        f"{1300 - kept} became maintenance entries, {kept} kept"
        f" (not an object: {kept}; their thing deleted: 0)"
    ) in log


async def test_nothing_to_convert_changes_nothing(postgres_database: str) -> None:
    migrated_url, engine = await _database(postgres_database)
    workspace, boiler = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await _home(connection, workspace, boiler)
            await connection.execute(
                sa.insert(EVENTS),
                [_event(workspace, boiler, "not an object"), _event(workspace, uuid4(), {})],
            )

        log = _alembic(migrated_url, "head")

        async with engine.begin() as connection:
            made = (
                await connection.execute(sa.text("SELECT count(*) FROM thing_maintenance"))
            ).scalar_one()
    finally:
        await engine.dispose()

    assert made == 0
    assert "0 became maintenance entries, 2 kept (not an object: 1; their thing deleted: 1)" in log
