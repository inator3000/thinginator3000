"""0031: every built-in row becomes the query card it is, in the format its
look was, keeping its id, page, place, column, span, click-through and
whether it is hidden; ``builtin`` and ``builtin_key`` go. The downgrade makes
the first such card of a page its built-in row again and any other card of a
format the rows of its search.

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
# What each built-in row is after 0031: kind, query, aggregate, field, top_n, title.
CONVERTED = {
    "recently_added": ("query", "-is:place sort:added:desc", "tiles", None, 10, "Recently added"),
    "places": ("query", "is:place !place sort:name", "places", None, 20, "Places"),
    "paid": ("query", "status:owned", "sum", "price", None, "What it cost"),
    "warranties_ending": (
        "query",
        "status:owned sort:warranty",
        "warranty",
        None,
        8,
        "Warranties ending",
    ),
    "maintenance_due": ("query", "status:owned", "due", None, 8, "Maintenance due"),
    "needs_attention": ("query", "status:owned", "missing", None, 5, "Needs attention"),
    "classes": ("query", "", "classes", None, 6, "Classes"),
}
INSERT = (
    "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, {key}query, aggregate,"
    ' field, top_n, title, position, "column", span, click_through, hidden) VALUES (:id,'
    " :workspace, :dashboard, :kind, {value}:query, :aggregate, :field, :top_n, :title,"
    " :position, :column, :span, :click_through, :hidden)"
)
SHAPE = "kind, query, aggregate, field, top_n, title"
PLACE = 'id, dashboard_id, position, "column", span, click_through, hidden'


def _insert(builtin_key: bool) -> sa.TextClause:
    if builtin_key:
        return sa.text(INSERT.format(key="builtin_key, ", value=":builtin_key, "))
    return sa.text(INSERT.format(key="", value=""))


def _card(workspace, dashboard, position, **card) -> dict:
    return {
        "id": uuid4(),
        "workspace": workspace,
        "dashboard": dashboard,
        "kind": "query",
        "query": "",
        "aggregate": "rows",
        "field": None,
        "top_n": 5,
        "title": None,
        "position": position,
        "column": "narrow",
        "span": "column",
        "click_through": True,
        "hidden": False,
        **card,
    }


def _builtin(workspace, dashboard, position, key, **card) -> dict:
    return _card(
        workspace,
        dashboard,
        position,
        kind="builtin",
        builtin_key=key,
        query=None,
        aggregate=None,
        top_n=None,
        **card,
    )


async def _rows(connection, columns: str) -> dict:
    found = await connection.execute(
        sa.text(f"SELECT id, {columns} FROM dashboard_cards ORDER BY dashboard_id, position")
    )
    return {row[0]: tuple(row[1:]) for row in found}


async def _refused(engine, card: dict) -> None:
    with pytest.raises(IntegrityError):
        async with engine.begin() as connection:
            await connection.execute(_insert(False), card)


async def test_built_in_rows_become_their_query_cards_and_come_back(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace, home, mixed = uuid4(), uuid4(), uuid4()
    # Home: every built-in in a column of its own choosing, one across the row,
    # one hidden, one not opening its search, out of the built-in order.
    keys = list(CONVERTED)
    builtins = [
        _builtin(
            workspace,
            home,
            position,
            key,
            column="wide" if position % 2 else "narrow",
            span="row" if key == "places" else "column",
            hidden=key == "classes",
            click_through=key != "paid",
        )
        for position, key in enumerate(reversed(keys), start=1)
    ]
    # A mixed page: built-in rows between a group, a chart and query cards,
    # one of which is a sum such as What it cost but titled otherwise.
    others = [
        _card(workspace, mixed, 0, kind="group", query=None, aggregate=None, top_n=None),
        _builtin(workspace, mixed, 1, "maintenance_due", column="wide"),
        _card(
            workspace,
            mixed,
            2,
            query="status:owned",
            aggregate="sum",
            field="price",
            top_n=None,
            title="Spent",
        ),
        _card(workspace, mixed, 3, query="tag:x", aggregate="top", field="price", top_n=3),
        _builtin(workspace, mixed, 4, "needs_attention", hidden=True),
        _card(workspace, mixed, 5, kind="chart", query="", aggregate="count", top_n=None),
    ]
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
                    {"id": mixed, "workspace": workspace, "name": "Mixed", "position": 1},
                ],
            )
            await connection.execute(_insert(True), builtins)
            for card in others:
                card.setdefault("builtin_key", None)
                if card["kind"] == "chart":
                    await connection.execute(
                        sa.text(
                            "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind,"
                            " query, aggregate, position, chart_by, chart_step, chart_steps)"
                            " VALUES (:id, :workspace, :dashboard, 'chart', '', 'count',"
                            " :position, 'added', 'month', 12)"
                        ),
                        card,
                    )
                else:
                    await connection.execute(_insert(True), card)
            places = await _rows(connection, PLACE)
            shapes = await _rows(connection, f"builtin_key, {SHAPE}")
        # 0030 has no format.
        await _refused(engine, {**_card(workspace, home, 99, aggregate="due"), "builtin_key": None})

        _alembic(migrated_url, REVISION)
        async with engine.begin() as connection:
            # Every row is where it was, as it was placed.
            assert await _rows(connection, PLACE) == places
            converted = await _rows(connection, SHAPE)
            columns = (await connection.execute(sa.text("SELECT * FROM dashboard_cards"))).keys()
        assert "builtin_key" not in columns
        for card in builtins:
            assert converted[card["id"]] == CONVERTED[card["builtin_key"]], card["builtin_key"]
        mixed_out = [converted[card["id"]] for card in others]
        assert mixed_out[1] == CONVERTED["maintenance_due"]
        assert mixed_out[4] == CONVERTED["needs_attention"]
        for index in (0, 2, 3, 5):
            assert mixed_out[index] == shapes[others[index]["id"]][1:]
        # No built-in kind any more; a format shows so many, by no field.
        await _refused(
            engine,
            _card(workspace, home, 99, kind="builtin", query=None, aggregate=None, top_n=None),
        )
        await _refused(engine, _card(workspace, home, 99, aggregate="due", top_n=None))
        await _refused(engine, _card(workspace, home, 99, aggregate="tiles", field="price"))
        await _refused(engine, _card(workspace, home, 99, aggregate="upkeep"))
        async with engine.begin() as connection:
            # A second Maintenance due on Home and another card of a format.
            extra = [
                _card(
                    workspace,
                    home,
                    20,
                    **dict(
                        zip(
                            ("kind", "query", "aggregate", "field", "top_n", "title"),
                            CONVERTED["maintenance_due"],
                        )
                    ),
                ),
                _card(
                    workspace,
                    home,
                    21,
                    query="is:place",
                    aggregate="places",
                    top_n=4,
                    title="Rooms",
                ),
            ]
            await connection.execute(_insert(False), extra)

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            assert {
                key: value
                for key, value in (await _rows(connection, PLACE)).items()
                if key in places
            } == places
            back = await _rows(connection, f"builtin_key, {SHAPE}")
        # The rows 0031 converted are as they were.
        assert {key: back[key] for key in shapes} == shapes
        # The second Maintenance due is its rows; so is any other format.
        assert back[extra[0]["id"]] == (
            None,
            "query",
            "status:owned",
            "rows",
            None,
            8,
            "Maintenance due",
        )
        assert back[extra[1]["id"]] == (None, "query", "is:place", "rows", None, 4, "Rooms")
        await _refused(engine, {**_card(workspace, home, 99, aggregate="due"), "builtin_key": None})
        # Up again from there.
        _alembic(migrated_url, REVISION)
    finally:
        await engine.dispose()
