"""Sorting the Things list: the field, its direction, and pages that hold together."""

from __future__ import annotations

import base64
import json

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _walk(alice, limit: int, **query) -> list[dict]:
    """Every page of a listing, in order, asserting each page's total."""

    seen: list[dict] = []
    cursor = None
    while True:
        page = await alice.ok("GET", "/api/things", limit=limit, cursor=cursor, **query)
        seen.extend(page["items"])
        cursor = page["next_cursor"]
        if not page["has_more"]:
            assert page["total"] == len(seen)
            return seen


def _names(items: list[dict]) -> list[str]:
    return [item["name"] for item in items]


async def _priced(alice) -> None:
    # In an order that matches no sort, so nothing passes by accident.
    await alice.thing("No price A")
    await alice.thing("Batteries", price="420", quantity=3, currency="UAH")  # 1260
    await alice.thing("Free sticker", price="0")
    await alice.thing("No price B")
    await alice.thing("Monitor", price="999.99", currency="USD")
    await alice.thing("Cable", price="0.07", quantity=3)  # 0.21
    await alice.thing("Drill", price="1000")
    await alice.thing("No price C", quantity=5)


ASCENDING = ["Free sticker", "Cable", "Monitor", "Drill", "Batteries"]
UNPRICED = {"No price A", "No price B", "No price C"}


@pytest.mark.parametrize("limit", [1, 2, 3, 5, 50])
async def test_price_sorts_by_total_with_unpriced_things_last(api_database, limit) -> None:
    alice = await member(api_database, f"price{limit}")
    await _priced(alice)

    up = _names(await _walk(alice, limit, sort="price", direction="asc"))
    assert up[:5] == ASCENDING
    assert set(up[5:]) == UNPRICED and len(up) == 8

    down = _names(await _walk(alice, limit, sort="price", direction="desc"))
    assert down[:5] == ASCENDING[::-1]
    assert set(down[5:]) == UNPRICED and len(down) == 8


async def test_equal_totals_keep_one_order_across_pages(api_database) -> None:
    alice = await member(api_database, "ties")
    # The same total by different roads, and in different currencies.
    await alice.thing("Six", price="6", quantity=2, currency="USD")
    await alice.thing("Twelve", price="12")
    await alice.thing("Four", price="4", quantity=3, currency="UAH")
    await alice.thing("Three", price="3", quantity=4)

    for direction in ("asc", "desc"):
        whole = await _walk(alice, 50, sort="price", direction=direction)
        paged = await _walk(alice, 1, sort="price", direction=direction)
        ids = [item["id"] for item in whole]
        assert [item["id"] for item in paged] == ids
        assert ids == sorted(ids, reverse=direction == "desc")


@pytest.mark.parametrize("limit", [1, 2])
async def test_unpriced_things_page_without_gaps_or_repeats(api_database, limit) -> None:
    alice = await member(api_database, f"unpriced{limit}")
    for number in range(5):
        await alice.thing(f"Bare {number}")

    for direction in ("asc", "desc"):
        ids = [item["id"] for item in await _walk(alice, limit, sort="price", direction=direction)]
        assert len(ids) == len(set(ids)) == 5
        assert ids == sorted(ids, reverse=direction == "desc")


async def test_name_and_added_sort_both_ways(api_database) -> None:
    alice = await member(api_database, "both")
    for name in ("Беркут", "apple", "Яблуко", "Zebra"):
        await alice.thing(name)
    added = ["Беркут", "apple", "Яблуко", "Zebra"]
    by_name = ["apple", "zebra", "беркут", "яблуко"]

    up = _names(await _walk(alice, 2, sort="name", direction="asc"))
    assert [name.casefold() for name in up] == by_name
    down = _names(await _walk(alice, 2, sort="name", direction="desc"))
    assert [name.casefold() for name in down] == by_name[::-1]
    assert _names(await _walk(alice, 3, sort="added", direction="asc")) == added
    assert _names(await _walk(alice, 3, sort="added", direction="desc")) == added[::-1]


async def test_each_field_has_a_natural_direction(api_database) -> None:
    alice = await member(api_database, "natural")
    await alice.thing("Cheap", price="1")
    await alice.thing("Dear", price="9")

    assert _names(await _walk(alice, 1)) == ["Cheap", "Dear"]
    assert _names(await _walk(alice, 1, sort="name")) == ["Cheap", "Dear"]
    assert _names(await _walk(alice, 1, sort="added")) == ["Dear", "Cheap"]
    assert _names(await _walk(alice, 1, sort="price")) == ["Dear", "Cheap"]


async def test_older_sort_values_keep_working(api_database) -> None:
    alice = await member(api_database, "older")
    first = await alice.thing("First")
    await alice.thing("Second")
    await alice.ok("PATCH", f"/api/things/{first['id']}", {"notes": "touched"})

    assert _names(await _walk(alice, 1, sort="created_desc")) == ["Second", "First"]
    assert _names(await _walk(alice, 1, sort="updated_desc")) == ["First", "Second"]

    # ``added`` descending is ``created_desc``: a page begun under one goes on under the other.
    page = await alice.ok("GET", "/api/things", sort="created_desc", limit=1)
    rest = await alice.ok(
        "GET", "/api/things", sort="added", direction="desc", cursor=page["next_cursor"]
    )
    assert _names(rest["items"]) == ["First"]

    for sort in ("created_desc", "updated_desc"):
        status, body, _ = await alice.call("GET", "/api/things", sort=sort, direction="asc")
        assert status == 400 and body["detail"]["code"] == "thing.sort_conflict"


async def test_filters_and_search_work_with_every_sort(api_database) -> None:
    alice = await member(api_database, "filters")
    await alice.thing("Red lamp", price="30", status="wanted", tags=["Light"])
    await alice.thing("Blue lamp", price="20", tags=["Light"])
    await alice.thing("Green lamp", tags=["Light"])
    await alice.thing("Red chair", price="10")

    for sort, direction, expected in (
        ("price", "desc", ["Blue lamp", "Green lamp"]),
        ("price", "asc", ["Blue lamp", "Green lamp"]),
        ("name", "desc", ["Green lamp", "Blue lamp"]),
        ("added", "asc", ["Blue lamp", "Green lamp"]),
    ):
        found = await _walk(
            alice, 1, sort=sort, direction=direction, q="lamp", status="owned", tag="light"
        )
        assert _names(found) == expected, (sort, direction)


async def test_sort_stays_inside_the_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Alice's", price="5")
    await bob.thing("Bob's", price="7")

    assert _names(await _walk(alice, 1, sort="price")) == ["Alice's"]


async def test_a_cursor_does_not_cross_sorts_or_directions(api_database) -> None:
    alice = await member(api_database, "cross")
    for name in ("A", "B", "C"):
        await alice.thing(name, price="1")

    page = await alice.ok("GET", "/api/things", sort="price", direction="desc", limit=1)
    for query in ({"sort": "price", "direction": "asc"}, {"sort": "name"}, {"sort": "added"}):
        status, _body, _ = await alice.call(
            "GET", "/api/things", cursor=page["next_cursor"], **query
        )
        assert status == 400, query


@pytest.mark.parametrize(
    ("rank", "cents"),
    [("99999999999", "0"), ("2", "0"), ("0", "-1"), ("0", "1" + "0" * 400)],
)
async def test_a_price_cursor_with_foreign_keys_is_refused(api_database, rank, cents) -> None:
    alice = await member(api_database, "forged")
    await alice.thing("A", price="1")
    await alice.thing("B", price="2")

    page = await alice.ok("GET", "/api/things", sort="price", limit=1)
    raw = page["next_cursor"]
    payload = json.loads(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    payload["k"][0][1], payload["k"][1][1] = rank, cents
    forged = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")

    status, body, _ = await alice.call("GET", "/api/things", sort="price", cursor=forged)
    assert status == 400, body
