"""What Things cost is what was paid: the sum of the purchases recorded, each
in its own currency and, over time, on its own day. Buying more adds to it,
using stock up takes nothing from it, and every total in the app reads the
same: the dashboard's card and chart, a Thing's contents, ``sum(price)`` and
the CSV.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from sqlalchemy import delete

from db.models import ThingPurchase
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _months_ago(count: int, day: int = 5) -> str:
    today = datetime.now(UTC).date()
    months = today.year * 12 + today.month - 1 - count
    return date(months // 12, months % 12 + 1, day if count else 1).isoformat()


async def _chart(alice, by: str = "bought") -> dict:
    """The last four months of a "Spend per month" chart."""

    preview = await alice.ok(
        "POST",
        "/api/dashboard-charts/preview",
        {
            "query": "status:owned",
            "aggregate": "sum",
            "field": "price",
            "by": by,
            "step": "month",
            "steps": 4,
        },
    )
    return preview["chart"]


async def _spend(alice, by: str = "bought") -> dict[str, list[str]]:
    return {line["currency"]: line["values"] for line in (await _chart(alice, by))["series"]}


async def _card(alice) -> dict:
    """The "What it cost" card."""

    preview = await alice.ok(
        "POST",
        "/api/dashboard-cards/preview",
        {"query": "status:owned", "aggregate": "sum", "field": "price"},
    )
    return preview["result"]


async def _paid(alice) -> dict[str, str]:
    result = await _card(alice)
    paid = {line["currency"]: line["amount"] for line in result["lines"]}
    # The dashboard's own total is the card's.
    lines = (await alice.ok("GET", "/api/dashboard"))["paid_by_currency"]
    assert {line["currency"]: line["total"] for line in lines} == paid
    return paid


def _money(lines: list[dict]) -> dict[str, tuple[str, int]]:
    return {line["currency"]: (line["total"], line["things"]) for line in lines}


async def _csv(alice, path: str) -> list[dict]:
    status, _headers, body = await alice.download(path)
    assert status == 200, body
    return list(csv.DictReader(io.StringIO(body.decode("utf-8-sig"))))


async def _batteries(alice, **more) -> dict:
    """Ten bought for 10.00 two months ago, ten more for 50.00 this month."""

    batteries = await alice.thing(
        "Batteries",
        quantity=10,
        price="1.00",
        currency="EUR",
        purchased_at=_months_ago(2),
        **more,
    )
    await alice.ok(
        "POST",
        f"/api/things/{batteries['id']}/purchases",
        {"quantity": 10, "total": "50.00", "currency": "EUR", "purchased_at": _months_ago(0)},
    )
    return batteries


async def test_each_purchase_counts_in_its_own_month_and_all_of_them_in_the_total(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    batteries = await _batteries(alice)

    assert await _spend(alice) == {"EUR": ["0.00", "10.00", "0.00", "50.00"]}
    assert await _paid(alice) == {"EUR": "60.00"}
    # One Thing, bought twice.
    chart = await _chart(alice)
    assert (chart["things"], chart["series"][0]["things"]) == (1, 1)
    assert (await _card(alice))["valued"] == 1

    # Used up, or counted again: what was paid stays.
    for quantity in (4, 0, 30):
        await alice.ok("PATCH", f"/api/things/{batteries['id']}", {"quantity": quantity})
        assert await _spend(alice) == {"EUR": ["0.00", "10.00", "0.00", "50.00"]}
        assert await _paid(alice) == {"EUR": "60.00"}

    # By when the Thing was added, all it cost is on that day.
    assert await _spend(alice, "added") == {"EUR": ["0.00", "0.00", "0.00", "60.00"]}


async def test_purchases_in_two_currencies_count_each_in_its_own(api_database) -> None:
    alice = await member(api_database, "alice")
    batteries = await _batteries(alice)
    await alice.ok(
        "POST",
        f"/api/things/{batteries['id']}/purchases",
        {"quantity": 1, "total": "7.00", "currency": "USD", "purchased_at": _months_ago(1)},
    )
    # One with no day is in the total, on no month.
    await alice.ok(
        "POST",
        f"/api/things/{batteries['id']}/purchases",
        {"quantity": 1, "total": "3.00", "currency": "USD"},
    )

    assert await _spend(alice) == {
        "EUR": ["0.00", "10.00", "0.00", "50.00"],
        "USD": ["0.00", "0.00", "7.00", "0.00"],
    }
    assert await _paid(alice) == {"EUR": "60.00", "USD": "10.00"}
    # A CSV row has room for one currency, its price's; the last rows for all.
    rows = await _csv(alice, "/api/things.csv?totals=true")
    assert [(row["Name"], row["Total"], row["Currency"]) for row in rows] == [
        ("Batteries", "60.00", "EUR"),
        ("Total owned (1)", "60.00", "EUR"),
        ("Total owned (1)", "10.00", "USD"),
    ]
    # Still one Thing, in both lines.
    assert ((await _card(alice))["valued"], (await _chart(alice))["things"]) == (1, 1)


async def test_a_price_without_a_recorded_purchase_counts_by_the_things_own_day(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing(
        "Lamp", quantity=2, price="8.00", currency="EUR", purchased_at=_months_ago(1)
    )
    async with api_database.session_factory() as db:
        await db.execute(delete(ThingPurchase).where(ThingPurchase.thing_id == UUID(lamp["id"])))
        await db.commit()

    assert await _spend(alice) == {"EUR": ["0.00", "0.00", "16.00", "0.00"]}
    assert await _paid(alice) == {"EUR": "16.00"}


async def test_every_total_in_the_app_is_the_same(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.thing("Box", price="5.00", currency="EUR")
    batteries = await _batteries(alice, parent_id=box["id"])
    await alice.thing("Pen", parent_id=box["id"], price="60.50", currency="EUR")
    await alice.thing("Gift", parent_id=box["id"])
    # The latest one has no price; the ones before it cost what they did.
    tape = await alice.thing("Tape", parent_id=box["id"], price="2.00", currency="EUR")
    await alice.ok("POST", f"/api/things/{tape['id']}/purchases", {"purchased_at": _months_ago(0)})
    await alice.ok("PATCH", f"/api/things/{batteries['id']}", {"quantity": 3})

    assert await _paid(alice) == {"EUR": "127.50"}

    value = (await alice.ok("GET", f"/api/things/{box['id']}"))["contents_value"]
    assert _money(value["total"]) == {"EUR": ("122.50", 3)}
    assert _money(value["with_self"]) == {"EUR": ("127.50", 4)}
    # The gift alone has no price.
    assert value["unpriced"] == 1
    [place] = (await alice.ok("GET", "/api/places/tree"))["items"]
    assert _money(place["contents_value"]["total"]) == {"EUR": ("122.50", 3)}

    listed = await alice.ok("GET", "/api/things", q="sort:sum(price):desc", fields="sum(price)")
    assert [(item["name"], item["fields"]["sum(price)"]) for item in listed["items"]] == [
        ("Box", "127.50 EUR"),
        ("Pen", "60.50 EUR"),
        ("Batteries", "60.00 EUR"),
        ("Tape", "2.00 EUR"),
        ("Gift", None),
    ]
    for query, names in (
        ("sum(price)=60eur", ["Batteries"]),
        ("sum(price)>60", ["Box", "Pen"]),
        ("!sum(price)", ["Gift"]),
    ):
        found = (await alice.ok("GET", "/api/things", q=query))["items"]
        assert [item["name"] for item in found] == names, query

    rows = await _csv(alice, f"/api/things.csv?within={box['id']}&totals=true")
    assert [(row["Name"], row["Price"], row["Total"], row["Currency"]) for row in rows] == [
        ("Batteries", "5.00", "60.00", "EUR"),
        ("Gift", "", "", ""),
        ("Pen", "60.50", "60.50", "EUR"),
        ("Tape", "", "2.00", "EUR"),
        ("Total owned (3)", "", "122.50", "EUR"),
    ]


async def test_pieces_split_off_take_their_share_of_what_was_paid(api_database) -> None:
    """Three of the batteries go to the drawer: a Thing of their own, with what
    those three cost. The total and every month stay as they were."""

    alice = await member(api_database, "alice")
    batteries = await _batteries(alice)
    drawer = await alice.thing("Drawer")
    path = f"/api/things/{batteries['id']}"
    before = (await _spend(alice), await _paid(alice))

    async def split(quantity: int) -> tuple[dict, list[tuple]]:
        await alice.ok("POST", f"{path}/move", {"parent_id": drawer["id"], "quantity": quantity})
        found = await alice.ok(
            "GET", "/api/things", q="batteries sort:added:desc", parent_id=drawer["id"]
        )
        return found["items"][0], await _bought(alice, found["items"][0])

    three, bought = await split(3)
    assert (three["price"], bought) == ("5.00", [(_months_ago(0), 3, "15.00")])
    assert await _bought(alice, batteries) == [
        (_months_ago(0), 7, "35.00"),
        (_months_ago(2), 10, "10.00"),
    ]
    assert (await _spend(alice), await _paid(alice)) == before

    # More than the latest purchase has: the rest are of the one before it.
    twelve, bought = await split(12)
    assert (twelve["price"], bought) == (
        "5.00",
        [(_months_ago(0), 6, "30.00"), (_months_ago(2), 6, "6.00")],
    )
    rest = await alice.ok("GET", path)
    assert (rest["quantity"], rest["price"]) == (5, "5.00")
    assert await _bought(alice, batteries) == [
        (_months_ago(0), 1, "5.00"),
        (_months_ago(2), 4, "4.00"),
    ]
    assert (await _spend(alice), await _paid(alice)) == before


async def test_pieces_no_purchase_says_split_off_at_the_price_they_have(api_database) -> None:
    """One bought, three counted up by hand since: the source keeps the one
    bought with its price, and the part moved is recorded at the same price,
    so it has one too."""

    alice = await member(api_database, "alice")
    fans = await alice.thing("Fans", price="10.00", currency="EUR")
    path = f"/api/things/{fans['id']}"
    await alice.ok("PATCH", path, {"quantity": 4})
    assert await _paid(alice) == {"EUR": "10.00"}

    moved = await alice.ok("POST", f"{path}/move", {"parent_id": None, "quantity": 2})

    assert (moved["price"], await _bought(alice, moved)) == ("10.00", [(None, 2, "20.00")])
    assert await _bought(alice, fans) == [(None, 1, "10.00")]


async def test_a_total_that_does_not_divide_loses_no_cent_in_a_split(api_database) -> None:
    alice = await member(api_database, "alice")
    asset = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "fields": [{"name": "Cost", "type": "number", "follows": {"column": "price"}}],
        },
    )
    screws = await alice.thing("Screws", class_ids=[asset["id"]], quantity=3)
    path = f"/api/things/{screws['id']}"
    await alice.ok(
        "POST",
        f"{path}/purchases",
        {"quantity": 3, "total": "10.00", "currency": "EUR", "add_to_stock": False},
    )

    await alice.ok("POST", f"{path}/move", {"parent_id": None, "quantity": 2})

    assert await _paid(alice) == {"EUR": "10.00"}
    for thing in (await alice.ok("GET", "/api/things", q="screws"))["items"]:
        now = await alice.ok("GET", f"/api/things/{thing['id']}")
        [purchase] = (await alice.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]
        assert purchase["unit_price"] == now["price"]
        [cost] = now["applied_classes"][0]["fields"]
        assert float(cost["value"]) == float(now["price"])


async def _bought(alice, thing: dict) -> list[tuple]:
    items = (await alice.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]
    return [(item["purchased_at"], item["quantity"], item["total"]) for item in items]
