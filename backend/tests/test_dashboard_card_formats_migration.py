"""0031: a query card may be of a built-in card's format, which takes how
many it shows and no field, and a built-in row stays as it was; the
downgrade makes each such card the rows of its search, nothing else lost.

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

BEFORE = "0030_dashboards_v2"
REVISION = "0031_dashboard_card_formats"
FORMATS = ("tiles", "places", "warranty", "due", "missing", "classes")
INSERT = (
    "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, builtin_key, query,"
    " aggregate, field, top_n, title, position) VALUES (:id, :workspace, :dashboard, :kind,"
    " :builtin_key, :query, :aggregate, :field, :top_n, :title, :position)"
)
COLUMNS = "kind, builtin_key, query, aggregate, field, top_n, title"


def _card(workspace, dashboard, position, **card) -> dict:
    return {
        "id": uuid4(),
        "workspace": workspace,
        "dashboard": dashboard,
        "kind": "query",
        "builtin_key": None,
        "query": "",
        "aggregate": "rows",
        "field": None,
        "top_n": 5,
        "title": None,
        "position": position,
        **card,
    }


async def _rows(connection, dashboard) -> list[tuple]:
    return [
        tuple(row)
        for row in await connection.execute(
            sa.text(
                f"SELECT {COLUMNS} FROM dashboard_cards WHERE dashboard_id = :dashboard"
                " ORDER BY position"
            ),
            {"dashboard": dashboard},
        )
    ]


async def _refused(engine, card: dict) -> None:
    with pytest.raises(IntegrityError):
        async with engine.begin() as connection:
            await connection.execute(sa.text(INSERT), card)


async def test_formats_come_in_with_their_shape_and_go_back_as_rows(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, dashboard = uuid4(), uuid4()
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
                {"id": dashboard, "workspace": workspace},
            )
            await connection.execute(
                sa.text(INSERT),
                [
                    _card(
                        workspace,
                        dashboard,
                        0,
                        kind="builtin",
                        builtin_key="places",
                        query=None,
                        aggregate=None,
                        top_n=None,
                    ),
                    _card(workspace, dashboard, 1, aggregate="sum", field="price", top_n=None),
                ],
            )
            before = await _rows(connection, dashboard)
        # 0030 has no format.
        await _refused(engine, _card(workspace, dashboard, 9, aggregate="due"))

        _alembic(migrated_url, REVISION)
        async with engine.begin() as connection:
            # No row is touched: the built-in one stays built-in.
            assert await _rows(connection, dashboard) == before
            await connection.execute(
                sa.text(INSERT),
                [
                    _card(
                        workspace,
                        dashboard,
                        2 + index,
                        aggregate=name,
                        query=f"q{index}",
                        top_n=index + 1,
                        title=name.title(),
                    )
                    for index, name in enumerate(FORMATS)
                ],
            )
        # A format shows so many, by no field.
        await _refused(engine, _card(workspace, dashboard, 9, aggregate="due", top_n=None))
        await _refused(engine, _card(workspace, dashboard, 9, aggregate="tiles", field="price"))
        await _refused(engine, _card(workspace, dashboard, 9, aggregate="upkeep"))

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            assert await _rows(connection, dashboard) == [
                *before,
                *(
                    ("query", None, f"q{index}", "rows", None, index + 1, name.title())
                    for index, name in enumerate(FORMATS)
                ),
            ]
        await _refused(engine, _card(workspace, dashboard, 9, aggregate="due"))
        # Up again from there.
        _alembic(migrated_url, REVISION)
    finally:
        await engine.dispose()
