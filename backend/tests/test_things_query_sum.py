"""``sum(...)`` in the query: the name of ``total(...)`` the search shows
first. Everything ``total(...)`` does, ``sum(...)`` does the same, as a
filter, a sort and a column; ``total(...)`` keeps working, saved lists and
searches written with it included."""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, upload_own
from tests.homebox_support import run_queued_import
from tests.test_csv_export import _get_rows
from tests.test_lists_export import _lists, _server
from tests.test_things_query_api import _invalid
from tests.test_things_query_totals import TOTAL_DOWN, _rack, _servers_in_racks
from tests.test_things_table import _names, _page, _walk
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _found(alice, q: str) -> list[str]:
    return sorted(_names(await _walk(alice, 50, q=q)))


@pytest.mark.parametrize("limit", [1, 3, 50])
async def test_a_sort_by_sum_orders_as_the_total_does(api_database, limit) -> None:
    alice = await member(api_database, f"sum-sort{limit}")
    await _rack(alice)

    down = _names(await _walk(alice, limit, q="sort:sum(price):desc"))
    up = _names(await _walk(alice, limit, q="sort:SUM(Price)"))

    assert down == TOTAL_DOWN
    assert down == _names(await _walk(alice, limit, q="sort:total(price):desc"))
    assert up == ["Cable", "Shelf", "Lamp", "Disk", "RAM", "Board", "Server", "Rack"]


async def test_a_sum_filters_with_every_operator_as_the_total_does(api_database) -> None:
    alice = await member(api_database, "sum-filter")
    await _rack(alice)

    assert await _found(alice, "sum(price)>1000") == ["Rack", "Server"]
    assert await _found(alice, "sum(price)>2000") == []
    assert await _found(alice, "sum(price):160..500") == ["Board", "Disk", "RAM"]
    assert await _found(alice, "sum(price)>1000eur") == ["Rack", "Server"]
    assert await _found(alice, "sum(price)<20 sort:sum(price)") == ["Cable", "Shelf"]
    assert await _found(alice, "-sum(price)>1000") == [
        "Board",
        "Cable",
        "Disk",
        "Lamp",
        "RAM",
        "Shelf",
    ]
    assert await _found(alice, "sum(qty)>=5") == ["Board", "Rack", "Server"]
    assert await _found(alice, "sum(price):15 -price:*") == ["Shelf"]


async def test_sum_and_total_are_one_key(api_database) -> None:
    alice = await member(api_database, "sum-key")
    await _rack(alice)

    # ``:any`` lets go of the same key under its other name.
    assert await _found(alice, "total(price)>1000 sum(price):any") == sorted(TOTAL_DOWN)
    assert await _found(alice, "sum(price)>1000 total(price):any") == sorted(TOTAL_DOWN)


async def test_nothing_to_sum_and_something_to_sum(api_database) -> None:
    alice = await member(api_database, "sum-empty")
    await alice.thing("Priced", price="12.5", currency="EUR", quantity=2)
    await alice.thing("Bare")

    assert await _found(alice, "sum(price)=25") == ["Priced"]
    assert await _found(alice, "sum(price):*") == ["Priced"]
    assert await _found(alice, "!sum(price)") == ["Bare"]
    assert await _found(alice, "!sum(price):*") == ["Bare"]


async def test_a_sum_of_a_number_field_and_its_column(api_database) -> None:
    alice = await member(api_database, "sum-field")
    await _servers_in_racks(alice)

    assert await _found(alice, "sum(server.ram)=128") == ["Blade", "Rack A"]
    page = await _page(
        alice, q="sort:name", fields=["sum(server.ram)", "total(server.ram)"], limit=50
    )
    shown = {
        item["name"]: (item["fields"]["sum(server.ram)"], item["fields"]["total(server.ram)"])
        for item in page["items"]
    }
    assert shown["Rack A"] == ("128", "128")
    assert shown["Lone"] == ("8", "8")
    assert shown["Spare"] == (None, None)


@pytest.mark.parametrize(
    ("q", "message", "at"),
    [
        (
            "sum(price)",
            "sum(price) is compared, as in sum(price)>1000, or sorted by: sort:sum(price)",
            "sum(price)",
        ),
        (
            "sum(name)>1",
            "sum( ) adds up price, qty or a number field (class.field), not name",
            "name",
        ),
        (
            "sort:sum(bought)",
            "sum( ) adds up price, qty or a number field (class.field), not bought",
            "bought",
        ),
        (
            "sum(server.motherboard)>1",
            "sum( ) adds up numbers: Server.Motherboard is a text field",
            "server.motherboard",
        ),
        ("sum(price)>abc", "sum(price) is a number: compare it with a number", "abc"),
        # Written as total( ), the message says total( ).
        (
            "total(name)>1",
            "total( ) adds up price, qty or a number field (class.field), not name",
            "name",
        ),
    ],
)
async def test_a_sum_of_what_is_no_number_is_refused_in_its_own_words(
    api_database, q, message, at
) -> None:
    alice = await member(api_database, "sum-refused")
    await _servers_in_racks(alice)

    said, span = await _invalid(alice, q)

    assert said == message
    assert span.casefold() == at


async def test_a_word_like_sum_with_a_group_still_reads_as_words(api_database) -> None:
    alice = await member(api_database, "sum-word")
    await alice.thing("sum ram")
    await alice.thing("sum cpu")
    await alice.thing("ram")

    assert await _found(alice, "sum(ram OR cpu)") == ["sum cpu", "sum ram"]


async def test_a_list_saved_with_total_keeps_finding_and_one_takes_sum(api_database) -> None:
    alice = await member(api_database, "sum-lists")
    await _rack(alice)
    old = {
        "name": "Big (old)",
        "q": "total(price)>1000 sort:total(price):desc",
        "view": "table",
        "columns": ["name", "total(price)"],
    }
    new = {
        "name": "Big",
        "q": "sum(price)>1000 sort:sum(price):desc",
        "view": "table",
        "columns": ["name", "sum(price)", "sum(qty)"],
    }
    for body in (old, new):
        await alice.ok("POST", "/api/lists", body)

    lists = {view["name"]: view for view in (await alice.ok("GET", "/api/lists"))["items"]}
    for body in (old, new):
        saved = lists[body["name"]]
        assert (saved["q"], saved["columns"]) == (body["q"], body["columns"])
        page = await _page(alice, q=saved["q"], fields=saved["columns"][1:], limit=50)
        assert _names(page["items"]) == ["Rack", "Server"]
        price = saved["columns"][1]
        assert [item["fields"][price] for item in page["items"]] == ["1760.00 EUR", "1660.00 EUR"]


async def test_a_sum_column_comes_in_the_csv_headed_price_sum(api_database) -> None:
    alice = await member(api_database, "sum-csv")
    await _rack(alice)

    rows = await _get_rows(alice, q="sort:name -place:*", columns=["name", "sum(price)"])

    assert [(row["Name"], row["Price (sum)"]) for row in rows] == [
        ("Lamp", "40.00 EUR"),
        ("Rack", "1760.00 EUR"),
        ("Shelf", "15.00 EUR"),
    ]


async def test_an_imported_list_follows_a_field_inside_sum_to_imported_extras(
    api_database, storage
) -> None:
    """Alice's Server has RAM as a number, Bob's server as text: the class is
    Bob's, the number RAM goes to Imported extras, and a list summing it sums
    it there (its search, its sort and its column), not Bob's text RAM."""

    alice = await member(api_database, "alice")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "number"}]}
    )
    ram = server["fields"][0]["id"]
    await alice.thing(
        "Eva", class_ids=[server["id"]], field_values=[{"field_id": ram, "value": "32"}]
    )
    await alice.ok(
        "POST",
        "/api/lists",
        {
            "name": "Big racks",
            "q": "sum(server.ram)>=16 sort:sum(server.ram):desc",
            "view": "table",
            "columns": ["name", "sum(server.ram)", "sum(price)"],
        },
    )
    bob = await member(api_database, "bob")
    await _server(bob, "server", "text", "Bob's box")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    mine = (await _lists(bob))["Big racks"]
    assert mine["q"] == (
        "sum(imported_extras.server_ram)>=16 sort:sum(imported_extras.server_ram):desc"
    )
    assert mine["columns"] == ["name", "sum(imported_extras.server_ram)", "sum(price)"]
    assert "list_field_moved" in [item["code"] for item in done["result"]["warnings"]]
    # It finds Eva by her RAM there, and shows it.
    page = await _page(bob, q=mine["q"], fields=mine["columns"][1:], limit=50)
    assert _names(page["items"]) == ["Eva"]
    assert page["items"][0]["fields"]["sum(imported_extras.server_ram)"] == "32"


async def test_a_list_too_long_to_follow_a_moved_field_says_which_and_keeps_its_search(
    api_database, storage
) -> None:
    """A search that would grow past 500 naming its field in Imported extras
    stays as it was, and the import names the field it no longer means: it
    finds this workspace's own field of that path now."""

    alice = await member(api_database, "alice")
    await _server(alice, "Server", "number", "Eva")
    head = "sum(server.ram)>=16 "
    # The rename adds 16 characters: this one fits at 500 as it is, not after.
    long = head + "x" * (500 - len(head))
    fits = head + "x" * (500 - len(head) - 16)
    for name, q in (("Long", long), ("Fits", fits)):
        await alice.ok("POST", "/api/lists", {"name": name, "q": q, "view": "table"})
    bob = await member(api_database, "bob")
    await _server(bob, "server", "text", "Bob's box")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    lists = await _lists(bob)
    assert lists["Long"]["q"] == long
    assert lists["Fits"]["q"] == "sum(imported_extras.server_ram)>=16 " + "x" * (
        500 - len(head) - 16
    )
    said = {
        item["message"].split(":")[0]: item["message"]
        for item in done["result"]["warnings"]
        if item["code"] == "list_field_moved"
    }
    assert set(said) == {"Long", "Fits"}
    assert "server.ram" in said["Long"] and "too long to name it there" in said["Long"]
    assert "too long" not in said["Fits"]


async def test_a_list_naming_a_skipped_field_of_another_kind_here_says_so(
    api_database, storage
) -> None:
    """Alice's RAM is a number in MB, Bob's in GB: skipped, Alice's list's
    server.ram means Bob's own RAM now, and the import says so. A skipped
    field Bob's class has none of finds nothing, and is not said."""

    alice = await member(api_database, "alice")
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "RAM", "type": "number", "unit": "MB"},
                {"name": "Rack unit", "type": "text"},
            ],
        },
    )
    ram, rack = (item["id"] for item in server["fields"])
    await alice.thing(
        "Eva",
        class_ids=[server["id"]],
        field_values=[{"field_id": ram, "value": "16384"}, {"field_id": rack, "value": "U3"}],
    )
    for name, q, columns in (
        ("Big", "server.ram>=1000", ["name", "server.ram"]),
        ("Racks", "server.rack_unit:U3", ["name"]),
    ):
        await alice.ok(
            "POST", "/api/lists", {"name": name, "q": q, "view": "table", "columns": columns}
        )
    bob = await member(api_database, "bob")
    mine = await bob.ok(
        "POST",
        "/api/classes",
        {"name": "server", "fields": [{"name": "RAM", "type": "number", "unit": "GB"}]},
    )
    await bob.thing(
        "Bob box",
        class_ids=[mine["id"]],
        field_values=[{"field_id": mine["fields"][0]["id"], "value": "2048"}],
    )

    status, created = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201
    rows = {row["field_name"]: row for row in created["preview"]["additions"]}
    assert (rows["RAM"]["why"], rows["Rack unit"]["why"]) == ("type", None)
    choices = {"fields": {rows["RAM"]["ref"]: "skip", rows["Rack unit"]["ref"]: "skip"}}
    await bob.ok("POST", f"/api/imports/{created['id']}/start", {"choices": choices})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{created['id']}")

    lists = await _lists(bob)
    assert lists["Big"]["q"] == "server.ram>=1000"
    said = [
        item["message"]
        for item in done["result"]["warnings"]
        if item["code"] == "list_field_skipped"
    ]
    assert said == [
        (
            "Big: it names server.ram, which was left out: it finds this workspace's own field "
            "of that name"
        )
    ]


async def test_the_pages_of_a_sort_by_a_sum_of_the_largest_numbers_go_on(api_database) -> None:
    alice = await member(api_database, "sumbig")
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Star", "fields": [{"name": "Atoms", "type": "number"}]}
    )
    value = {"field_id": cls["fields"][0]["id"], "value": "900000000000000000"}
    for n in range(4):
        # Each a different sum past any single value: 1.8e18, 2.7e18…
        await alice.thing(
            f"Star {n}",
            quantity=n + 2,
            class_ids=[cls["id"]],
            field_values=[value],
            price="999999999999.99",
            currency="EUR",
        )
    for key in ("star.atoms", "price"):
        names, cursor = [], None
        while True:
            page = await alice.ok(
                "GET", "/api/things", q=f"class:star sort:sum({key}):desc", limit=1, cursor=cursor
            )
            names += [item["name"] for item in page["items"]]
            if not page["has_more"]:
                break
            cursor = page["next_cursor"]
        assert names == ["Star 3", "Star 2", "Star 1", "Star 0"], key
