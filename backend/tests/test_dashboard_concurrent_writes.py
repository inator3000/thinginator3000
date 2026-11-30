"""Dashboard writes to one page, sent at the same time.

Each request alone is valid against the page it reads. Every dashboard write
takes the same lock first, so the second one reads the first one's result: a
card edit that lands is never undone by an Edit JSON save made from the page
before it, and two writes never deadlock into a 500. PostgreSQL only: SQLite
runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url, text

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUNDS = 12
TILES = [
    {"label": f"T{n}", "query": "-is:place", "note": "+{n}", "note_query": "is:place"}
    for n in range(8)
]


def _bundle(postgres_schema_database: str):
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    return database_bundle(url.render_as_string(hide_password=False), build_schema=False)


async def _home(alice) -> str:
    return (await alice.ok("GET", "/api/dashboards"))["dashboards"][0]["id"]


async def _cards(alice, page: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/dashboards/{page}/cards"))["cards"]


async def test_a_group_save_and_a_layout_save_at_once_both_land_on_postgresql(
    postgres_schema_database: str,
) -> None:
    async with _bundle(postgres_schema_database) as database:
        alice = await member(database, "alice")
        home = await _home(alice)
        cards = await _cards(alice, home)
        group = next(card for card in cards if card["kind"] == "group")
        order = [
            {"key": card["key"], "column": card["column"], "span": card["span"], "hidden": False}
            for card in cards
        ]
        for round_number in range(ROUNDS):
            # A real reorder each round: an unchanged layout writes no row.
            order.reverse()
            tiles = [{**tile, "label": f"R{round_number}"} for tile in TILES]
            (saved, _, _), (laid, _, _) = await asyncio.gather(
                alice.call(
                    "PUT",
                    f"/api/dashboard-cards/{group['id']}/group",
                    {"title": None, "tiles": tiles},
                ),
                alice.call("PUT", f"/api/dashboards/{home}/layout", {"cards": order}),
            )
            assert (saved, laid) == (200, 200), round_number
            after = await _cards(alice, home)
            assert [card["key"] for card in after] == [card["key"] for card in order]
            group_now = next(card for card in after if card["id"] == group["id"])
            assert {tile["label"] for tile in group_now["tiles"]} == {f"R{round_number}"}


def _card_edit(kind: str, card_id: str, title: str) -> tuple[str, str, dict]:
    """A request that retitles the card, as its own editor saves it."""

    if kind == "query":
        return "PATCH", f"/api/dashboard-cards/{card_id}", {"title": title}
    if kind == "group":
        return "PUT", f"/api/dashboard-cards/{card_id}/group", {"title": title, "tiles": TILES}
    return "PUT", f"/api/dashboard-cards/{card_id}/chart", {"title": title}


@pytest.mark.parametrize("kind", ["query", "group", "chart"])
async def test_a_card_edit_is_never_lost_to_an_edit_json_save_on_postgresql(
    postgres_schema_database: str, kind: str
) -> None:
    # Edit JSON's save replaces the page's cards with the definition it was
    # made from. Whichever of the two runs second must see the first: the
    # save is refused as stale, or the edit finds its card already replaced.
    # Never both answered 200 with the edit gone.
    async with _bundle(postgres_schema_database) as database:
        alice = await member(database, "alice")
        page = await _home(alice)
        if kind == "chart":
            await alice.ok("POST", f"/api/dashboards/{page}/charts", {"title": "Start"})
        elif kind == "query":
            await alice.ok(
                "POST", f"/api/dashboards/{page}/cards", {"query": "", "aggregate": "count"}
            )
        outcomes = set()
        for round_number in range(ROUNDS):
            card = next(card for card in await _cards(alice, page) if card["kind"] == kind)
            read = await alice.read(f"/api/dashboards/{page}/definition")
            title = f"Edit {round_number}"
            (saved, saved_body, _), (edited, edited_body, _) = await asyncio.gather(
                alice.call(
                    "PUT",
                    f"/api/dashboards/{page}/definition",
                    {"read_digest": read.digest, "definition": read},
                ),
                alice.call(*_card_edit(kind, card["id"], title)),
            )
            titles = [
                card["title"]
                for card in (await alice.ok("GET", f"/api/dashboards/{page}/definition"))["cards"]
            ]
            if edited == 200:
                assert saved == 409, (round_number, saved, saved_body)
                assert saved_body["detail"]["code"] == "dashboard.definition_stale"
                assert title in titles, round_number
            else:
                assert (saved, edited) == (200, 404), (round_number, saved, edited, edited_body)
                assert title not in titles
            outcomes.add((saved, edited))
        assert outcomes <= {(409, 200), (200, 404)}


async def test_a_thing_is_created_while_a_dashboard_save_is_under_way_on_postgresql(
    postgres_schema_database: str,
) -> None:
    # Dashboard writes wait only for each other. A page opened, a layout or
    # an import being saved must not hold up a Thing created in the same
    # workspace meanwhile, nor wait for one.
    async with _bundle(postgres_schema_database) as database:
        alice = await member(database, "alice")
        home = await _home(alice)
        cards = await _cards(alice, home)
        order = [
            {"key": card["key"], "column": card["column"], "span": card["span"], "hidden": False}
            for card in reversed(cards)
        ]
        async with database.engine.connect() as connection:
            # Holds a card row the layout save writes: the save takes its
            # locks first, then waits here, mid-way, until this lets go.
            transaction = await connection.begin()
            await connection.execute(
                text("SELECT id FROM dashboard_cards WHERE id = :id FOR UPDATE"),
                {"id": cards[0]["id"]},
            )
            layout = asyncio.create_task(
                alice.call("PUT", f"/api/dashboards/{home}/layout", {"cards": order})
            )
            await _until_a_backend_waits_for_a_lock(database)
            created = asyncio.create_task(alice.call("POST", "/api/things", {"name": "Meanwhile"}))
            done, _ = await asyncio.wait({created}, timeout=10)
            await transaction.rollback()
        status, _body, _ = await created
        assert created in done, "creating a Thing waited for the dashboard save"
        assert status == 201
        assert (await layout)[0] == 200
        assert [card["key"] for card in await _cards(alice, home)] == [c["key"] for c in order]


async def _until_a_backend_waits_for_a_lock(database) -> None:
    # Autocommit: each poll reads pg_stat_activity afresh.
    async with database.engine.connect() as connection:
        watcher = await connection.execution_options(isolation_level="AUTOCOMMIT")
        for _ in range(200):
            waiting = (
                await watcher.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity"
                        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                )
            ).scalar_one()
            if waiting:
                return
            await asyncio.sleep(0.05)
    raise AssertionError("the layout save never reached the held card")
