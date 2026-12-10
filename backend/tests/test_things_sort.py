"""Sorting the Things list: the field, its direction, and pages that hold together."""

from __future__ import annotations

import base64
import json
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from inator_backend_kit.pagination import CursorCodec

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _walk(alice, limit: int, **query) -> list[dict]:
    """Every page of a listing, in order, asserting each page's total."""

    seen: list[dict] = []
    ids: set[str] = set()
    cursor = None
    while True:
        page = await alice.ok("GET", "/api/things", limit=limit, cursor=cursor, **query)
        for item in page["items"]:
            # A cursor that disagrees with the order repeats a page for ever.
            assert item["id"] not in ids, ("repeated", item["name"], query)
            ids.add(item["id"])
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


async def test_changed_sorts_by_the_last_edit_both_ways(api_database) -> None:
    alice = await member(api_database, "changed")
    first = await alice.thing("First")
    second = await alice.thing("Second")
    await alice.thing("Third")
    # Edited after it was added, then the first after it: neither in the order added.
    await alice.ok("PATCH", f"/api/things/{second['id']}", {"notes": "touched"})
    await alice.ok("PATCH", f"/api/things/{first['id']}", {"notes": "touched"})
    last_edit = ["First", "Second", "Third"]

    # Newest first unless asked otherwise; every page size walks the same order.
    for limit in (1, 2, 3):
        assert _names(await _walk(alice, limit, sort="changed")) == last_edit
        assert _names(await _walk(alice, limit, sort="changed", direction="desc")) == last_edit
        assert _names(await _walk(alice, limit, sort="changed", direction="asc")) == last_edit[::-1]
    # Added keeps the order they came in.
    assert _names(await _walk(alice, 1, sort="added")) == ["Third", "Second", "First"]

    # An edit moves it to the front of the next walk.
    await alice.ok("PATCH", f"/api/things/{second['id']}", {"notes": "again"})
    assert _names(await _walk(alice, 1, sort="changed"))[0] == "Second"


async def test_the_one_way_sorts_are_gone(api_database) -> None:
    alice = await member(api_database, "gone")
    await alice.thing("Only")
    for sort in ("created_desc", "updated_desc"):
        status, _body, _ = await alice.call("GET", "/api/things", sort=sort)
        assert status == 422, sort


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


def _with_price_keys(cursor: str, rank: str, cents: str) -> str:
    payload = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    payload["k"][0][1], payload["k"][1][1] = rank, cents
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")


@pytest.mark.parametrize(
    ("rank", "cents"),
    [("99999999999", "0"), ("2", "0"), ("0", "-1"), ("0", str(10**21)), ("0", "1" + "0" * 400)],
)
async def test_a_price_cursor_with_foreign_keys_is_refused(api_database, rank, cents) -> None:
    alice = await member(api_database, "forged")
    await alice.thing("A", price="1")
    await alice.thing("B", price="2")

    page = await alice.ok("GET", "/api/things", sort="price", limit=1)
    forged = _with_price_keys(page["next_cursor"], rank, cents)

    status, body, _ = await alice.call("GET", "/api/things", sort="price", cursor=forged)
    assert status == 400, body


@pytest.mark.parametrize("cents", [2**63 - 1, 2**63, 10**20, 10**21 - 1])
async def test_a_price_cursor_past_any_integer_column_is_still_answered(
    api_database, cents
) -> None:
    alice = await member(api_database, "large")
    await alice.thing("A", price="1")
    await alice.thing("B", price="2")

    page = await alice.ok("GET", "/api/things", sort="price", limit=1)
    large = _with_price_keys(page["next_cursor"], "0", str(cents))

    rest = await alice.ok("GET", "/api/things", sort="price", cursor=large)
    assert _names(rest["items"]) == ["B", "A"]


async def test_the_largest_totals_page_like_any_other(api_database) -> None:
    if api_database.engine.dialect.name == "sqlite":
        pytest.skip("SQLite computes totals in floats, exact up to 2^53 cents")
    alice = await member(api_database, "largest")
    await alice.thing("Cheap", price="1")
    # Just past what a 64-bit integer holds in cents.
    await alice.thing("Dear", price="92233720368.55", quantity=1_000_000)
    # The most the contract lets a Thing total.
    await alice.thing("Dearest", price="999999999999.99", quantity=1_000_000)

    ascending = ["Cheap", "Dear", "Dearest"]
    assert _names(await _walk(alice, 1, sort="price", direction="asc")) == ascending
    assert _names(await _walk(alice, 1, sort="price", direction="desc")) == ascending[::-1]


TOMORROW = datetime.now(UTC) + timedelta(days=1)


@pytest.mark.parametrize(
    ("sort", "named", "key", "rest"),
    [
        ("name", "name", "b", ["cherry"]),
        # Newest first, each under the name its cursors had when it was a sort of its own.
        ("added", "created_desc", TOMORROW, ["cherry", "apple"]),
        ("changed", "updated_desc", TOMORROW, ["cherry", "apple"]),
    ],
)
async def test_cursors_handed_out_before_directions_keep_working(
    api_database, sort, named, key, rest
) -> None:
    alice = await member(api_database, "old")
    await alice.thing("apple")
    await alice.thing("cherry")

    # Spelled out on purpose: this is what clients hold from before ``direction``.
    codec = CursorCodec(namespace="thinginator.things", sort=named, key_types=(type(key), UUID))
    cursor = codec.encode(
        key,
        UUID(int=0),
        query={
            "q": "",
            "parent_id": None,
            "top_level": False,
            "within": None,
            "status": None,
            "tag": None,
            "class_id": None,
            "slotted": None,
        },
    )

    page = await alice.ok("GET", "/api/things", sort=sort, cursor=cursor)
    assert _names(page["items"]) == rest


async def _warrantied(alice) -> None:
    # In an order that matches no sort, so nothing passes by accident.
    await alice.thing("No warranty A")
    await alice.thing("Drill", warranty_until="2027-03-01")
    await alice.thing("Old phone", warranty_until="2019-05-20")
    await alice.thing("No warranty B", price="5")
    await alice.thing("Monitor", warranty_until="2026-12-31")
    await alice.thing("Камера", warranty_until="2031-01-15")
    await alice.thing("No warranty C")


ENDS_SOONEST = ["Old phone", "Monitor", "Drill", "Камера"]
NO_WARRANTY = {"No warranty A", "No warranty B", "No warranty C"}


@pytest.mark.parametrize("limit", [1, 2, 3, 4, 50])
async def test_warranty_sorts_by_end_date_with_the_rest_last(api_database, limit) -> None:
    alice = await member(api_database, f"warranty{limit}")
    await _warrantied(alice)

    up = _names(await _walk(alice, limit, sort="warranty", direction="asc"))
    assert up[:4] == ENDS_SOONEST
    assert set(up[4:]) == NO_WARRANTY and len(up) == 7

    down = _names(await _walk(alice, limit, sort="warranty", direction="desc"))
    assert down[:4] == ENDS_SOONEST[::-1]
    assert set(down[4:]) == NO_WARRANTY and len(down) == 7


async def test_warranty_starts_with_the_one_ending_soonest(api_database) -> None:
    alice = await member(api_database, "warranty-natural")
    await alice.thing("Later", warranty_until="2030-01-01")
    await alice.thing("Sooner", warranty_until="2027-01-01")

    assert _names(await _walk(alice, 1, sort="warranty")) == ["Sooner", "Later"]


@pytest.mark.parametrize("limit", [1, 2])
async def test_equal_warranty_ends_and_none_page_in_one_order(api_database, limit) -> None:
    alice = await member(api_database, f"warranty-ties{limit}")
    for number in range(3):
        await alice.thing(f"Same {number}", warranty_until="2028-06-30")
    for number in range(3):
        await alice.thing(f"None {number}")

    for direction in ("asc", "desc"):
        found = await _walk(alice, limit, sort="warranty", direction=direction)
        same = [item["id"] for item in found if item["name"].startswith("Same")]
        bare = [item["id"] for item in found if item["name"].startswith("None")]
        assert [item["name"][:4] for item in found] == ["Same"] * 3 + ["None"] * 3
        assert same == sorted(same, reverse=direction == "desc")
        assert bare == sorted(bare, reverse=direction == "desc")


async def test_warranty_sort_keeps_filters_and_the_workspace(api_database) -> None:
    alice = await member(api_database, "warranty-filters")
    bob = await member(api_database, "warranty-bob")
    await alice.thing("Lamp late", warranty_until="2029-01-01", tags=["Light"])
    await alice.thing("Lamp early", warranty_until="2027-01-01", tags=["Light"])
    await alice.thing("Lamp bare", tags=["Light"])
    await alice.thing("Lamp wanted", warranty_until="2026-12-01", status="wanted", tags=["Light"])
    await bob.thing("Lamp of Bob's", warranty_until="2026-11-30", tags=["Light"])

    found = await _walk(alice, 1, sort="warranty", q="lamp", status="owned", tag="light")
    assert _names(found) == ["Lamp early", "Lamp late", "Lamp bare"]


async def test_a_warranty_cursor_does_not_cross_into_another_sort(api_database) -> None:
    alice = await member(api_database, "warranty-cross")
    for name in ("A", "B", "C"):
        await alice.thing(name, warranty_until="2028-01-01", price="1")

    page = await alice.ok("GET", "/api/things", sort="warranty", limit=1)
    for query in (
        {"sort": "warranty", "direction": "desc"},
        {"sort": "price", "direction": "asc"},
        {"sort": "added", "direction": "asc"},
    ):
        status, _body, _ = await alice.call(
            "GET", "/api/things", cursor=page["next_cursor"], **query
        )
        assert status == 400, query


@pytest.mark.parametrize("rank", ["2", "-1", "99999999999"])
async def test_a_warranty_cursor_with_a_foreign_rank_is_refused(api_database, rank) -> None:
    alice = await member(api_database, "warranty-forged")
    await alice.thing("A", warranty_until="2028-01-01")
    await alice.thing("B")

    page = await alice.ok("GET", "/api/things", sort="warranty", limit=1)
    cursor = page["next_cursor"]
    payload = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    payload["k"][0][1] = rank
    forged = base64.urlsafe_b64encode(json.dumps(payload).encode()).decode().rstrip("=")

    status, body, _ = await alice.call("GET", "/api/things", sort="warranty", cursor=forged)
    assert status == 400, body
