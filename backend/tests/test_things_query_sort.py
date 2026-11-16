"""``sort:`` in the query: a class field or a built-in sort, either direction,
several breaking ties, Things without the value last both ways, pages that
hold together, and a 422 for one that names no sort or stands out of place."""

from __future__ import annotations

import pytest

from tests.test_default_search import _set
from tests.test_things_query_api import _invalid
from tests.test_things_table import NO_RAM, RAM_UP, _names, _servers, _walk
from tests.test_workspaces_api import personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("limit", [1, 2, 50])
async def test_a_class_field_sorts_either_way_with_missing_values_last(api_database, limit) -> None:
    alice = await member(api_database, f"fieldsort{limit}")
    await _servers(alice)

    up = _names(await _walk(alice, limit, q="sort:server.ram"))
    down = _names(await _walk(alice, limit, q="sort:Server.RAM:desc"))
    said_up = _names(await _walk(alice, limit, q="sort:server.ram:asc"))

    assert up == said_up == [*RAM_UP, *NO_RAM]
    assert down == [*reversed(RAM_UP), *NO_RAM]


async def test_the_querys_sort_comes_before_the_one_asked_beside_it(api_database) -> None:
    alice = await member(api_database, "fieldsort-over")
    await _servers(alice)

    items = await _walk(alice, 2, q="sort:server.ram:desc", sort="name", direction="asc")

    assert _names(items) == [*reversed(RAM_UP), *NO_RAM]


async def test_more_sorts_break_ties_in_the_order_written(api_database) -> None:
    alice = await member(api_database, "sort-ties")
    await alice.thing("Bravo", price="5")
    await alice.thing("Alpha", price="5")
    await alice.thing("Delta", price="9")
    await alice.thing("Charlie", price="5")
    await alice.thing("Echo")

    by_price_then_name_down = _names(await _walk(alice, 1, q="sort:price sort:name:desc"))
    by_price_down_then_name = _names(await _walk(alice, 2, q="sort:price:desc"))

    assert by_price_then_name_down == ["Charlie", "Bravo", "Alpha", "Delta", "Echo"]
    # One sort alone: equal values by name, A to Z; no price last even descending.
    assert by_price_down_then_name == ["Delta", "Alpha", "Bravo", "Charlie", "Echo"]


async def test_sort_any_lets_go_of_the_sorts_before_it(api_database) -> None:
    alice = await member(api_database, "sort-any")
    # By price Alpha comes first, by name from Z Bravo does.
    await alice.thing("Bravo", price="9")
    await alice.thing("Alpha", price="1")

    items = await _walk(alice, 1, q="sort:price sort:any", sort="name", direction="desc")

    assert _names(items) == ["Bravo", "Alpha"]


async def test_a_sort_finds_every_thing_beside_the_terms_that_filter(api_database) -> None:
    alice = await member(api_database, "sort-filter")
    await alice.thing("Kept B", price="2")
    await alice.thing("Kept A", price="3")
    await alice.thing("Wanted", price="1", status="wanted")

    items = await _walk(alice, 50, q="status:owned sort:price")

    assert _names(items) == ["Kept B", "Kept A"]


@pytest.mark.parametrize(
    "key",
    ["name", "added", "bought", "price", "warranty", "status", "quantity", "maker", "place"],
)
@pytest.mark.parametrize("way", ["", ":desc"])
async def test_each_built_in_sort_holds_its_pages_together(api_database, key, way) -> None:
    alice = await member(api_database, f"sortkeys-{key}{way.strip(':')}")
    shelf = await alice.thing("Shelf", is_place=True)
    await alice.thing("Drill", price="80", purchased_at="2024-03-01", manufacturer="Bosch")
    await alice.thing(
        "Saw", price="15.5", quantity=2, warranty_until="2027-01-01", parent_id=shelf["id"]
    )
    await alice.thing("Tape", purchased_at="2023-05-05", status="wanted")
    await alice.thing("Glue", warranty_until="2026-06-01", manufacturer="  ")

    one_by_one = _names(await _walk(alice, 1, q=f"sort:{key}{way}"))
    in_one_page = _names(await _walk(alice, 50, q=f"sort:{key}{way}"))

    assert one_by_one == in_one_page
    assert sorted(one_by_one) == ["Drill", "Glue", "Saw", "Shelf", "Tape"]


async def test_built_in_sorts_put_things_without_the_value_last_both_ways(api_database) -> None:
    alice = await member(api_database, "sort-missing")
    await alice.thing("Old", purchased_at="2020-01-01", warranty_until="2025-01-01")
    await alice.thing("New", purchased_at="2024-01-01", warranty_until="2029-01-01")
    await alice.thing("Never")

    async def order(q: str) -> list[str]:
        return _names(await _walk(alice, 1, q=q))

    assert await order("sort:bought") == ["Old", "New", "Never"]
    assert await order("sort:bought:desc") == ["New", "Old", "Never"]
    assert await order("sort:warranty:desc") == ["New", "Old", "Never"]


@pytest.mark.parametrize(
    ("q", "message", "pointed"),
    [
        ("sort:size", 'There is no sort "size"', "size"),
        ("sort:price:sideways", 'There is no sort "price:sideways"', "price:sideways"),
        ("sort:rack.ram:desc", 'There is no class "rack"', "rack.ram"),
        ("sort:server.cpu", 'Server has no field "cpu"', "server.cpu"),
        ("sort:server.bays", "Server.Bays is a slot", "server.bays"),
        ("tag:a OR sort:price", "sort: stands on its own", "sort:price"),
        ("-sort:price", "sort: stands on its own", "sort:price"),
        ("tag:b (tag:a sort:price)", "sort: stands on its own", "sort:price"),
        # A group that is the whole query is a group all the same.
        ("(tag:a sort:price)", "sort: stands on its own", "sort:price"),
        ("((sort:price:desc))", "sort: stands on its own", "sort:price:desc"),
        ("sort:*", "sort takes :", "sort:*"),
        ("sort=price", "sort takes :", "sort=price"),
    ],
)
async def test_a_sort_that_names_no_sort_or_stands_out_of_place_is_a_422(
    api_database, q, message, pointed
) -> None:
    alice = await member(api_database, "sort-wrong")
    await _servers(alice)

    said, at = await _invalid(alice, q)

    assert said.startswith(message), said
    assert at == pointed


async def test_a_default_search_may_sort_and_a_wrong_sort_is_refused(api_database) -> None:
    alice = await member(api_database, "sort-default")
    await _servers(alice)
    space = await personal_id(alice)

    kept, body, _ = await _set(alice, space, "status:owned sort:server.ram:desc")
    refused, wrong, _ = await _set(alice, space, "status:owned sort:server.cpu")
    # Wrapped, the page would lay typed text beside it as `(…) drill`: refused here.
    wrapped, grouped, _ = await _set(alice, space, "(status:owned sort:price:desc)")

    assert kept == 200, body
    assert refused == 422, wrong
    assert wrapped == 422, grouped
