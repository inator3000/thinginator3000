"""0038: ``layout:rows`` is ``layout:tree`` now, and ``layout:rows`` no longer
reads, so every search the database keeps (a workspace's default search, a
dynamic list's, a dashboard card's and a tile's) is rewritten: the term's
value only, the rest left as it was. A second run changes nothing, an empty
database migrates, and the downgrade writes the term back for the release
before.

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
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_maintenance_records_migration import BACKEND, _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0037_encrypted_ntfy_tokens"
REVISION = "0038_layout_tree_term"

# What each stored search was, and what it reads as after the upgrade.
SEARCHES = {
    "status:owned layout:rows": "status:owned layout:tree",
    "tag:lab LAYOUT:Rows sort:name": "tag:lab LAYOUT:tree sort:name",
    'tag:lab layout:"rows"': "tag:lab layout:tree",
    # Text in quotes is no term; another layout is left alone.
    'name:"layout:rows" layout:cards': 'name:"layout:rows" layout:cards',
    "layout:table": "layout:table",
    "class:server": "class:server",
    # A field of a class that happens to be called layout is no layout: term.
    "shelf.layout:rows": "shelf.layout:rows",
    "": "",
}


def _alembic_run(database_url: str, command: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", command, revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
        text=True,
    )


async def _seed(connection, searches: list[str]) -> dict[str, list]:
    """One workspace per search (its default search) with a list, a query
    card and a tile on it holding the same search; the ids, by table."""

    ids: dict[str, list] = {"workspaces": [], "lists": [], "cards": [], "tiles": []}
    for n, q in enumerate(searches):
        workspace, the_list, dashboard, card, group, tile = (uuid4() for _ in range(6))
        await connection.execute(
            sa.text(
                "INSERT INTO workspaces (id, name, kind, default_currency, default_search)"
                " VALUES (:id, 'Home', 'shared', 'UAH', :q)"
            ),
            {"id": workspace, "q": q},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO lists (id, workspace_id, name, name_key, kind, q, view)"
                " VALUES (:id, :workspace, :name, :name, 'dynamic', :q, 'rows')"
            ),
            {"id": the_list, "workspace": workspace, "name": f"list {n}", "q": q},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO dashboards (id, workspace_id, name, position)"
                " VALUES (:id, :workspace, 'Home', 0)"
            ),
            {"id": dashboard, "workspace": workspace},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, query,"
                ' aggregate, position, "column", span) VALUES (:id, :workspace, :dashboard,'
                " 'query', :q, 'count', 0, 'narrow', 'column'),"
                " (:group, :workspace, :dashboard, 'group', NULL, NULL, 1, 'wide', 'row')"
            ),
            {"id": card, "group": group, "workspace": workspace, "dashboard": dashboard, "q": q},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO dashboard_tiles (id, workspace_id, card_id, position, label, query,"
                " aggregate, note_query) VALUES (:id, :workspace, :card, 0, 'Lab', :q, 'count', :q)"
            ),
            {"id": tile, "workspace": workspace, "card": group, "q": q},
        )
        ids["workspaces"].append(workspace)
        ids["lists"].append(the_list)
        ids["cards"].append(card)
        ids["tiles"].append(tile)
    return ids


async def _stored(connection, ids: dict[str, list]) -> list[tuple]:
    """Each seeded search as kept now: the default, the list's (and its view),
    the card's, the tile's and the tile's note."""

    out = []
    for n, workspace in enumerate(ids["workspaces"]):
        row = (
            await connection.execute(
                sa.text(
                    "SELECT w.default_search, l.q, l.view, c.query, t.query, t.note_query"
                    " FROM workspaces w, lists l, dashboard_cards c, dashboard_tiles t"
                    " WHERE w.id = :w AND l.id = :l AND c.id = :c AND t.id = :t"
                ),
                {"w": workspace, "l": ids["lists"][n], "c": ids["cards"][n], "t": ids["tiles"][n]},
            )
        ).one()
        out.append(tuple(row))
    return out


async def test_every_stored_layout_rows_reads_as_layout_tree_and_back(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, BEFORE)
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            ids = await _seed(connection, list(SEARCHES))

        said = _alembic(database_url, REVISION)

        async with engine.connect() as connection:
            after = await _stored(connection, ids)
        assert after == [(new, new, "rows", new, new, new) for new in SEARCHES.values()]
        # Three searches of the eight hold the term, in each of the five columns.
        assert "layout:rows -> layout:tree: 3 in workspaces" in said
        assert "layout:rows -> layout:tree: 3 in lists" in said
        assert "layout:rows -> layout:tree: 3 in dashboard_cards" in said
        assert "layout:rows -> layout:tree: 6 in dashboard_tiles" in said

        # Again, as after a stamp lost once it committed: nothing more to change.
        _alembic_run(database_url, "stamp", BEFORE)
        again = _alembic(database_url, REVISION)
        async with engine.connect() as connection:
            assert await _stored(connection, ids) == after
        assert "layout:rows -> layout:tree: 0 in lists" in again

        # The release before reads layout:rows only: the downgrade writes it so.
        _alembic_run(database_url, "downgrade", BEFORE)
        async with engine.connect() as connection:
            back = await _stored(connection, ids)
        assert [one[1] for one in back] == [
            "status:owned layout:rows",
            "tag:lab LAYOUT:rows sort:name",
            "tag:lab layout:rows",
            *list(SEARCHES)[3:],
        ]
    finally:
        await engine.dispose()


async def test_an_empty_database_migrates(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)

    said = _alembic(database_url, "head")

    for table in ("workspaces", "lists", "dashboard_cards", "dashboard_tiles"):
        assert f"layout:rows -> layout:tree: 0 in {table}" in said
