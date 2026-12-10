"""0068: a list kept with a one-way sort (``created_desc``, ``updated_desc``)
is sorted by ``added`` or ``changed``, newest first; every other list keeps
its sort. The downgrade gives the
code before it a ``changed`` list as ``updated_desc``.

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

BEFORE = "0067_drop_is_place"
REVISION = "0068_sorts_added_changed"


async def _sorts(engine) -> dict:
    async with engine.connect() as connection:
        found = await connection.execute(sa.text("SELECT id, sort, direction FROM lists"))
        return {row[0]: (row[1], row[2]) for row in found}


async def test_one_way_sorts_become_added_and_changed_newest_first(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    lists = {
        # (kind, sort, direction) as an older client kept them.
        "edited": ("dynamic", "updated_desc", None),
        "edited, said": ("static", "updated_desc", "desc"),
        "newest": ("dynamic", "created_desc", None),
        "newest, said": ("static", "created_desc", "desc"),
        "by name": ("dynamic", "name", None),
        "oldest": ("dynamic", "added", "asc"),
        "own order": ("static", "manual", None),
    }
    ids = {name: uuid4() for name in lists}
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            for name, (kind, sort, direction) in lists.items():
                await connection.execute(
                    sa.text(
                        "INSERT INTO lists (id, workspace_id, kind, name, name_key, sort,"
                        " direction) VALUES (:id, :workspace, :kind, :name, :name, :sort,"
                        " :direction)"
                    ),
                    {
                        "id": ids[name],
                        "workspace": workspace,
                        "kind": kind,
                        "name": name,
                        "sort": sort,
                        "direction": direction,
                    },
                )
        before = await _sorts(engine)

        _alembic(migrated_url, REVISION)
        assert await _sorts(engine) == {
            **before,
            ids["edited"]: ("changed", "desc"),
            ids["edited, said"]: ("changed", "desc"),
            ids["newest"]: ("added", "desc"),
            ids["newest, said"]: ("added", "desc"),
        }

        await engine.dispose()
        _downgrade(migrated_url, BEFORE)
        assert await _sorts(engine) == {
            **before,
            ids["edited"]: ("updated_desc", "desc"),
            # ``added`` was read by the code before too: it stays.
            ids["newest"]: ("added", "desc"),
            ids["newest, said"]: ("added", "desc"),
        }
    finally:
        await engine.dispose()
