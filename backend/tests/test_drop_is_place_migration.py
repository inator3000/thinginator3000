"""0067: no place flag. Every Thing keeps where it is and what it holds; the
built-in searches read as before without ``is:place``, a search too odd to
rewrite stays as written; an import's places count among its things. The
downgrade makes every Thing that holds one a place again.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

import json
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0066_recently_added_eight"
ODD = '"is:place" OR is:place'


async def _seed(connection) -> dict:
    ids = {name: uuid4() for name in ("w", "garage", "shelf", "drill", "lamp", "home", "group")}
    ids |= {f"list{n}": uuid4() for n in range(2)}
    ids |= {f"card{n}": uuid4() for n in range(2)}
    ids |= {f"tile{n}": uuid4() for n in range(2)}
    ids |= {"rule": uuid4(), "import": uuid4()}

    async def run(sql: str, **params) -> None:
        await connection.execute(sa.text(sql), params)

    await run(
        "INSERT INTO workspaces (id, name, kind, default_currency, default_search)"
        " VALUES (:w, 'Home', 'shared', 'EUR', 'status:owned -is:place')",
        w=ids["w"],
    )
    for name, parent, place in (
        ("garage", None, True),
        ("shelf", "garage", True),
        ("drill", "shelf", False),
        ("lamp", None, False),
    ):
        await run(
            "INSERT INTO things (id, workspace_id, parent_id, name, name_key, is_place)"
            " VALUES (:id, :w, :parent, :name, :name, :place)",
            id=ids[name],
            w=ids["w"],
            parent=ids[parent] if parent else None,
            name=name,
            place=place,
        )
    for n, q in enumerate(("tag:tools -is:place", ODD)):
        await run(
            "INSERT INTO lists (id, workspace_id, name, name_key, kind, q, view)"
            " VALUES (:id, :w, :name, :name, 'dynamic', :q, 'rows')",
            id=ids[f"list{n}"],
            w=ids["w"],
            name=f"list {n}",
            q=q,
        )
    await run(
        "INSERT INTO maintenance_rules (id, workspace_id, name, q) VALUES (:id, :w, 'Rooms', :q)",
        id=ids["rule"],
        w=ids["w"],
        q="IS:PLACE class:room",
    )
    await run(
        "INSERT INTO dashboards (id, workspace_id, name, position) VALUES (:id, :w, 'Home', 0)",
        id=ids["home"],
        w=ids["w"],
    )
    for n, (title, query, aggregate) in enumerate(
        (
            ("Recently added", "-is:place sort:added:desc", "tiles"),
            ("Places", "is:place !place sort:name", "places"),
        )
    ):
        await run(
            "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, query, aggregate,"
            " title, top_n, position, \"column\", span) VALUES (:id, :w, :d, 'query', :q, :a,"
            " :title, 8, :n, 'wide', 'column')",
            id=ids[f"card{n}"],
            w=ids["w"],
            d=ids["home"],
            q=query,
            a=aggregate,
            title=title,
            n=n,
        )
    await run(
        "INSERT INTO dashboard_cards (id, workspace_id, dashboard_id, kind, position,"
        " \"column\", span) VALUES (:id, :w, :d, 'group', 2, 'wide', 'row')",
        id=ids["group"],
        w=ids["w"],
        d=ids["home"],
    )
    for n, (label, query, note, note_query) in enumerate(
        (
            ("Things", "-is:place", "+{n} this week", "-is:place added>-7d"),
            ("Places", "is:place", "{n} top level", "is:place !place"),
        )
    ):
        await run(
            "INSERT INTO dashboard_tiles (id, workspace_id, card_id, position, label, query,"
            " aggregate, note, note_query) VALUES (:id, :w, :card, :n, :label, :q, 'count',"
            " :note, :note_query)",
            id=ids[f"tile{n}"],
            w=ids["w"],
            card=ids["group"],
            n=n,
            label=label,
            q=query,
            note=note,
            note_query=note_query,
        )
    await run(
        "INSERT INTO thing_imports (id, workspace_id, file_name, size_bytes, preview, result)"
        " VALUES (:id, :w, 'export.zip', 1, :preview, :result)",
        id=ids["import"],
        w=ids["w"],
        preview=json.dumps({"counts": {"places": 2, "things": 3, "photos": 1}}),
        result=json.dumps({"places": 2, "things": 3, "warnings": []}),
    )
    return ids


async def _searches(connection, ids: dict) -> dict:
    async def one(sql: str, **params):
        return (await connection.execute(sa.text(sql), params)).scalar_one()

    return {
        "default": await one("SELECT default_search FROM workspaces WHERE id = :id", id=ids["w"]),
        "lists": [
            await one("SELECT q FROM lists WHERE id = :id", id=ids[f"list{n}"]) for n in range(2)
        ],
        "rule": await one("SELECT q FROM maintenance_rules WHERE id = :id", id=ids["rule"]),
        "cards": [
            await one("SELECT query FROM dashboard_cards WHERE id = :id", id=ids[f"card{n}"])
            for n in range(2)
        ],
        "tiles": [
            tuple(
                (
                    await connection.execute(
                        sa.text("SELECT query, note_query FROM dashboard_tiles WHERE id = :id"),
                        {"id": ids[f"tile{n}"]},
                    )
                ).one()
            )
            for n in range(2)
        ],
    }


async def test_things_keep_their_tree_and_stored_searches_read_without_the_flag(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, BEFORE)
    engine = create_async_engine(database_url)
    tree = sa.text("SELECT name, parent_id FROM things ORDER BY name")
    try:
        async with engine.begin() as connection:
            ids = await _seed(connection)
            before = (await connection.execute(tree)).all()

        _alembic(database_url, "head")
        async with engine.begin() as connection:
            # Every Thing is where it was, holding what it held.
            assert (await connection.execute(tree)).all() == before
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'things' AND column_name = 'is_place'"
                )
            )
            assert columns.all() == []
            assert await _searches(connection, ids) == {
                "default": "status:owned",
                "lists": ["tag:tools", ODD],
                "rule": "has:children class:room",
                "cards": ["sort:added:desc", "has:children !place sort:name"],
                "tiles": [("", "added>-7d"), ("has:children", "has:children !place")],
            }
            preview, result = (
                await connection.execute(
                    sa.text("SELECT preview, result FROM thing_imports WHERE id = :id"),
                    {"id": ids["import"]},
                )
            ).one()
            assert preview == {"counts": {"things": 5, "photos": 1}}
            assert result == {"things": 5, "warnings": []}

        _downgrade(database_url, BEFORE)
        async with engine.begin() as connection:
            places = await connection.execute(
                sa.text("SELECT name, is_place FROM things ORDER BY name")
            )
            # What holds something is a place again.
            assert places.all() == [
                ("drill", False),
                ("garage", True),
                ("lamp", False),
                ("shelf", True),
            ]
            searches = await _searches(connection, ids)
            assert searches["default"] == "status:owned -is:place"
            assert searches["cards"] == ["-is:place sort:added:desc", "is:place !place sort:name"]
            assert searches["tiles"] == [
                ("-is:place", "-is:place added>-7d"),
                ("is:place", "is:place !place"),
            ]
    finally:
        await engine.dispose()
