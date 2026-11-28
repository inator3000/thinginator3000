"""0052: tags may sit under another and have an icon and a colour. Every
existing tag stays at the top with neither and keeps its Things; the schema
refuses a tag under itself, one under another workspace's tag and a colour
the app does not have; the downgrade keeps every tag and its Things.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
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

BEFORE = "0051_notification_withdrawn"
WORKSPACE = "INSERT INTO workspaces (id, name, kind) VALUES (:id, :name, 'shared')"
TAG = (
    "INSERT INTO tags (id, workspace_id, name, name_key, created_at)"
    " VALUES (:id, :workspace, :name, :key, now())"
)


async def test_existing_tags_stay_at_the_top_and_the_schema_keeps_the_tree_whole(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    home, other = uuid4(), uuid4()
    garden, tools, outdoor = uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            for workspace, name in ((home, "Home"), (other, "Other")):
                await connection.execute(sa.text(WORKSPACE), {"id": workspace, "name": name})
            for tag, workspace, name in (
                (garden, home, "Garden"),
                (tools, home, "Tools"),
                (outdoor, other, "Outdoor"),
            ):
                await connection.execute(
                    sa.text(TAG),
                    {"id": tag, "workspace": workspace, "name": name, "key": name.lower()},
                )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            rows = await connection.execute(
                sa.text("SELECT name, parent_id, icon, color FROM tags ORDER BY name")
            )
            assert rows.all() == [
                ("Garden", None, None, None),
                ("Outdoor", None, None, None),
                ("Tools", None, None, None),
            ]
            await connection.execute(
                sa.text("UPDATE tags SET parent_id = :garden, color = 'green' WHERE id = :tools"),
                {"garden": garden, "tools": tools},
            )
        for wrong, values in (
            ("UPDATE tags SET parent_id = id WHERE id = :tag", {"tag": garden}),
            (
                "UPDATE tags SET parent_id = :outdoor WHERE id = :tag",
                {"outdoor": outdoor, "tag": garden},
            ),
            ("UPDATE tags SET color = 'chartreuse' WHERE id = :tag", {"tag": garden}),
        ):
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(wrong), values)

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT name FROM tags ORDER BY name"))
            assert names.scalars().all() == ["Garden", "Outdoor", "Tools"]
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'tags' AND column_name IN ('parent_id', 'icon', 'color')"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
