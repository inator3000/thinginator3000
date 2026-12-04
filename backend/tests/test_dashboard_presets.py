"""The "Add card" presets of the built-in cards a search says as well: each
preset's card finds what the built-in one shows (``GET /api/dashboard``), so a
page without the built-in can have it as a query card.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import Thing
from tests.things_support import member

pytestmark = pytest.mark.asyncio

# As the card dialog's presets fill them in (DashboardCardDialog.vue).
RECENTLY_ADDED = {"query": "sort:added:desc", "aggregate": "rows", "top_n": 8}
WHAT_IT_COST = {"query": "status:owned", "aggregate": "sum", "field": "price"}
WARRANTIES_ENDING = {
    "query": "status:owned warranty:-7d..+30d sort:warranty",
    "aggregate": "rows",
    "top_n": 8,
}


async def _preview(who, body: dict) -> dict:
    card = await who.ok("POST", "/api/dashboard-cards/preview", body)
    return card["result"]


def _names(result: dict) -> list[str]:
    return [row["thing"]["name"] for row in result["rows"]]


async def test_recently_added_finds_the_newest_things(api_database) -> None:
    alice = await member(api_database, "preset-added")
    garage = await alice.thing("Garage")
    now = datetime.now(UTC)
    # What holds them is a Thing too, the oldest here.
    for age, thing in enumerate(
        [*[await alice.thing(f"Thing {n}", parent_id=garage["id"]) for n in range(12)], garage]
    ):
        async with api_database.session_factory() as db:
            await db.execute(
                update(Thing)
                .where(Thing.id == UUID(thing["id"]))
                .values(created_at=now - timedelta(hours=age + 1))
            )
            await db.commit()

    board = await alice.ok("GET", "/api/dashboard")
    shown = [thing["name"] for thing in board["recently_added"]]
    # Two rows of four tiles: the 8 newest of the 12.
    assert shown == [f"Thing {age}" for age in range(8)]
    assert _names(await _preview(alice, RECENTLY_ADDED)) == shown
    # A new workspace's Home card shows the same 8.
    home = (await alice.ok("GET", "/api/dashboards"))["dashboards"][0]["id"]
    cards = (await alice.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    (recent,) = [card for card in cards if card.get("title") == "Recently added"]
    assert recent["top_n"] == 8
    assert _names(recent["result"]) == shown


async def test_what_it_cost_adds_up_the_owned_things_as_the_built_in_does(api_database) -> None:
    alice = await member(api_database, "preset-paid")
    await alice.thing("Drill", price="100.25", currency="EUR", quantity=2)
    await alice.thing("Cable", price="4.20", currency="USD", quantity=3)
    await alice.thing("Shelf", price="80", currency="EUR")
    await alice.thing("Sold", price="999", currency="EUR", status="gone")
    await alice.thing("Wish", price="50", currency="EUR", status="wanted")
    await alice.thing("Free")

    board = await alice.ok("GET", "/api/dashboard")
    paid = [(line["currency"], Decimal(line["total"])) for line in board["paid_by_currency"]]
    assert paid == [("EUR", Decimal("280.50")), ("USD", Decimal("12.60"))]
    result = await _preview(alice, WHAT_IT_COST)
    assert [(line["currency"], Decimal(line["amount"])) for line in result["lines"]] == paid


async def test_warranties_ending_finds_the_built_in_window(api_database) -> None:
    """The workspace's default windows: ended up to 7 days ago, ending within
    30 days, both ends counted; owned Things only, the soonest first."""

    alice = await member(api_database, "preset-warranty")
    today = datetime.now(UTC).date()
    for name, days in {
        "Long gone": -8,
        "Ended": -7,
        "Today": 0,
        "Soon": 3,
        "Month": 30,
        "Later": 31,
    }.items():
        await alice.thing(name, warranty_until=(today + timedelta(days=days)).isoformat())
    await alice.thing("Sold", status="gone", warranty_until=(today + timedelta(days=2)).isoformat())
    await alice.thing("None")

    board = await alice.ok("GET", "/api/dashboard")
    shown = [row["thing"]["name"] for row in board["warranties_ending"]]
    assert shown == ["Ended", "Today", "Soon", "Month"]
    assert _names(await _preview(alice, WARRANTIES_ENDING)) == shown
