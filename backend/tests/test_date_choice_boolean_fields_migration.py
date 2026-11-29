"""0055: a class field may be a date, a choice (with its options) or a yes/no.
Every field from before keeps its type and has no options; the downgrade
stops while a field of a new type is left, and goes through once none is.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

import subprocess
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0054_oidc_identity_picture"
WORKSPACE = "INSERT INTO workspaces (id, name, kind) VALUES (:id, :name, 'shared')"
CLASS = (
    "INSERT INTO thing_classes (id, workspace_id, name, name_key) VALUES (:id, :w, 'Lens', 'lens')"
)
FIELD = (
    "INSERT INTO class_fields (id, workspace_id, class_id, position, name, field_type)"
    " VALUES (:id, :w, :c, :p, :name, :type)"
)


async def test_fields_keep_their_types_and_the_new_ones_need_the_upgrade(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, lens, mount = uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(WORKSPACE), {"id": workspace, "name": "Home"})
            await connection.execute(sa.text(CLASS), {"id": lens, "w": workspace})
            await connection.execute(
                sa.text(FIELD),
                {
                    "id": uuid4(),
                    "w": workspace,
                    "c": lens,
                    "p": 0,
                    "name": "Size",
                    "type": "number",
                },
            )
        with pytest.raises(sa.exc.IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text(FIELD),
                    {"id": mount, "w": workspace, "c": lens, "p": 1, "name": "M", "type": "choice"},
                )

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            rows = await connection.execute(
                sa.text("SELECT name, field_type, options FROM class_fields")
            )
            assert rows.all() == [("Size", "number", None)]
            await connection.execute(
                sa.text(FIELD),
                {"id": mount, "w": workspace, "c": lens, "p": 1, "name": "M", "type": "choice"},
            )
            await connection.execute(
                sa.text("UPDATE class_fields SET options = :options WHERE id = :id"),
                {"options": '["EF", "RF"]', "id": mount},
            )

        # A choice field left: the narrower type check refuses the downgrade.
        with pytest.raises(subprocess.CalledProcessError) as refused:
            _downgrade(migrated_url, BEFORE)
        assert "ck_class_fields_type" in refused.value.stderr
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("DELETE FROM class_fields WHERE id = :id"), {"id": mount}
            )
        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT name FROM class_fields"))
            assert names.scalars().all() == ["Size"]
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'class_fields' AND column_name = 'options'"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
