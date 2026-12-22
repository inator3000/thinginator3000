"""What a Thing's contents cost, on its page and on the places tree.

The rule is the dashboard's "What it cost": owned Things with a price, each
price times its quantity (the price is what one piece cost), per currency,
never converted. What fills
the Thing's slots (and everything below those parts) is ``parts``; the rest
below it is ``inside``. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _money(lines: list[dict]) -> list[tuple[str, str, int]]:
    return [(line["currency"], line["total"], line["things"]) for line in lines]


async def _server_class(alice) -> dict[str, str]:
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "CPU", "type": "item"},
                {"name": "RAM", "type": "item"},
                {"name": "HBA", "type": "item"},
            ],
        },
    )
    return {"id": server["id"], **{f["name"]: f["id"] for f in server["fields"]}}


async def _rack(alice) -> dict[str, dict]:
    """Rack A (nothing bought: Purchase off) holds EVA-01 (₴4,199) and a switch (₴6,200). EVA-01's
    slots: CPU ₴8,500, RAM sticks at ₴1,920 (one Thing of two, one of one),
    an HBA $89 with two cables at ₴380 hanging from it. Inside EVA-01, not
    in a slot: a rail kit ₴1,200, an unpriced spare box holding three fans
    at ₴420, unpriced paste, two wanted GPUs at ₴30,000 and a gone fan ₴300."""

    c = await _server_class(alice)
    rack = await alice.thing("Rack A", purchase_shown=False)
    eva = await alice.thing(
        "EVA-01",
        parent_id=rack["id"],
        class_ids=[c["id"]],
        price="4199.00",
        currency="UAH",
    )
    await alice.thing("Switch", parent_id=rack["id"], price="6200", currency="UAH")
    slot = {"parent_id": eva["id"]}
    await alice.thing("Ryzen", **slot, slot_field_id=c["CPU"], price="8500", currency="UAH")
    await alice.thing(
        "DIMM a", **slot, slot_field_id=c["RAM"], price="1920", currency="UAH", quantity=2
    )
    await alice.thing("DIMM b", **slot, slot_field_id=c["RAM"], price="1920", currency="UAH")
    hba = await alice.thing("HBA", **slot, slot_field_id=c["HBA"], price="89", currency="USD")
    await alice.thing("SAS cable", parent_id=hba["id"], price="380", currency="UAH", quantity=2)
    await alice.thing("Rail kit", **slot, price="1200", currency="UAH")
    box = await alice.thing("Spare box", **slot)
    await alice.thing("Fan", parent_id=box["id"], price="420", currency="UAH", quantity=3)
    await alice.thing("Paste", **slot)
    await alice.thing("GPU", **slot, status="wanted", price="30000", currency="UAH", quantity=2)
    await alice.thing("Old fan", **slot, status="gone", price="300", currency="UAH")
    return {"rack": rack, "eva": eva, "hba": hba, "box": box}


async def test_parts_and_inside_add_up_apart_per_currency(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _rack(alice)

    value = (await alice.ok("GET", f"/api/things/{t['eva']['id']}"))["contents_value"]

    # Slots and everything below them (the cables under the HBA), each price
    # times its quantity: 8,500 + 2 × 1,920 + 1,920 + 2 × 380. ``things``
    # counts Things, not pieces.
    assert _money(value["parts"]) == [("UAH", "15020.00", 4), ("USD", "89.00", 1)]
    # 1,200 + 3 × 420 (the fans nested in the unpriced box); wanted and gone
    # Things cost nothing yet / any more, whatever their quantity.
    assert _money(value["inside"]) == [("UAH", "2460.00", 2)]
    assert _money(value["total"]) == [("UAH", "17480.00", 6), ("USD", "89.00", 1)]
    assert _money(value["own"]) == [("UAH", "4199.00", 1)]
    assert _money(value["with_self"]) == [("UAH", "21679.00", 7), ("USD", "89.00", 1)]
    # The spare box and the paste.
    assert value["unpriced"] == 2


async def test_a_branch_below_a_part_counts_from_its_own_view(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _rack(alice)

    hba = (await alice.ok("GET", f"/api/things/{t['hba']['id']}"))["contents_value"]
    # The cable fills no slot of the HBA: it is inside it.
    assert _money(hba["parts"]) == []
    assert _money(hba["inside"]) == [("UAH", "760.00", 1)]
    # Its own currency leads.
    assert _money(hba["with_self"]) == [("USD", "89.00", 1), ("UAH", "760.00", 1)]
    assert hba["unpriced"] == 0

    box = (await alice.ok("GET", f"/api/things/{t['box']['id']}"))["contents_value"]
    assert _money(box["own"]) == []
    assert _money(box["total"]) == _money(box["with_self"]) == [("UAH", "1260.00", 1)]
    # Its own missing price is not one "inside" it.
    assert box["unpriced"] == 0


async def test_unpriced_counts_what_is_below_never_the_thing_itself(api_database) -> None:
    alice = await member(api_database, "alice")
    case = await alice.thing("PC case")
    await alice.thing("PSU", parent_id=case["id"])
    empty = await alice.thing("Box")

    case_value = (await alice.ok("GET", f"/api/things/{case['id']}"))["contents_value"]
    empty_value = (await alice.ok("GET", f"/api/things/{empty['id']}"))["contents_value"]

    assert case_value["unpriced"] == 1
    assert empty_value["unpriced"] == 0


async def test_currencies_most_things_are_priced_in_come_next(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})
    box = await alice.thing("Box")
    await alice.thing("Plug", parent_id=box["id"], price="5", currency="EUR")
    await alice.thing("Cable", parent_id=box["id"], price="7", currency="USD")
    await alice.thing("Cable #2", parent_id=box["id"], price="8", currency="USD")

    value = (await alice.ok("GET", f"/api/things/{box['id']}"))["contents_value"]

    # No UAH inside: two USD prices come before one EUR price.
    assert _money(value["total"]) == [("USD", "15.00", 2), ("EUR", "5.00", 1)]


async def test_a_place_leads_with_its_own_currency_on_its_page_and_row(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", price="10", currency="USD")
    await alice.thing("Tyres", parent_id=garage["id"], price="320", currency="EUR")
    await alice.thing("Drill", parent_id=garage["id"], price="4999", currency="UAH")
    await alice.thing("Bits", parent_id=garage["id"], price="300", currency="UAH")
    await alice.thing("Lamp", parent_id=garage["id"], price="15", currency="USD")

    page = (await alice.ok("GET", f"/api/things/{garage['id']}"))["contents_value"]
    (row,) = (await alice.ok("GET", "/api/places/tree"))["items"]

    expected = [("USD", "15.00", 1), ("UAH", "5299.00", 2), ("EUR", "320.00", 1)]
    assert _money(page["total"]) == expected
    assert _money(row["contents_value"]["total"]) == expected


async def test_a_thing_with_nothing_inside_is_worth_nothing_but_itself(api_database) -> None:
    alice = await member(api_database, "alice")
    monitor = await alice.thing("Monitor", price="21999", currency="UAH")

    value = (await alice.ok("GET", f"/api/things/{monitor['id']}"))["contents_value"]

    assert value == {
        "parts": [],
        "inside": [],
        "total": [],
        "own": [{"currency": "UAH", "total": "21999.00", "things": 1}],
        "with_self": [{"currency": "UAH", "total": "21999.00", "things": 1}],
        "unpriced": 0,
    }


async def test_what_was_paid_for_all_of_it_counts_everywhere(api_database) -> None:
    alice = await member(api_database, "alice")
    monitor = await alice.thing("Monitor", price="21999", currency="UAH", quantity=3)
    shelf = await alice.thing("Shelf", price="10", currency="EUR", quantity=2)
    await alice.thing("Book", parent_id=shelf["id"], price="15.50", currency="EUR")

    own = (await alice.ok("GET", f"/api/things/{monitor['id']}"))["contents_value"]
    place = (await alice.ok("GET", f"/api/things/{shelf['id']}"))["contents_value"]
    (row,) = (await alice.ok("GET", "/api/places/tree"))["items"]
    dashboard = await alice.ok("GET", "/api/dashboard")

    assert _money(own["own"]) == _money(own["with_self"]) == [("UAH", "65997.00", 1)]
    # A place's own price counts like any other: two shelves at €10.
    assert _money(place["own"]) == [("EUR", "20.00", 1)]
    assert _money(place["total"]) == _money(row["contents_value"]["total"])
    assert _money(place["with_self"]) == [("EUR", "35.50", 2)]
    assert _money(dashboard["paid_by_currency"]) == [
        ("EUR", "35.50", 2),
        ("UAH", "65997.00", 1),
    ]

    # The price stays what one cost, and what was paid stays: a new quantity
    # is the stock, no purchase.
    patched = await alice.ok("PATCH", f"/api/things/{monitor['id']}", {"quantity": 1})
    assert patched["price"] == "21999.00"
    assert _money(patched["contents_value"]["own"]) == [("UAH", "65997.00", 1)]
    dashboard = await alice.ok("GET", "/api/dashboard")
    assert _money(dashboard["paid_by_currency"])[1] == ("UAH", "65997.00", 1)


async def test_the_places_tree_carries_each_holders_whole_contents(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _rack(alice)
    garage = await alice.thing("Garage", purchase_shown=False)
    await alice.ok("POST", f"/api/things/{t['rack']['id']}/move", {"parent_id": garage["id"]})
    shelf = await alice.thing("Shelf", parent_id=garage["id"], purchase_shown=False)
    await alice.thing("Cable", parent_id=shelf["id"], price="5.00", currency="EUR")
    await alice.thing("Drill", parent_id=garage["id"], price="99.90", currency="EUR")

    tree = {item["name"]: item for item in (await alice.ok("GET", "/api/places/tree"))["items"]}

    rack = tree["Rack A"]["contents_value"]
    # EVA-01 sits in the rack plainly: its parts are the rack's "inside".
    assert _money(rack["parts"]) == []
    assert _money(rack["total"]) == [("UAH", "27879.00", 8), ("USD", "89.00", 1)]
    assert rack["unpriced"] == 2
    garage_value = tree["Garage"]["contents_value"]
    # The workspace default (EUR) leads; nested places add up into it.
    assert _money(garage_value["total"]) == [
        ("EUR", "104.90", 2),
        ("UAH", "27879.00", 8),
        ("USD", "89.00", 1),
    ]
    assert garage_value["unpriced"] == 2
    assert _money(tree["Shelf"]["contents_value"]["total"]) == [("EUR", "5.00", 1)]
    assert tree["Shelf"]["contents_value"]["unpriced"] == 0
    assert tree["Shelf"]["id"] == shelf["id"]
    # A Thing that holds nothing is no branch of the tree.
    assert "Cable" not in tree and "Drill" not in tree


async def test_the_dashboard_and_the_contents_agree(api_database) -> None:
    alice = await member(api_database, "alice")
    t = await _rack(alice)

    dashboard = await alice.ok("GET", "/api/dashboard")
    rack = (await alice.ok("GET", f"/api/things/{t['rack']['id']}"))["contents_value"]

    # Everything Alice owns sits in the rack, which has no price of its own.
    assert _money(dashboard["paid_by_currency"]) == [
        ("UAH", "27879.00", 8),
        ("USD", "89.00", 1),
    ]
    assert _money(rack["with_self"]) == _money(dashboard["paid_by_currency"])


async def test_another_workspaces_things_never_count(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    alices = await alice.thing("Shelf")
    await alice.thing("Book", parent_id=alices["id"], price="10", currency="EUR")
    bobs = await bob.thing("Shelf")
    await bob.thing("Lamp", parent_id=bobs["id"], price="999", currency="EUR")
    await bob.thing("Mug", parent_id=bobs["id"])

    value = (await alice.ok("GET", f"/api/things/{alices['id']}"))["contents_value"]
    assert _money(value["total"]) == [("EUR", "10.00", 1)]
    assert value["unpriced"] == 0
    (node,) = (await alice.ok("GET", "/api/places/tree"))["items"]
    assert _money(node["contents_value"]["total"]) == [("EUR", "10.00", 1)]

    status, _body, _ = await bob.call("GET", f"/api/things/{alices['id']}")
    assert status == 404
