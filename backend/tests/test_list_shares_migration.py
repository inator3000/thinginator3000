"""0025: a list's public link is a row of its own. Existing lists are not
shared; a list has one link at most, two lists never share a token, the
link goes with its list, and the table goes again on a downgrade.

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

INSERT = (
    "INSERT INTO list_shares (list_id, workspace_id, nonce, token_hash)"
    " VALUES (:list_id, :workspace, :nonce, :hash)"
)


async def test_list_shares_hold_one_link_per_list_and_go_with_it(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0024_dashboard_cards")
    engine = create_async_engine(migrated_url)
    workspace, wishlist, other = uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            for list_id, name in ((wishlist, "Wishlist"), (other, "Other")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO lists (id, workspace_id, kind, name, name_key)"
                        " VALUES (:id, :workspace, 'static', :name, :key)"
                    ),
                    {"id": list_id, "workspace": workspace, "name": name, "key": name.lower()},
                )
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            count = await connection.execute(sa.text("SELECT count(*) FROM list_shares"))
            assert count.scalar_one() == 0, "no list is shared by the migration"
            await connection.execute(
                sa.text(INSERT),
                {"list_id": wishlist, "workspace": workspace, "nonce": "n1", "hash": "a" * 64},
            )
        for row in (
            {"list_id": wishlist, "nonce": "n2", "hash": "b" * 64},
            {"list_id": other, "nonce": "n3", "hash": "a" * 64},
        ):
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(INSERT), {**row, "workspace": workspace})
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM lists WHERE id = :id"), {"id": wishlist})
            count = await connection.execute(sa.text("SELECT count(*) FROM list_shares"))
            assert count.scalar_one() == 0, "the link goes with its list"

        _downgrade(migrated_url, "0024_dashboard_cards", dashboards_lost=True)
        async with engine.begin() as connection:
            found = await connection.execute(sa.text("SELECT to_regclass('list_shares')"))
            assert found.scalar_one() is None
    finally:
        await engine.dispose()
