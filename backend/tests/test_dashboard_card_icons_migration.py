"""0033: a card's own icon. The cards there are keep everything and have
none; a card takes a name or an emoji of up to 32; the downgrade takes the
icons away and keeps the cards.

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

BEFORE = "0032_thing_import_refs"
CARD = (
    "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, query, aggregate,"
    ' title, position, "column", span, click_through, hidden) VALUES (:id, :workspace,'
    " :dashboard, 'query', 'tag:bike', 'count', 'Bikes', 0, 'narrow', 'column', true, false)"
)
SHAPE = 'kind, query, aggregate, title, position, "column", span, click_through, hidden'


async def test_cards_take_an_icon_of_their_own_and_lose_only_it_on_a_downgrade(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, home, card = uuid4(), uuid4(), uuid4()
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
                    " VALUES (:id, :workspace, 'Home', 0)"
                ),
                {"id": home, "workspace": workspace},
            )
            await connection.execute(
                sa.text(CARD), {"id": card, "workspace": workspace, "dashboard": home}
            )
            before = (
                await connection.execute(sa.text(f"SELECT {SHAPE} FROM dashboard_cards"))
            ).one()

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            row = (
                await connection.execute(sa.text(f"SELECT {SHAPE}, icon FROM dashboard_cards"))
            ).one()
            assert tuple(row)[:-1] == tuple(before) and row.icon is None
            # A tag flag is 14 UTF-16 units; 32 code points is the column's most.
            for icon in ("maintenance", "🏴󠁧󠁢󠁳󠁣󠁴󠁿", "x" * 32):
                await connection.execute(
                    sa.text("UPDATE dashboard_cards SET icon = :icon"), {"icon": icon}
                )
                stored = await connection.execute(sa.text("SELECT icon FROM dashboard_cards"))
                assert stored.scalar_one() == icon
        with pytest.raises(DBAPIError):
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text("UPDATE dashboard_cards SET icon = :icon"), {"icon": "x" * 33}
                )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            assert (
                await connection.execute(sa.text(f"SELECT {SHAPE} FROM dashboard_cards"))
            ).one() == before
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'dashboard_cards' AND column_name = 'icon'"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
