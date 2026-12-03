"""0066: a Recently added card in a column that still shows the old default
10 shows 8 (two rows of four tiles); one set to another number keeps it, as
do one across the row (five a row: 10 is two whole rows) and any other card
showing 10. The downgrade puts the 8s back to 10.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0065_asset_ids_issued"
REVISION = "0066_recently_added_eight"
RECENT = "-is:place sort:added:desc"


def _card(workspace, dashboard, position, query, aggregate, top_n, title=None, span="column"):
    return {
        "id": uuid4(),
        "workspace": workspace,
        "dashboard": dashboard,
        "query": query,
        "aggregate": aggregate,
        "top_n": top_n,
        "title": title,
        "position": position,
        "span": span,
    }


async def _shown(engine) -> dict:
    async with engine.connect() as connection:
        found = await connection.execute(sa.text("SELECT id, top_n FROM dashboard_cards"))
        return {row[0]: row[1] for row in found}


async def test_recently_added_at_ten_shows_eight_and_comes_back(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, home, garage = uuid4(), uuid4(), uuid4()
    default = _card(workspace, home, 1, RECENT, "tiles", 10, "Recently added")
    # The same card on another page, renamed: still at the old default.
    renamed = _card(workspace, garage, 1, RECENT, "tiles", 10, "New in the garage")
    fewer = _card(workspace, garage, 2, RECENT, "tiles", 6, "Recently added")
    more = _card(workspace, garage, 3, RECENT, "tiles", 12, "Recently added")
    # Across the row: five a row, so its 10 are two whole rows.
    across = _card(workspace, garage, 7, RECENT, "tiles", 10, "Recently added", span="row")
    # Ten of something else: as rows, tiles of another search, a top.
    as_rows = _card(workspace, garage, 4, RECENT, "rows", 10)
    other_tiles = _card(workspace, garage, 5, "tag:tools sort:added:desc", "tiles", 10)
    top = _card(workspace, garage, 6, RECENT, "top", 10)
    top["field"] = "price"
    cards = [default, renamed, fewer, more, across, as_rows, other_tiles, top]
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
                    "INSERT INTO dashboards (id, workspace_id, name, position)"
                    " VALUES (:id, :workspace, :name, :position)"
                ),
                [
                    {"id": home, "workspace": workspace, "name": "Home", "position": 0},
                    {"id": garage, "workspace": workspace, "name": "Garage", "position": 1},
                ],
            )
            for card in cards:
                card.setdefault("field", None)
                await connection.execute(
                    sa.text(
                        "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind,"
                        ' query, aggregate, field, top_n, title, position, "column", span,'
                        " click_through, hidden) VALUES (:id, :workspace, :dashboard, 'query',"
                        " :query, :aggregate, :field, :top_n, :title, :position, 'wide',"
                        " :span, true, false)"
                    ),
                    card,
                )
        before = await _shown(engine)

        _alembic(migrated_url, REVISION)
        after = await _shown(engine)
        assert after == {
            **before,
            default["id"]: 8,
            renamed["id"]: 8,
        }

        await engine.dispose()
        _downgrade(migrated_url, BEFORE)
        assert await _shown(engine) == before
    finally:
        await engine.dispose()
