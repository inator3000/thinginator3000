"""0022: a slot that accepted one class accepts a list of that one class; a
slot that took anything still does; a downgrade keeps each slot's first
accepted class.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_lists_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio


async def test_a_slots_one_class_becomes_a_list_of_it_and_comes_back(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0021_lists")
    engine = create_async_engine(migrated_url)
    workspace, server, drive, ssd = uuid4(), uuid4(), uuid4(), uuid4()
    storage, anything = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            for class_id, name in ((server, "Server"), (drive, "Drive"), (ssd, "SSD")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO thing_classes (id, workspace_id, name, name_key)"
                        " VALUES (:id, :w, :name, :key)"
                    ),
                    {"id": class_id, "w": workspace, "name": name, "key": name.lower()},
                )
            for position, (field_id, name, accepts) in enumerate(
                ((storage, "Storage", drive), (anything, "Extras", None))
            ):
                await connection.execute(
                    sa.text(
                        "INSERT INTO class_fields (id, workspace_id, class_id, position, name,"
                        " field_type, accepts_class_id)"
                        " VALUES (:id, :w, :c, :p, :name, 'item', :accepts)"
                    ),
                    {
                        "id": field_id,
                        "w": workspace,
                        "c": server,
                        "p": position,
                        "name": name,
                        "accepts": accepts,
                    },
                )
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            upgraded = (
                await connection.execute(
                    sa.text(
                        "SELECT field_id, class_id, position FROM class_field_accepts"
                        " ORDER BY field_id, position"
                    )
                )
            ).all()
            # The list takes a second class; the way back keeps the first.
            await connection.execute(
                sa.text(
                    "INSERT INTO class_field_accepts (field_id, class_id, position, workspace_id)"
                    " VALUES (:f, :c, 1, :w)"
                ),
                {"f": storage, "c": ssd, "w": workspace},
            )
        _downgrade(migrated_url, "0021_lists", dashboards_lost=True)
        async with engine.connect() as connection:
            back = dict(
                (
                    await connection.execute(
                        sa.text("SELECT id, accepts_class_id FROM class_fields")
                    )
                ).all()
            )
    finally:
        await engine.dispose()
    assert [tuple(row) for row in upgraded] == [(storage, drive, 0)]
    assert back == {storage: drive, anything: None}
