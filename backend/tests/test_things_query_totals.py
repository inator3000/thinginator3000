"""``total(...)`` in the query: what a Thing and everything inside it add up
to, however deep, each value counted once per piece, as a filter, a sort and
a table column; currencies never added together; anything not a number
refused with a message."""

from __future__ import annotations

import pytest
from sqlalchemy import event

from tests.test_csv_export import _get_rows
from tests.test_things_query_api import _invalid
from tests.test_things_table import _names, _page, _walk
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _rack(alice) -> dict[str, dict]:
    """Three levels below a rack, a quantity at each, and a Thing beside them
    that holds nothing.

    Rack 100 > Server 1000 > Board 300 > RAM 4 × 50; Server > Disk 2 × 80;
    Lamp 40 alone; Shelf (no price) > Cable 3 × 5.
    Totals: RAM 200, Board 500, Disk 160, Server 1660, Rack 1760, Lamp 40,
    Cable 15, Shelf 15."""

    made: dict[str, dict] = {}

    async def make(name: str, parent: str | None = None, **fields) -> None:
        if parent is not None:
            fields["parent_id"] = made[parent]["id"]
        if "price" in fields:
            fields.setdefault("currency", "EUR")
        made[name] = await alice.thing(name, **fields)

    await make("Rack", price="100")
    await make("Server", "Rack", price="1000")
    await make("Board", "Server", price="300")
    await make("RAM", "Board", price="50", quantity=4)
    await make("Disk", "Server", price="80", quantity=2)
    await make("Lamp", price="40")
    await make("Shelf")
    await make("Cable", "Shelf", price="5", quantity=3)
    return made


TOTAL_DOWN = ["Rack", "Server", "Board", "RAM", "Disk", "Lamp", "Cable", "Shelf"]


@pytest.mark.parametrize("limit", [1, 3, 50])
async def test_a_sort_by_total_price_adds_up_everything_inside_with_its_quantity(
    api_database, limit
) -> None:
    alice = await member(api_database, f"total-sort{limit}")
    await _rack(alice)

    down = _names(await _walk(alice, limit, q="sort:total(price):desc"))
    up = _names(await _walk(alice, limit, q="sort:TOTAL(Price)"))

    # 1760, 1660, 500, 200, 160, 40, then Cable and Shelf at 15 by name.
    assert down == ["Rack", "Server", "Board", "RAM", "Disk", "Lamp", "Cable", "Shelf"]
    assert up == ["Cable", "Shelf", "Lamp", "Disk", "RAM", "Board", "Server", "Rack"]


async def test_a_total_compares_as_a_number_with_every_operator_and_a_range(api_database) -> None:
    alice = await member(api_database, "total-filter")
    await _rack(alice)

    async def found(q: str) -> list[str]:
        return sorted(_names(await _walk(alice, 50, q=q)))

    assert await found("total(price)>1000") == ["Rack", "Server"]
    assert await found("total(price):>1000") == ["Rack", "Server"]
    assert await found("total(price)>=1660") == ["Rack", "Server"]
    assert await found("total(price)<20") == ["Cable", "Shelf"]
    assert await found("total(price)=500") == ["Board"]
    assert await found("total(price):160..500") == ["Board", "Disk", "RAM"]
    assert await found("total(price)>1000eur") == ["Rack", "Server"]
    assert await found("total(price)>1000usd") == []
    # Free of the Thing's own price: the shelf has none, its cable makes its total.
    assert await found("total(price):15 -price:*") == ["Shelf"]
    # ``-`` keeps exactly what the term leaves out.
    assert await found("-total(price)>1000") == ["Board", "Cable", "Disk", "Lamp", "RAM", "Shelf"]
    assert await found("total(price)>1000 total(price):any") == sorted(TOTAL_DOWN)
    assert await found("purchase.price>1000") == []


async def test_a_thing_holding_nothing_totals_its_own_value_or_has_none(api_database) -> None:
    alice = await member(api_database, "total-empty")
    await alice.thing("Priced", price="12.5", currency="EUR", quantity=2)
    await alice.thing("Bare")
    await alice.thing("Empty box", is_place=True)

    async def found(q: str) -> list[str]:
        return sorted(_names(await _walk(alice, 50, q=q)))

    assert await found("total(price)=25") == ["Priced"]
    assert await found("total(price):*") == ["Priced"]
    assert await found("!total(price)") == ["Bare", "Empty box"]
    assert await found("-total(price)<0") == ["Bare", "Empty box", "Priced"]
    # No total last in both directions, by name.
    assert _names(await _walk(alice, 1, q="sort:total(price)")) == ["Priced", "Bare", "Empty box"]
    assert _names(await _walk(alice, 1, q="sort:total(price):desc")) == [
        "Priced",
        "Bare",
        "Empty box",
    ]


async def test_currencies_are_never_added_together(api_database) -> None:
    alice = await member(api_database, "total-currency")
    box = await alice.thing("Box", price="100", currency="EUR")
    await alice.thing("Cable", parent_id=box["id"], price="30", currency="USD")
    await alice.thing("Plug", parent_id=box["id"], price="7", currency="EUR")
    await alice.thing("Mug", price="500", currency="EUR")

    async def found(q: str) -> list[str]:
        return sorted(_names(await _walk(alice, 50, q=q)))

    # Box holds EUR and USD: it has no one total to compare, and is not found
    # by any amount in any currency added up across them (137, 130 or 107).
    assert await found("total(price)>50") == ["Mug"]
    assert await found("total(price)=137") == []
    assert await found("total(price)<1000") == ["Cable", "Mug", "Plug"]
    # Each currency's part compares alone.
    assert await found("total(price)=107eur") == ["Box"]
    assert await found("total(price)=30usd") == ["Box", "Cable"]
    assert await found("total(price):*") == ["Box", "Cable", "Mug", "Plug"]
    assert await found("!total(price)") == []
    # Mixed: after every total, either way.
    assert _names(await _walk(alice, 1, q="sort:total(price):desc")) == [
        "Mug",
        "Cable",
        "Plug",
        "Box",
    ]
    assert _names(await _walk(alice, 1, q="sort:total(price)")) == ["Plug", "Cable", "Mug", "Box"]
    page = await _page(alice, q="sort:name", fields=["total(price)"], limit=50)
    shown = {item["name"]: item["fields"]["total(price)"] for item in page["items"]}
    assert shown == {
        "Box": "107.00 EUR + 30.00 USD",
        "Cable": "30.00 USD",
        "Mug": "500.00 EUR",
        "Plug": "7.00 EUR",
    }


async def test_a_thing_below_counts_when_it_has_the_things_own_status(api_database) -> None:
    alice = await member(api_database, "total-status")
    pc = await alice.thing("PC", price="1000", currency="EUR")
    await alice.thing("GPU", parent_id=pc["id"], price="500", currency="EUR")
    await alice.thing("Upgrade", parent_id=pc["id"], price="200", currency="EUR", status="wanted")
    build = await alice.thing("Build", status="wanted")
    await alice.thing("CPU", parent_id=build["id"], price="300", currency="EUR", status="wanted")
    await alice.thing("Old fan", parent_id=build["id"], price="9", currency="EUR", status="gone")

    page = await _page(
        alice, q="status:any sort:name", fields=["total(price)", "total(qty)"], limit=50
    )
    shown = {item["name"]: item["fields"]["total(price)"] for item in page["items"]}
    pieces = {item["name"]: item["fields"]["total(qty)"] for item in page["items"]}

    # The owned PC: what it and its owned contents cost, as its page's value says.
    assert shown["PC"] == "1500.00 EUR"
    # The wanted build: its wanted parts; it has no price of its own.
    assert shown["Build"] == "300.00 EUR"
    assert pieces == {
        "Build": "2",
        "CPU": "1",
        "GPU": "1",
        "Old fan": "1",
        "PC": "2",
        "Upgrade": "1",
    }


async def _servers_in_racks(alice) -> None:
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "RAM", "type": "number", "unit": "GB"},
                {"name": "Motherboard", "type": "text"},
                {"name": "Site", "type": "url"},
                {"name": "Bays", "type": "item"},
            ],
        },
    )
    ram = server["fields"][0]["id"]

    async def make(name: str, parent: dict | None, ram_gb: str | None, **fields) -> dict:
        values = [] if ram_gb is None else [{"field_id": ram, "value": ram_gb}]
        return await alice.thing(
            name,
            class_ids=[server["id"]],
            field_values=values,
            parent_id=parent["id"] if parent else None,
            **fields,
        )

    rack = await alice.thing("Rack A", is_place=True)
    blade = await make("Blade", rack, "64")
    # Two alike: 2 × 32 GB.
    await make("Node", blade, "32", quantity=2)
    await make("Lone", None, "8")
    # Has the class, no value.
    await make("Spare", rack, None)
    await alice.thing("Rack B", is_place=True)


async def test_a_number_field_totals_over_what_has_the_class_times_its_quantity(
    api_database,
) -> None:
    alice = await member(api_database, "total-field")
    await _servers_in_racks(alice)

    async def found(q: str) -> list[str]:
        return sorted(_names(await _walk(alice, 50, q=q)))

    # Rack A: 64 + 2 × 32; Blade the same; Node 64 (its two); Lone 8.
    assert await found("total(server.ram)=128") == ["Blade", "Rack A"]
    assert await found("total(Server.RAM)>=64GB") == ["Blade", "Node", "Rack A"]
    assert await found("!total(server.ram)") == ["Rack B", "Spare"]
    assert _names(await _walk(alice, 2, q="sort:total(server.ram):desc")) == [
        "Blade",
        "Rack A",
        "Node",
        "Lone",
        "Rack B",
        "Spare",
    ]
    page = await _page(alice, q="sort:name", fields=["total(server.ram)"], limit=50)
    shown = {item["name"]: item["fields"]["total(server.ram)"] for item in page["items"]}
    assert shown == {
        "Blade": "128",
        "Lone": "8",
        "Node": "64",
        "Rack A": "128",
        "Rack B": None,
        "Spare": None,
    }


@pytest.mark.parametrize(
    ("q", "message", "at"),
    [
        (
            "total(server.motherboard)>1",
            "total( ) adds up numbers: Server.Motherboard is a text field",
            "server.motherboard",
        ),
        (
            "sort:total(server.site)",
            "total( ) adds up numbers: Server.Site is a link field",
            "server.site",
        ),
        (
            "total(server.bays):*",
            "total( ) adds up numbers: Server.Bays is a slot",
            "server.bays",
        ),
        (
            "total(name)>1",
            "total( ) adds up price, qty or a number field (class.field), not name",
            "name",
        ),
        (
            "sort:total(bought)",
            "total( ) adds up price, qty or a number field (class.field), not bought",
            "bought",
        ),
        (
            "total(price):1eur..5usd",
            "A range is in one currency",
            "usd",
        ),
        ("total(price)>abc", "total(price) is a number: compare it with a number", "abc"),
        (
            "total(price)",
            "total(price) is compared, as in total(price)>1000, or sorted by: sort:total(price)",
            "total(price)",
        ),
        ("total(nope.ram)>1", 'There is no class "nope"', "nope"),
        ("(sort:total(price))", "sort: stands on its own: not in ( ), beside OR or after -", None),
        ("-total(price):any", None, None),
    ],
)
async def test_a_total_of_what_is_no_number_is_refused_with_a_message(
    api_database, q, message, at
) -> None:
    alice = await member(api_database, "total-refused")
    await _servers_in_racks(alice)

    said, span = await _invalid(alice, q)

    if message is not None:
        assert said == message
    if at is not None:
        assert span.casefold() == at


async def test_a_word_like_total_with_a_group_still_reads_as_before(api_database) -> None:
    alice = await member(api_database, "total-word")
    await alice.thing("total ram")
    await alice.thing("total cpu")
    await alice.thing("ram")

    found = sorted(_names(await _walk(alice, 50, q="total(ram OR cpu)")))

    assert found == ["total cpu", "total ram"]


async def test_a_total_column_comes_in_the_csv(api_database) -> None:
    alice = await member(api_database, "total-csv")
    await _rack(alice)

    rows = await _get_rows(alice, q="sort:name -place:*", columns=["name", "total(price)"])

    assert [(row["Name"], row["Price (incl. inside)"]) for row in rows] == [
        ("Lamp", "40.00 EUR"),
        ("Rack", "1760.00 EUR"),
        ("Shelf", "15.00 EUR"),
    ]


async def test_a_total_page_takes_the_same_statements_however_big_the_tree(api_database) -> None:
    alice = await member(api_database, "total-count")
    statements: list[str] = []
    seen: list[list[str]] = []

    def count(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    async def statements_for_page() -> tuple[int, int, int]:
        statements.clear()
        event.listen(api_database.engine.sync_engine, "before_cursor_execute", count)
        try:
            page = await _page(
                alice,
                q="total(price)>0 sort:total(price):desc",
                fields=["total(price)", "total(qty)"],
                limit=50,
            )
        finally:
            event.remove(api_database.engine.sync_engine, "before_cursor_execute", count)
        recursive = sum("RECURSIVE" in statement.upper() for statement in statements)
        # The page's own statements (its count and its rows), not those whose
        # IN list grows with the page.
        seen.append([one for one in statements if "RECURSIVE subtree(" in one])
        return len(statements), len(page["items"]), recursive

    await _rack(alice)
    few, listed, recursive = await statements_for_page()
    assert listed == 8
    parent = None
    for index in range(30):
        made = await alice.thing(
            f"Level {index}", price="1", currency="EUR", parent_id=parent and parent["id"]
        )
        parent = made
    many, listed, more_recursive = await statements_for_page()

    assert listed == 38
    assert many == few
    assert more_recursive == recursive
    # The same SQL for the same query, so the database keeps its prepared plans.
    assert len(seen[0]) == 2
    assert seen[0] == seen[1]
