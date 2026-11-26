"""0046: a workspace's label templates and each size's default. The upgrade
adds two tables on top of 0045_thing_bulk_edits and writes nothing; a
template's name is one per workspace whatever its case; a default names a
built-in template or one of the workspace's, never both, and goes with
either; the downgrade drops both tables and leaves the bulk edits as they were.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic
from tests.test_thing_bulk_edits_migration import _count, _exists

pytestmark = pytest.mark.asyncio

INSERT_TEMPLATE = sa.text(
    "INSERT INTO label_templates (id, workspace_id, name, name_key, size, definition)"
    " VALUES (:id, :workspace, :name, :key, '12x40', CAST(:definition AS jsonb))"
)
INSERT_DEFAULT = sa.text(
    "INSERT INTO label_template_defaults (id, workspace_id, size, builtin, template_id)"
    " VALUES (gen_random_uuid(), :workspace, :size, :builtin, :template)"
)


async def test_label_templates_come_after_thing_bulk_edits(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0045_thing_bulk_edits")
    engine = create_async_engine(migrated_url)
    workspace, template = uuid4(), uuid4()
    definition = json.dumps({"name": "Shelf", "size": "12x40", "items": []})
    try:
        async with engine.begin() as connection:
            assert not await _exists(connection, "label_templates")
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
        _alembic(migrated_url, "0046_label_templates")
        # Rerun-safe: a second upgrade over the tables leaves them as they are.
        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert await _count(connection, "label_templates") == 0, "writes nothing"
            assert await _count(connection, "label_template_defaults") == 0, "writes nothing"
            await connection.execute(
                INSERT_TEMPLATE,
                {
                    "id": template,
                    "workspace": workspace,
                    "name": "Shelf",
                    "key": "shelf",
                    "definition": definition,
                },
            )
            for row in (
                {"size": "12x40", "builtin": None, "template": template},
                {"size": "12x30", "builtin": "big-code", "template": None},
            ):
                await connection.execute(INSERT_DEFAULT, {"workspace": workspace, **row})
        for bad in (
            # The same name, in another case.
            (
                INSERT_TEMPLATE,
                {
                    "id": uuid4(),
                    "workspace": workspace,
                    "name": "SHELF",
                    "key": "shelf",
                    "definition": definition,
                },
            ),
            # Both a built-in and a template, or neither.
            (
                INSERT_DEFAULT,
                {
                    "workspace": workspace,
                    "size": "15x30",
                    "builtin": "big-code",
                    "template": template,
                },
            ),
            (
                INSERT_DEFAULT,
                {"workspace": workspace, "size": "15x30", "builtin": None, "template": None},
            ),
        ):
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(*bad)
        async with engine.begin() as connection:
            await connection.execute(
                sa.text("DELETE FROM label_templates WHERE id = :id"), {"id": template}
            )
            sizes = await connection.execute(sa.text("SELECT size FROM label_template_defaults"))
            assert list(sizes.scalars()) == ["12x30"], "a default goes with its template"
            await connection.execute(
                sa.text("DELETE FROM workspaces WHERE id = :id"), {"id": workspace}
            )
            assert await _count(connection, "label_template_defaults") == 0, "and the workspace"

        _downgrade(migrated_url, "0045_thing_bulk_edits")
        async with engine.begin() as connection:
            assert not await _exists(connection, "label_templates")
            assert not await _exists(connection, "label_template_defaults")
            version = await connection.execute(sa.text("SELECT version_num FROM alembic_version"))
            assert version.scalar_one() == "0045_thing_bulk_edits", "one step down, not two"
            assert await _exists(connection, "thing_bulk_edits"), "bulk edits kept"
    finally:
        await engine.dispose()
