"""The Things table: a class field's values on each listed Thing, sorts by any
column (a number field as a number, missing values last either way), on
pages that hold together, in a number of statements that does not grow with
the page."""

from __future__ import annotations

from urllib.parse import urlencode

import pytest
from sqlalchemy import event

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _page(alice, **query) -> dict:
    """``GET /api/things`` with repeatable parameters (``fields=[...]``)."""

    path = "/api/things?" + urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)
    return await alice.ok("GET", path)


async def _walk(alice, limit: int, **query) -> list[dict]:
    seen: list[dict] = []
    cursor = None
    while True:
        page = await _page(alice, limit=limit, cursor=cursor, **query)
        seen.extend(page["items"])
        assert len({item["id"] for item in seen}) == len(seen), "a page repeated a Thing"
        cursor = page["next_cursor"]
        if not page["has_more"]:
            assert page["total"] == len(seen)
            return seen


def _names(items: list[dict]) -> list[str]:
    return [item["name"] for item in items]


async def _servers(alice) -> dict:
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "RAM", "type": "number", "unit": "GB"},
                {"name": "Motherboard", "type": "text"},
                {"name": "Bays", "type": "item"},
            ],
        },
    )
    ram, board, _bays = (item["id"] for item in server["fields"])

    async def make(name: str, ram_gb: str | None = None, board_name: str | None = None) -> None:
        values = []
        if ram_gb is not None:
            values.append({"field_id": ram, "value": ram_gb})
        if board_name is not None:
            values.append({"field_id": board, "value": board_name})
        await alice.thing(name, class_ids=[server["id"]], field_values=values)

    # In an order no sort gives, so nothing passes by accident; 9 < 16 < 128
    # as numbers, the other way round as text.
    await make("Hulk", "128", "asus WS")
    await make("Bolt", "16", "Supermicro X11")
    await make("Zed", None, "")
    await make("Cube", "9", "ASRock")
    await make("Atom", "64.5")
    await alice.thing("Lamp")
    return server


RAM_UP = ["Cube", "Bolt", "Atom", "Hulk"]
# No RAM: Zed has the class and no value, Lamp not even the class. By name.
NO_RAM = ["Lamp", "Zed"]


@pytest.mark.parametrize("limit", [1, 2, 4, 50])
async def test_a_number_field_sorts_as_a_number_with_missing_values_last(
    api_database, limit
) -> None:
    alice = await member(api_database, f"ram{limit}")
    await _servers(alice)

    up = _names(await _walk(alice, limit, sort="field", sort_field="server.ram", direction="asc"))
    assert up == RAM_UP + NO_RAM
    down = _names(
        await _walk(alice, limit, sort="field", sort_field="Server.RAM", direction="desc")
    )
    assert down == RAM_UP[::-1] + NO_RAM, "missing values stay last going down"


async def test_a_text_field_sorts_in_any_case_with_blank_ones_last(api_database) -> None:
    alice = await member(api_database, "board")
    await _servers(alice)

    up = _names(await _walk(alice, 2, sort="field", sort_field="server.motherboard"))
    assert up == ["Cube", "Hulk", "Bolt", "Atom", "Lamp", "Zed"]


async def test_a_field_the_workspace_lacks_or_a_slot_sorts_by_name(api_database) -> None:
    alice = await member(api_database, "nofield")
    await _servers(alice)
    by_name = sorted(RAM_UP + NO_RAM)

    for path in ("server.gpu", "phone.storage", "server.bays"):
        items = await _walk(alice, 3, sort="field", sort_field=path, direction="desc")
        assert _names(items) == by_name, path


async def test_built_in_columns_sort_with_missing_values_last(api_database) -> None:
    alice = await member(api_database, "builtin")
    garage = await alice.thing("Garage", is_place=True)
    attic = await alice.thing("Attic", is_place=True)
    await alice.thing("Drill", parent_id=garage["id"], manufacturer="makita", quantity=2)
    await alice.thing("Saw", parent_id=attic["id"], manufacturer="Bosch", purchased_at="2024-05-01")
    await alice.thing("Tape", manufacturer="  ", quantity=10, purchased_at="2021-01-01")

    async def order(sort: str, direction: str = "asc") -> list[str]:
        return _names(await _walk(alice, 2, sort=sort, direction=direction))

    # Blank counts as missing; Attic and Garage have no maker either, by name.
    assert await order("maker") == ["Saw", "Drill", "Attic", "Garage", "Tape"]
    assert await order("maker", "desc") == ["Drill", "Saw", "Attic", "Garage", "Tape"]
    assert await order("quantity", "desc") == ["Tape", "Drill", "Attic", "Garage", "Saw"]
    assert await order("bought") == ["Tape", "Saw", "Attic", "Drill", "Garage"]
    # By the place a Thing is directly in; the top-level ones have none.
    assert await order("place") == ["Saw", "Drill", "Attic", "Garage", "Tape"]


async def test_a_built_in_column_by_its_path_sorts_as_that_column(api_database) -> None:
    alice = await member(api_database, "builtin-path")
    await alice.thing("aaa", manufacturer="Zebra", quantity=1, purchased_at="2024-05-01")
    await alice.thing("zzz", manufacturer="Acme", quantity=7, purchased_at="2021-01-01")
    await alice.thing("mmm")

    async def order(**query) -> list[str]:
        return _names(await _walk(alice, 2, **query))

    for path, sort in (
        ("details.manufacturer", "maker"),
        ("Details.Maker", "maker"),
        ("details.quantity", "quantity"),
        ("purchase.bought_on", "bought"),
    ):
        for direction in ("asc", "desc"):
            by_path = await order(sort="field", sort_field=path, direction=direction)
            assert by_path == await order(sort=sort, direction=direction), (path, direction)
    assert await order(sort="field", sort_field="details.manufacturer") == ["zzz", "aaa", "mmm"]
    # A built-in column there is no sort by still sorts as a field no Thing has: by name.
    assert await order(sort="field", sort_field="purchase.link") == ["aaa", "mmm", "zzz"]


async def test_each_item_carries_the_fields_asked_for(api_database) -> None:
    alice = await member(api_database, "fields")
    await _servers(alice)

    page = await _page(
        alice,
        sort="field",
        sort_field="server.ram",
        fields=["server.ram", "Server.Motherboard", "server.bays", "phone.storage"],
    )
    by_name = {item["name"]: item["fields"] for item in page["items"]}
    assert by_name["Atom"] == {
        "server.ram": "64.5",
        "Server.Motherboard": None,
        "server.bays": None,
        "phone.storage": None,
    }
    assert (
        by_name["Hulk"]["server.ram"] == "128"
        and by_name["Hulk"]["Server.Motherboard"] == "asus WS"
    )
    assert by_name["Lamp"]["server.ram"] is None
    plain = await _page(alice)
    assert all(item["fields"] == {} for item in plain["items"])


async def test_a_field_sort_needs_its_field_and_a_field_list_its_shape(api_database) -> None:
    alice = await member(api_database, "bad")
    for query, code in (
        ({"sort": "field"}, "thing.sort_field_invalid"),
        ({"sort": "name", "sort_field": "server.ram"}, "thing.sort_field_invalid"),
        ({"sort": "field", "sort_field": "ram"}, "thing.sort_field_invalid"),
        ({"fields": ["server.ram", "not a path"]}, "thing.fields_invalid"),
        ({"fields": [f"c.f{i}" for i in range(41)]}, "thing.fields_invalid"),
    ):
        path = "/api/things?" + urlencode(query, doseq=True)
        status, body, _ = await alice.call("GET", path)
        assert status == 422 and body["detail"]["code"] == code, (query, status, body)


async def test_a_cursor_of_one_fields_order_is_refused_by_another(api_database) -> None:
    alice = await member(api_database, "cursor")
    await _servers(alice)
    first = await _page(alice, limit=2, sort="field", sort_field="server.ram")
    status, _body, _ = await alice.call(
        "GET",
        "/api/things?"
        + urlencode(
            {
                "limit": 2,
                "sort": "field",
                "sort_field": "server.motherboard",
                "cursor": first["next_cursor"],
            }
        ),
    )
    assert status == 400, "the kit's answer to a cursor of another list"


async def test_a_table_page_takes_the_same_statements_for_few_things_as_for_many(
    api_database,
) -> None:
    alice = await member(api_database, "count")
    server = await _servers(alice)
    statements: list[str] = []

    def count(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    async def statements_for_page() -> int:
        statements.clear()
        event.listen(api_database.engine.sync_engine, "before_cursor_execute", count)
        try:
            page = await _page(
                alice,
                limit=50,
                sort="field",
                sort_field="server.ram",
                fields=["server.ram", "server.motherboard"],
            )
        finally:
            event.remove(api_database.engine.sync_engine, "before_cursor_execute", count)
        assert all("fields" in item for item in page["items"])
        return len(statements), len(page["items"])

    few, listed = await statements_for_page()
    assert listed == 6
    for index in range(14):
        await alice.thing(
            f"Rack {index}",
            class_ids=[server["id"]],
            field_values=[{"field_id": server["fields"][0]["id"], "value": str(index)}],
        )
    many, listed = await statements_for_page()
    assert listed == 20
    assert many == few, f"{few} statements for 6 Things, {many} for 20"
