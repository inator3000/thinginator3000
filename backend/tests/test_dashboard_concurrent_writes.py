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
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUNDS = 12
TILES = [
    {"label": f"T{n}", "query": "-is:place", "note": "+{n}", "note_query": "is:place"}
    for n in range(8)
]


def _bundle(postgres_database: str):
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    return database_bundle(url.render_as_string(hide_password=False))


async def _home(alice) -> str:
    return (await alice.ok("GET", "/api/dashboards"))["dashboards"][0]["id"]


async def _cards(alice, page: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/dashboards/{page}/cards"))["cards"]


async def test_a_group_save_and_a_layout_save_at_once_both_land_on_postgresql(
    postgres_database: str,
) -> None:
    async with _bundle(postgres_database) as database:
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
    postgres_database: str, kind: str
) -> None:
    # Edit JSON's save replaces the page's cards with the definition it was
    # made from. Whichever of the two runs second must see the first: the
    # save is refused as stale, or the edit finds its card already replaced.
    # Never both answered 200 with the edit gone.
    async with _bundle(postgres_database) as database:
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
            read = await alice.ok("GET", f"/api/dashboards/{page}/definition")
            title = f"Edit {round_number}"
            (saved, saved_body, _), (edited, edited_body, _) = await asyncio.gather(
                alice.call(
                    "PUT", f"/api/dashboards/{page}/definition", {"read": read, "definition": read}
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
