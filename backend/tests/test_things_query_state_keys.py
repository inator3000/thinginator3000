"""Search keys about a Thing's state and where it is: ``is:incomplete`` (what
the dashboard's Needs attention counts), ``maintenance:due`` /
``maintenance:overdue`` / ``maintenance:*`` (what Maintenance due and the
Maintenance page count), ``in:`` (anywhere inside any Thing of a name),
``parent:`` (directly inside, ``!parent`` the top level) and ``has:photo`` /
``has:children``.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.files_support import image_bytes
from tests.test_dashboard_cards import _cards
from tests.test_things_query_api import _invalid, _names
from tests.things_support import member

pytestmark = pytest.mark.asyncio

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


def _day(offset: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=offset)).isoformat()


async def test_is_incomplete_finds_what_needs_attention_counts(api_database) -> None:
    alice = await member(api_database, "state-incomplete")
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "Serial", "type": "text", "required": True},
                {"name": "PSU", "type": "item", "min": 1},
            ],
        },
    )
    note = await alice.ok(
        "POST", "/api/classes", {"name": "Note", "fields": [{"name": "Text", "type": "text"}]}
    )
    fields = {item["name"]: item for item in server["fields"]}
    rack = await alice.thing("Rack", is_place=True, class_ids=[server["id"]])
    # A value but no PSU in its slot: short of the slot's minimum.
    hulk = await alice.thing(
        "Hulk",
        class_ids=[server["id"]],
        field_values=[{"field_id": fields["Serial"]["id"], "value": "S1"}],
    )
    # Both filled.
    done = await alice.thing(
        "Done",
        class_ids=[server["id"]],
        field_values=[{"field_id": fields["Serial"]["id"], "value": "S2"}],
    )
    await alice.thing("PSU 1", parent_id=done["id"], slot_field_id=fields["PSU"]["id"])
    await alice.thing("PSU 2", parent_id=hulk["id"])  # inside, not in the slot
    await alice.thing("Bolt", class_ids=[server["id"]], status="wanted")
    await alice.thing("Memo", class_ids=[note["id"]])
    await alice.thing("Lamp")

    assert await _names(alice, "is:incomplete") == ["Bolt", "Hulk", "Rack"]
    assert await _names(alice, "-is:incomplete") == ["Done", "Lamp", "Memo", "PSU 1", "PSU 2"]
    assert await _names(alice, "is:incomplete -is:place") == ["Bolt", "Hulk"]
    assert await _names(alice, "is:place|incomplete") == ["Bolt", "Hulk", "Rack"]
    assert await _names(alice, "is:incomplete is:any") == sorted(
        ["Bolt", "Done", "Hulk", "Lamp", "Memo", "PSU 1", "PSU 2", "Rack"]
    )

    # The card's search with is:incomplete finds what the card counts and lists.
    board = await alice.ok("GET", "/api/dashboard")
    found = await alice.ok("GET", "/api/things", q="status:owned is:incomplete", limit=200)
    assert found["total"] == board["needs_attention_count"] == 2
    assert sorted(item["name"] for item in found["items"]) == sorted(
        thing["name"] for thing in board["needs_attention"]
    )
    # Filled in, it leaves.
    await alice.thing("PSU 3", parent_id=hulk["id"], slot_field_id=fields["PSU"]["id"])
    await alice.ok(
        "PATCH",
        f"/api/things/{rack['id']}",
        {"field_values": [{"field_id": fields["Serial"]["id"], "value": "R"}]},
    )
    await alice.thing("PSU 4", parent_id=rack["id"], slot_field_id=fields["PSU"]["id"])
    assert await _names(alice, "is:incomplete") == ["Bolt"]


async def test_maintenance_due_and_overdue_as_the_card_and_the_page_count_them(
    api_database,
) -> None:
    alice = await member(api_database, "state-maintenance")
    bob = await member(api_database, "state-maintenance-bob")
    things = {
        name: await alice.thing(name)
        for name in ("Car", "Boiler", "Bike", "Kettle", "Desk", "Lamp")
    }
    things["Sold"] = await alice.thing("Sold", status="gone")
    theirs = await bob.thing("Bob's van")

    async def plan(person, thing, title, **fields):
        await person.ok(
            "POST", f"/api/things/{thing['id']}/maintenance", {"title": title, **fields}
        )

    await plan(alice, things["Car"], "Long overdue", scheduled_on=_day(-400))
    await plan(alice, things["Boiler"], "In 30 days", scheduled_on=_day(30))
    await plan(alice, things["Lamp"], "Today", scheduled_on=_day(0))
    await plan(alice, things["Bike"], "In 31 days", scheduled_on=_day(31))
    await plan(alice, things["Kettle"], "Some day")
    await plan(alice, things["Desk"], "Done late", scheduled_on=_day(-5), done_on=_day(-1))
    await plan(alice, things["Sold"], "Of a gone thing", scheduled_on=_day(-2))
    await plan(bob, theirs, "Bob's", scheduled_on=_day(-3))

    assert await _names(alice, "maintenance:due") == ["Boiler", "Car", "Lamp", "Sold"]
    # Today is due, not overdue.
    assert await _names(alice, "maintenance:overdue") == ["Car", "Sold"]
    assert await _names(alice, "maintenance:due -maintenance:overdue") == ["Boiler", "Lamp"]
    assert await _names(alice, "maintenance:*") == [
        "Bike",
        "Boiler",
        "Car",
        "Kettle",
        "Lamp",
        "Sold",
    ]
    assert await _names(alice, "!maintenance") == ["Desk"]
    assert await _names(alice, "maintenance=overdue|due") == ["Boiler", "Car", "Lamp", "Sold"]

    # What the card counts, of the Things its search (status:owned) finds.
    card = next(
        card["result"]
        for card in (await _cards(alice))["cards"]
        if card["title"] == "Maintenance due"
    )
    assert card["due"] == len(await _names(alice, "status:owned maintenance:due")) == 3
    assert card["overdue"] == len(await _names(alice, "status:owned maintenance:overdue")) == 1
    page = await alice.ok("GET", "/api/maintenance", view="upcoming", due="overdue")
    assert {item["thing"]["name"] for item in page["items"]} == set(
        await _names(alice, "status:owned maintenance:overdue")
    )

    assert await _invalid(alice, "maintenance:soon") == (
        'maintenance: takes due or overdue, not "soon"',
        "soon",
    )
    assert (await _invalid(alice, "maintenance>due"))[1] == "maintenance>due"


async def test_in_finds_everything_inside_a_thing_of_that_name_however_deep(api_database) -> None:
    alice = await member(api_database, "state-in")
    garage = await alice.thing("Garage", is_place=True)
    pc = await alice.thing("Gaming PC", parent_id=garage["id"])
    board = await alice.thing("Motherboard", parent_id=pc["id"])
    await alice.thing("RAM stick", parent_id=board["id"])
    await alice.thing("GPU", parent_id=pc["id"])
    other = await alice.thing("Gaming PC old")
    await alice.thing("Old GPU", parent_id=other["id"])
    await alice.thing("Mouse")

    assert await _names(alice, 'in:"Gaming PC"') == ["GPU", "Motherboard", "Old GPU", "RAM stick"]
    assert await _names(alice, 'in="gaming pc"') == ["GPU", "Motherboard", "RAM stick"]
    assert await _names(alice, "in:motherboard") == ["RAM stick"]
    # place: starts from places only; in: from any Thing.
    assert await _names(alice, "place:garage") == ["GPU", "Gaming PC", "Motherboard", "RAM stick"]
    assert await _names(alice, "in:garage") == await _names(alice, "place:garage")
    assert await _names(alice, 'place:"gaming pc"') == []
    assert await _names(alice, '-in:"gaming pc"') == [
        "Gaming PC",
        "Gaming PC old",
        "Garage",
        "Mouse",
    ]
    assert await _names(alice, "in:nothing") == []

    message, at = await _invalid(alice, "in:*")
    assert message == "in takes a name, as in in:rack; for Things inside anything, parent:*"
    assert at == "in:*"
    assert (await _invalid(alice, "in>pc"))[1] == "in>pc"


async def test_parent_is_directly_inside_and_not_parent_the_top_level(api_database) -> None:
    alice = await member(api_database, "state-parent")
    rack = await alice.thing("Rack", is_place=True)
    hulk = await alice.thing("Hulk", parent_id=rack["id"])
    await alice.thing("SSD", parent_id=hulk["id"])
    await alice.thing("Loose")

    assert await _names(alice, "!parent") == ["Loose", "Rack"]
    assert await _names(alice, "parent:*") == ["Hulk", "SSD"]
    assert await _names(alice, "parent:*") == await _names(alice, "place:*")
    assert await _names(alice, "parent:rack") == ["Hulk"]
    assert await _names(alice, "parent=HULK") == ["SSD"]
    assert await _names(alice, "parent=hul") == []
    # The top-level ones are in no rack: -parent:rack keeps them.
    assert await _names(alice, "-parent:rack") == ["Loose", "Rack", "SSD"]
    assert (await _invalid(alice, "parent>rack"))[1] == "parent>rack"


async def test_has_photo_and_has_children(api_database, storage) -> None:
    alice = await member(api_database, "state-has")
    shelf = await alice.thing("Shelf", is_place=True)
    drill = await alice.thing("Drill", parent_id=shelf["id"])
    manual = await alice.thing("Manual only")
    await alice.thing("Bare")
    status, _photo = await alice.upload(f"/api/things/{drill['id']}/photos", image_bytes())
    assert status == 201
    status, _doc = await alice.upload(
        f"/api/things/{manual['id']}/documents", PDF, "manual.pdf", kind="manual"
    )
    assert status == 201

    assert await _names(alice, "has:photo") == ["Drill"]
    assert await _names(alice, "-has:photo") == ["Bare", "Manual only", "Shelf"]
    assert await _names(alice, "has:children") == ["Shelf"]
    assert await _names(alice, "-has:children") == ["Bare", "Drill", "Manual only"]
    assert await _names(alice, "has:photo|children") == ["Drill", "Shelf"]
    assert await _names(alice, "has:photo has:children") == []

    assert await _invalid(alice, "has:video") == (
        'has: takes photo or children, not "video"',
        "video",
    )
    assert (await _invalid(alice, "has:*"))[1] == "has:*"
