"""0030: every workspace's dashboard becomes the shared "Home" with nothing
lost (list cards as searches of their list, Counts as a group of its four
tiles, each card in the column the page gave it), and the downgrade gives
v1 back: no list card, hidden flag, order, title or aggregate lost.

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

BEFORE = "0029_maintenance_digest"
REVISION = "0030_dashboards_v2"
V1_INSERT = (
    "INSERT INTO dashboard_cards (id, workspace_id, kind, builtin_key, list_id, aggregate,"
    " field, top_n, title, position, hidden) VALUES (:id, :workspace, :kind, :builtin_key,"
    " :list_id, :aggregate, :field, :top_n, :title, :position, :hidden)"
)
V1_COLUMNS = "kind, builtin_key, list_id, aggregate, field, top_n, title, hidden"


def _v1(workspace, position, **card) -> dict:
    return {
        "id": uuid4(),
        "workspace": workspace,
        "kind": "builtin",
        "builtin_key": None,
        "list_id": None,
        "aggregate": None,
        "field": None,
        "top_n": None,
        "title": None,
        "position": position,
        "hidden": False,
        **card,
    }


async def _v1_rows(connection, workspace) -> list[tuple]:
    return [
        tuple(row)
        for row in await connection.execute(
            sa.text(
                f"SELECT {V1_COLUMNS} FROM dashboard_cards WHERE workspace_id = :workspace"
                " ORDER BY position, id"
            ),
            {"workspace": workspace},
        )
    ]


async def test_v1_dashboards_become_home_and_come_back_whole(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    laid_out, untouched, servers, wishes = uuid4(), uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            for workspace in (laid_out, untouched):
                await connection.execute(
                    sa.text(
                        "INSERT INTO workspaces (id, name, kind, default_currency)"
                        " VALUES (:id, 'Home', 'shared', 'UAH')"
                    ),
                    {"id": workspace},
                )
            for list_id, name, key in (
                (servers, 'Rack "A"', 'rack "a"'),
                (wishes, "Wishes", "wishes"),
            ):
                await connection.execute(
                    sa.text(
                        "INSERT INTO lists (id, workspace_id, kind, name, name_key)"
                        " VALUES (:id, :workspace, 'dynamic', :name, :key)"
                    ),
                    {"id": list_id, "workspace": laid_out, "name": name, "key": key},
                )
            # A saved layout from before "classes" was a card: v1 showed it last.
            v1 = [
                _v1(
                    laid_out,
                    0,
                    kind="list",
                    list_id=servers,
                    aggregate="top",
                    field="price",
                    top_n=5,
                ),
                _v1(laid_out, 1, builtin_key="counts"),
                _v1(laid_out, 2, builtin_key="paid", hidden=True),
                _v1(laid_out, 3, kind="list", list_id=wishes, aggregate="count", title="Want"),
                _v1(laid_out, 4, builtin_key="recently_added"),
                _v1(laid_out, 5, builtin_key="places"),
                _v1(laid_out, 6, builtin_key="warranties_ending"),
                _v1(laid_out, 7, builtin_key="maintenance_due"),
                _v1(laid_out, 8, builtin_key="needs_attention", hidden=True),
                _v1(laid_out, 9, kind="list", list_id=wishes, aggregate="sum", field="price"),
            ]
            for card in v1:
                await connection.execute(sa.text(V1_INSERT), card)
            before = await _v1_rows(connection, laid_out)

        _alembic(migrated_url, REVISION)

        async with engine.begin() as connection:
            dashboards = list(
                await connection.execute(
                    sa.text("SELECT workspace_id, owner_id, name, position, id FROM dashboards")
                )
            )
            assert sorted((row[0], row[1], row[2], row[3]) for row in dashboards) == sorted(
                [(laid_out, None, "Home", 0), (untouched, None, "Home", 0)]
            )
            cards = [
                dict(row._mapping)
                for row in await connection.execute(
                    sa.text(
                        "SELECT id, kind, builtin_key, list_id, query, aggregate, field, top_n,"
                        ' title, hidden, "column", span, click_through, dashboard_id'
                        " FROM dashboard_cards WHERE workspace_id = :workspace"
                        " ORDER BY position, id"
                    ),
                    {"workspace": laid_out},
                )
            ]
            assert [
                (card["kind"], card["builtin_key"] or card["query"], card["column"], card["span"])
                for card in cards
            ] == [
                ("query", 'list:"Rack \\"A\\""', "wide", "column"),
                ("group", None, "wide", "row"),
                ("builtin", "paid", "narrow", "column"),
                ("query", 'list:"Wishes"', "narrow", "column"),
                ("builtin", "recently_added", "wide", "column"),
                ("builtin", "places", "wide", "column"),
                ("builtin", "warranties_ending", "narrow", "column"),
                ("builtin", "maintenance_due", "narrow", "column"),
                ("builtin", "needs_attention", "narrow", "column"),
                ("query", 'list:"Wishes"', "narrow", "column"),
                # The one v1 showed without a row, after the others.
                ("builtin", "classes", "narrow", "column"),
            ]
            top, counts, _paid, wanted, *_rest, summed, _classes = cards
            assert (top["aggregate"], top["field"], top["top_n"], top["title"]) == (
                "top",
                "price",
                5,
                'Rack "A"',
            )
            assert (top["list_id"], wanted["title"], summed["title"]) == (servers, "Want", "Wishes")
            assert [card["hidden"] for card in cards].count(True) == 2
            assert all(card["click_through"] for card in cards)
            tiles = list(
                await connection.execute(
                    sa.text(
                        "SELECT label, query, aggregate, tone, note, note_query FROM dashboard_tiles"
                        " WHERE card_id = :card ORDER BY position"
                    ),
                    {"card": counts["id"]},
                )
            )
            assert [tuple(tile) for tile in tiles] == [
                ("Things", "-is:place", "count", None, "+{n} this week", "-is:place added>-7d"),
                ("Places", "is:place", "count", None, "{n} top level", "is:place !place"),
                ("Wanted", "status:wanted -is:place", "count", "brand", "to get later", None),
                ("Gone", "status:gone -is:place", "count", None, "sold, given, thrown", None),
            ]
            # A workspace that never saved a layout has today's default as rows.
            default = [
                tuple(row)
                for row in await connection.execute(
                    sa.text(
                        'SELECT kind, builtin_key, "column", span FROM dashboard_cards'
                        " WHERE workspace_id = :workspace ORDER BY position, id"
                    ),
                    {"workspace": untouched},
                )
            ]
            assert default == [
                ("group", None, "wide", "row"),
                ("builtin", "recently_added", "wide", "column"),
                ("builtin", "places", "wide", "column"),
                *(
                    ("builtin", key, "narrow", "column")
                    for key in (
                        "paid",
                        "warranties_ending",
                        "maintenance_due",
                        "needs_attention",
                        "classes",
                    )
                ),
            ]

            # A card outlives its list now: its search says the list is gone.
            await connection.execute(sa.text("DELETE FROM lists WHERE id = :id"), {"id": servers})
            assert (
                await connection.execute(
                    sa.text("SELECT count(*) FROM dashboard_cards WHERE workspace_id = :w"),
                    {"w": laid_out},
                )
            ).scalar_one() == 11
            # v2 only: a second shared dashboard, a chart and a rows card, all gone on the way down.
            home = counts["dashboard_id"]
            second = uuid4()
            await connection.execute(
                sa.text(
                    "INSERT INTO dashboards (id, workspace_id, name, position)"
                    " VALUES (:id, :workspace, 'Garage', 1)"
                ),
                {"id": second, "workspace": laid_out},
            )
            for dashboard, extra in (
                (second, {"kind": "query", "aggregate": "count", "query": ""}),
                (home, {"kind": "query", "aggregate": "rows", "top_n": 5, "query": ""}),
                (
                    home,
                    {
                        "kind": "chart",
                        "aggregate": "count",
                        "query": "",
                        "chart_by": "added",
                        "chart_step": "month",
                        "chart_steps": 12,
                    },
                ),
            ):
                values = {"top_n": None, "chart_by": None, "chart_step": None, "chart_steps": None}
                values.update(extra)
                await connection.execute(
                    sa.text(
                        "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind,"
                        " query, aggregate, top_n, chart_by, chart_step, chart_steps, position)"
                        " VALUES (:id, :workspace, :dashboard, :kind, :query, :aggregate, :top_n,"
                        " :chart_by, :chart_step, :chart_steps, 20)"
                    ),
                    {"id": uuid4(), "workspace": laid_out, "dashboard": dashboard, **values},
                )

        # Shapes no card has are refused.
        refused = (
            {"kind": "query", "aggregate": None, "query": ""},
            {"kind": "query", "aggregate": "rows", "query": ""},  # rows without top_n
            {"kind": "query", "aggregate": "count", "query": None},
            {"kind": "group", "aggregate": "count"},
            {"kind": "builtin", "builtin_key": "counts"},
            {"kind": "query", "aggregate": "count", "query": "", "column": "middle"},
        )
        for change in refused:
            values = {
                "builtin_key": None,
                "aggregate": None,
                "query": None,
                "column": "narrow",
                **change,
            }
            with pytest.raises(IntegrityError):
                async with engine.begin() as connection:
                    await connection.execute(
                        sa.text(
                            "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind,"
                            ' builtin_key, aggregate, query, "column", position) VALUES (:id,'
                            " :workspace, :dashboard, :kind, :builtin_key, :aggregate, :query,"
                            " :column, 30)"
                        ),
                        {"id": uuid4(), "workspace": laid_out, "dashboard": home, **values},
                    )

        _downgrade(migrated_url, BEFORE, dashboards_lost=True)

        async with engine.connect() as connection:
            after = await _v1_rows(connection, laid_out)
            # The card of the deleted list could not be a list card again: it goes.
            expected = [row for row in before if row[2] != servers]
            # "classes" stays a row, where v1 showed it anyway.
            assert after == [*expected, ("builtin", "classes", None, None, None, None, None, False)]
            assert (
                await connection.execute(sa.text("SELECT to_regclass('dashboards')"))
            ).scalar_one() is None
        # v1's own rule is back: a card goes with its list.
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM lists WHERE id = :id"), {"id": wishes})
            assert [row[0] for row in await _v1_rows(connection, laid_out)] == ["builtin"] * 8
    finally:
        await engine.dispose()
