"""0027: reservations of a static list's Things. Existing lists take none;
only a static list can take them; a reservation is of one item, once per
visitor, at least one, and goes with its item; a downgrade takes it all
away again.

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

RESERVE = (
    "INSERT INTO list_reservations (id, workspace_id, list_item_id, holder_hash, name, count)"
    " VALUES (:id, :workspace, :item, :holder, :name, :count)"
)


async def test_list_reservations_are_kept_per_item_and_go_with_it(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0026_list_description")
    engine = create_async_engine(migrated_url)
    workspace, wishlist, saved, thing, item = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            for list_id, kind, name in ((wishlist, "static", "Wishlist"), (saved, "dynamic", "S")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO lists (id, workspace_id, kind, name, name_key)"
                        " VALUES (:id, :workspace, :kind, :name, :key)"
                    ),
                    {
                        "id": list_id,
                        "workspace": workspace,
                        "kind": kind,
                        "name": name,
                        "key": name,
                    },
                )
            await connection.execute(
                sa.text(
                    "INSERT INTO things (id, workspace_id, name, name_key, is_place, status,"
                    " quantity, details_shown, purchase_shown, created_at, updated_at)"
                    " VALUES (:id, :workspace, 'Drill', 'drill', false, 'wanted', 1, true, true,"
                    " now(), now())"
                ),
                {"id": thing, "workspace": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO list_items (id, workspace_id, list_id, thing_id, position)"
                    " VALUES (:id, :workspace, :list_id, :thing, 0)"
                ),
                {"id": item, "workspace": workspace, "list_id": wishlist, "thing": thing},
            )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            modes = await connection.execute(sa.text("SELECT DISTINCT reservations FROM lists"))
            assert list(modes.scalars()) == ["off"], "no list takes reservations by the migration"
            await connection.execute(
                sa.text("UPDATE lists SET reservations = 'shown' WHERE id = :id"), {"id": wishlist}
            )
            row = {"workspace": workspace, "item": item, "name": None}
            await connection.execute(
                sa.text(RESERVE), {**row, "id": uuid4(), "holder": "a" * 64, "count": 1}
            )
        refused = (
            ("UPDATE lists SET reservations = 'shown' WHERE id = :id", {"id": saved}),
            ("UPDATE lists SET reservations = 'maybe' WHERE id = :id", {"id": wishlist}),
            (RESERVE, {**row, "id": uuid4(), "holder": "a" * 64, "count": 1}),
            (RESERVE, {**row, "id": uuid4(), "holder": "b" * 64, "count": 0}),
            (RESERVE, {**row, "id": uuid4(), "holder": "c" * 64, "count": 1, "name": ""}),
            (RESERVE, {**row, "id": uuid4(), "holder": "d" * 64, "count": 1, "item": uuid4()}),
            (
                RESERVE,
                {**row, "id": uuid4(), "holder": "e" * 64, "count": 1, "workspace": uuid4()},
            ),
        )
        for statement, values in refused:
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(statement), values)
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM things WHERE id = :id"), {"id": thing})
            count = await connection.execute(sa.text("SELECT count(*) FROM list_reservations"))
            assert count.scalar_one() == 0, "the reservation goes with its item and its Thing"

        _downgrade(migrated_url, "0026_list_description", dashboards_lost=True)
        async with engine.begin() as connection:
            found = await connection.execute(sa.text("SELECT to_regclass('list_reservations')"))
            assert found.scalar_one() is None
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'lists' AND column_name = 'reservations'"
                )
            )
            assert columns.first() is None
        _alembic(migrated_url, "head")
    finally:
        await engine.dispose()
