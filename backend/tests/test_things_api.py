"""The Things API as a client sees it: nesting, moves, deletes, history, lists.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _tree(alice):
    """Garage > Rack > eva-02 > (RAM, SSD); Garage > Drill; Office (empty)."""

    garage = await alice.thing("Garage")
    rack = await alice.thing("Rack", parent_id=garage["id"])
    server = await alice.thing(
        "eva-02", parent_id=rack["id"], manufacturer="ASUS", model="ProArt X670E"
    )
    ram = await alice.thing("Kingston Fury 32 GB", parent_id=server["id"], quantity=2)
    ssd = await alice.thing("Samsung 990 Pro", parent_id=server["id"], serial_number="S6Z1NJ0W")
    drill = await alice.thing("Makita DHP484", parent_id=garage["id"], tags=["Tools"])
    office = await alice.thing("Office")
    return {
        "garage": garage,
        "rack": rack,
        "server": server,
        "ram": ram,
        "ssd": ssd,
        "drill": drill,
        "office": office,
    }


async def _events(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def test_a_thing_reports_where_it_lives_and_what_it_holds(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)

    server = await alice.ok("GET", f"/api/things/{things['server']['id']}")
    assert [step["name"] for step in server["path"]] == ["Garage", "Rack"]
    assert server["path"][0]["status"] == "owned"
    assert server["children_count"] == 2
    assert server["descendants_count"] == 2
    assert server["status"] == "owned"
    assert server["quantity"] == 1

    garage = await alice.ok("GET", f"/api/things/{things['garage']['id']}")
    assert garage["path"] == []
    assert garage["children_count"] == 2
    assert garage["descendants_count"] == 5

    leaf = await alice.ok("GET", f"/api/things/{things['ram']['id']}")
    assert leaf["children_count"] == 0
    assert leaf["descendants_count"] == 0
    assert leaf["quantity"] == 2


async def test_create_validates_and_normalises_its_fields(api_database) -> None:
    alice = await member(api_database, "alice")

    for bad in (
        {"name": "x", "quantity": -1},
        {"name": "x", "status": "lost"},
        {"name": "x", "currency": "euro"},
        {"name": "x", "price": "-1"},
        {"name": "x", "colour": "red"},
    ):
        status, body, _ = await alice.call("POST", "/api/things", bad)
        assert status == 422, (bad, body)

    priced = await alice.thing(
        "  Sony A7 III ",
        price="1899.5",
        purchased_at="2026-02-03",
        vendor=" ",
        tags=["camera", "Camera", "photo"],
    )
    assert priced["name"] == "Sony A7 III"
    assert priced["price"] == "1899.50"
    # A price without a currency is in euros; blank text fields are empty.
    assert priced["currency"] == "EUR"
    assert priced["vendor"] is None
    assert priced["tags"] == ["camera", "photo"]

    hryvnia = await alice.thing("Pixel 8", price="14999", currency="uah")
    assert hryvnia["currency"] == "UAH"

    # A field a Thing always has cannot be cleared (a name can: the template names it then).
    status, body, _ = await alice.call("PATCH", f"/api/things/{priced['id']}", {"status": None})
    assert status == 422, body


async def test_patch_changes_only_what_it_names_and_records_it(api_database) -> None:
    alice = await member(api_database, "alice")
    jacket = await alice.thing("Patagonia Nano Puff", notes="M, black", tags=["clothes"])

    patched = await alice.ok(
        "PATCH",
        f"/api/things/{jacket['id']}",
        {"warranty_until": "2027-01-01", "notes": "M, black, repaired zip", "tags": ["winter"]},
    )
    assert patched["name"] == "Patagonia Nano Puff"
    assert patched["warranty_until"] == "2027-01-01"
    assert patched["notes"] == "M, black, repaired zip"
    assert patched["tags"] == ["winter"]
    assert patched["updated_at"] >= jacket["updated_at"]

    gone = await alice.ok("PATCH", f"/api/things/{jacket['id']}", {"status": "gone"})
    assert gone["status"] == "gone"

    events = await _events(alice, jacket["id"])
    assert [event["event_type"] for event in events] == ["status_changed", "updated", "created"]
    assert events[0]["payload"] == {"from": "owned", "to": "gone"}
    updated = events[1]["payload"]
    assert sorted(updated["fields"]) == ["notes", "tags", "warranty_until"]
    assert updated["changes"]["warranty_until"] == {"from": None, "to": "2027-01-01"}
    assert updated["tags"] == {"added": ["winter"], "removed": ["clothes"]}

    # Sending the values it already has is no change and no event.
    await alice.ok("PATCH", f"/api/things/{jacket['id']}", {"status": "gone", "tags": ["Winter"]})
    assert len(await _events(alice, jacket["id"])) == 3


async def test_move_refuses_cycles_and_records_where_it_went(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    rack, server, ram = things["rack"]["id"], things["server"]["id"], things["ram"]["id"]

    for into in (rack, server, ram):
        status, body, _ = await alice.call("POST", f"/api/things/{rack}/move", {"parent_id": into})
        assert status == 409, body
        assert body["detail"]["code"] == "thing.move_cycle"
    still = await alice.ok("GET", f"/api/things/{rack}")
    assert still["parent_id"] == things["garage"]["id"]

    moved = await alice.ok(
        "POST", f"/api/things/{server}/move", {"parent_id": things["office"]["id"]}
    )
    assert [step["name"] for step in moved["path"]] == ["Office"]
    # What it holds comes along.
    ram_now = await alice.ok("GET", f"/api/things/{ram}")
    assert [step["name"] for step in ram_now["path"]] == ["Office", "eva-02"]

    top = await alice.ok("POST", f"/api/things/{server}/move", {"parent_id": None})
    assert top["parent_id"] is None and top["path"] == []

    moves = [event for event in await _events(alice, server) if event["event_type"] == "moved"]
    assert [(m["payload"]["from"]["name"] if m["payload"]["from"] else None) for m in moves] == [
        "Office",
        "Rack",
    ]
    assert moves[0]["payload"]["to"] is None
    assert moves[1]["payload"]["to"]["name"] == "Office"


async def test_deleting_a_thing_that_holds_others_needs_a_decision(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    server = things["server"]["id"]

    status, body, _ = await alice.call("DELETE", f"/api/things/{server}")
    assert status == 409
    assert body["detail"]["code"] == "thing.has_children"
    assert body["detail"]["params"] == {"children_count": 2}
    assert (await alice.ok("GET", f"/api/things/{server}"))["children_count"] == 2

    # A leaf goes without one.
    leaf = await alice.ok("DELETE", f"/api/things/{things['office']['id']}")
    assert leaf == {"ok": True, "deleted_descendants": 0, "moved_children": 0}


async def test_delete_can_hand_the_children_to_the_parent(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    server, rack = things["server"]["id"], things["rack"]["id"]

    result = await alice.ok("DELETE", f"/api/things/{server}", children="move_to_parent")
    assert result == {"ok": True, "deleted_descendants": 0, "moved_children": 2}

    status, _body, _ = await alice.call("GET", f"/api/things/{server}")
    assert status == 404
    inside_rack = await alice.ok("GET", "/api/things", parent_id=rack)
    assert sorted(item["name"] for item in inside_rack["items"]) == [
        "Kingston Fury 32 GB",
        "Samsung 990 Pro",
    ]
    ram_moves = await _events(alice, things["ram"]["id"])
    assert ram_moves[0]["event_type"] == "moved"
    assert ram_moves[0]["payload"]["reason"] == "parent_deleted"
    assert ram_moves[0]["payload"]["to"]["name"] == "Rack"
    rack_events = await _events(alice, rack)
    assert rack_events[0]["event_type"] == "child_deleted"
    assert rack_events[0]["payload"]["child"]["name"] == "eva-02"
    assert rack_events[0]["payload"]["children"] == "move_to_parent"


async def test_delete_can_take_the_whole_subtree(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    garage = things["garage"]["id"]

    result = await alice.ok("DELETE", f"/api/things/{garage}", children="delete_subtree")
    assert result == {"ok": True, "deleted_descendants": 5, "moved_children": 0}

    remaining = await alice.ok("GET", "/api/things")
    assert [item["name"] for item in remaining["items"]] == ["Office"]
    assert remaining["total"] == 1
    # Its tag stays, carried by no Thing, until it is deleted (Tags → Delete).
    tags = await alice.ok("GET", "/api/things/tags")
    assert [(tag["name"], tag["things_count"]) for tag in tags] == [("Tools", 0)]


async def test_search_finds_cyrillic_names_in_any_case(api_database, api_database_url) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Кабель USB-C", manufacturer="Ugreen")
    await alice.thing("Ноутбук ThinkPad", manufacturer="Леново")
    await alice.thing("Cable box")

    async def names(q: str) -> list[str]:
        return [item["name"] for item in (await alice.ok("GET", "/api/things", q=q))["items"]]

    assert await names("кабель") == ["Кабель USB-C"]
    assert await names("КАБЕЛЬ") == ["Кабель USB-C"]
    assert await names("  ноут ") == ["Ноутбук ThinkPad"]
    assert await names("cable") == ["Cable box"]
    if api_database_url.startswith("postgresql"):
        # Manufacturer, model and serial fold case by the database's
        # character type, which the entrypoint requires to be Unicode-aware
        # (SQLite's own ILIKE folds ASCII only; the app runs on PostgreSQL).
        assert await names("лЕНОВО") == ["Ноутбук ThinkPad"]


async def test_list_filters_and_pages_through_every_match_once(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    await alice.thing("Steam Deck OLED", status="wanted", tags=["games"])

    async def names(**query) -> list[str]:
        return [item["name"] for item in (await alice.ok("GET", "/api/things", **query))["items"]]

    assert await names(q="proart") == ["eva-02"]
    assert await names(q="s6z1") == ["Samsung 990 Pro"]
    assert await names(q="100%") == []
    assert await names(top_level="true") == ["Garage", "Office", "Steam Deck OLED"]
    assert await names(parent_id=things["garage"]["id"]) == ["Makita DHP484", "Rack"]
    assert await names(within=things["garage"]["id"]) == [
        "eva-02",
        "Kingston Fury 32 GB",
        "Makita DHP484",
        "Rack",
        "Samsung 990 Pro",
    ]
    assert await names(q="has:children") == ["eva-02", "Garage", "Rack"]
    assert await names(status="wanted") == ["Steam Deck OLED"]
    assert await names(tag="TOOLS") == ["Makita DHP484"]

    status, body, _ = await alice.call(
        "GET", "/api/things", parent_id=things["garage"]["id"], top_level="true"
    )
    assert status == 400 and body["detail"]["code"] == "thing.filter_conflict"

    listed = await alice.ok("GET", "/api/things", within=things["garage"]["id"])
    server = next(item for item in listed["items"] if item["name"] == "eva-02")
    assert [step["name"] for step in server["path"]] == ["Garage", "Rack"]
    assert server["children_count"] == 2

    for sort in ("name", "created_desc", "updated_desc"):
        seen, cursor = [], None
        while True:
            page = await alice.ok("GET", "/api/things", sort=sort, limit=3, cursor=cursor)
            assert page["total"] == 8
            seen.extend(item["id"] for item in page["items"])
            cursor = page["next_cursor"]
            if not page["has_more"]:
                break
        assert len(seen) == len(set(seen)) == 8, sort

    first = await alice.ok("GET", "/api/things", limit=2)
    status, body, _ = await alice.call(
        "GET", "/api/things", limit=2, cursor=first["next_cursor"], status="owned"
    )
    assert status == 400, body


async def test_tags_are_one_per_name_whatever_the_case(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Drill", tags=["Tools"])
    await alice.thing("Saw", tags=["tools", "garden"])

    tags = await alice.ok("GET", "/api/things/tags")
    assert [(tag["name"], tag["things_count"]) for tag in tags] == [("garden", 1), ("Tools", 2)]


async def test_places_are_the_things_that_hold_things(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    box = await alice.thing("Cable box", parent_id=things["server"]["id"])
    await alice.thing("USB cable", parent_id=box["id"])

    # The top level's Things that hold any; Office holds nothing.
    places = (await alice.ok("GET", "/api/places"))["items"]
    assert [(p["name"], p["children_count"], p["descendants_count"]) for p in places] == [
        ("Garage", 2, 7),
    ]
    assert places[0]["preview"] == ["Makita DHP484", "Rack"]

    # Each under the Thing that holds it, the server too.
    tree = (await alice.ok("GET", "/api/places/tree"))["items"]
    assert [(node["name"], node["parent_id"]) for node in tree] == [
        ("Garage", None),
        ("Rack", things["garage"]["id"]),
        ("eva-02", things["rack"]["id"]),
        ("Cable box", things["server"]["id"]),
    ]
    assert tree[3]["id"] == box["id"]
    assert [step["name"] for step in tree[3]["path"]] == ["Garage", "Rack", "eva-02"]
    assert tree[0]["path"] == []


async def test_any_thing_takes_things_and_then_counts_as_a_place(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    drawer = await alice.thing("Drawer")
    assert (await alice.ok("GET", "/api/places"))["items"] == []

    # An empty Thing is a parent like any other, by a move or by an add.
    await alice.ok("POST", f"/api/things/{lamp['id']}/move", {"parent_id": drawer["id"]})
    bulb = await alice.thing("Bulb", parent_id=lamp["id"])

    moved = await alice.ok("GET", f"/api/things/{lamp['id']}")
    assert [step["name"] for step in moved["path"]] == ["Drawer"]
    assert [step["name"] for step in bulb["path"]] == ["Drawer", "Lamp"]
    places = (await alice.ok("GET", "/api/places"))["items"]
    assert [(p["name"], p["children_count"], p["descendants_count"]) for p in places] == [
        ("Drawer", 1, 2)
    ]
    tree = (await alice.ok("GET", "/api/places/tree"))["items"]
    assert [(node["name"], node["parent_id"]) for node in tree] == [
        ("Drawer", None),
        ("Lamp", drawer["id"]),
    ]


async def test_what_a_thing_holds_counts_gone_things_apart(api_database) -> None:
    alice = await member(api_database, "alice")
    things = await _tree(alice)
    for gone in (things["ssd"], things["drill"]):
        await alice.ok("PATCH", f"/api/things/{gone['id']}", {"status": "gone"})

    # "N inside" is what its Inside lists; a delete still acts on all of them.
    server = await alice.ok("GET", f"/api/things/{things['server']['id']}")
    assert (server["children_count"], server["inside_count"]) == (2, 1)
    listed = await alice.ok("GET", f"/api/things?parent_id={things['rack']['id']}")
    assert [(i["name"], i["children_count"], i["inside_count"]) for i in listed["items"]] == [
        ("eva-02", 2, 1)
    ]
    tree = (await alice.ok("GET", "/api/places/tree"))["items"]
    assert [(n["name"], n["children_count"], n["inside_count"]) for n in tree] == [
        ("Garage", 2, 1),
        ("Rack", 1, 1),
        ("eva-02", 2, 1),
    ]

    # A path says which Thing on the way is gone: one sold can still hold others.
    case = await alice.thing("Bit case", parent_id=things["drill"]["id"])
    bits = await alice.thing("Bit set", parent_id=case["id"])
    listed = await alice.ok("GET", f"/api/things?parent_id={case['id']}")
    assert [(s["name"], s["status"]) for s in listed["items"][0]["path"]] == [
        ("Garage", "owned"),
        ("Makita DHP484", "gone"),
        ("Bit case", "owned"),
    ]
    assert listed["items"][0]["id"] == bits["id"]
    node = next(
        n for n in (await alice.ok("GET", "/api/places/tree"))["items"] if n["id"] == case["id"]
    )
    assert [(s["name"], s["status"]) for s in node["path"]] == [
        ("Garage", "owned"),
        ("Makita DHP484", "gone"),
    ]
    # One that holds Things says it is gone too.
    await alice.ok("PATCH", f"/api/things/{case['id']}", {"status": "gone"})
    statuses = {
        n["name"]: n["status"] for n in (await alice.ok("GET", "/api/places/tree"))["items"]
    }
    assert (statuses["Bit case"], statuses["Garage"]) == ("gone", "owned")


async def test_dashboard_lists_the_eight_newest_things(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Shelf")
    for number in range(1, 13):
        await alice.thing(f"Thing {number}")

    board = await alice.ok("GET", "/api/dashboard")
    # Two rows of four tiles: the newest first.
    assert [item["name"] for item in board["recently_added"]] == [
        f"Thing {number}" for number in range(12, 4, -1)
    ]


async def test_dashboard_counts_and_flags(api_database) -> None:
    alice = await member(api_database, "alice")
    today = datetime.now(UTC).date()
    await _tree(alice)
    await alice.thing(
        "Pixel 8",
        purchased_at=str(today - timedelta(days=700)),
        price="899",
        warranty_until=str(today + timedelta(days=14)),
    )
    await alice.thing(
        "Old router",
        purchased_at=str(today - timedelta(days=900)),
        price="60",
        warranty_until=str(today - timedelta(days=5)),
    )
    await alice.thing(
        "LG monitor",
        purchased_at=str(today),
        price="400",
        warranty_until=str(today + timedelta(days=400)),
    )
    await alice.thing("Sold bike", status="gone", warranty_until=str(today + timedelta(days=3)))
    await alice.thing("Steam Deck OLED", status="wanted")

    board = await alice.ok("GET", "/api/dashboard")
    # Every Thing is counted; the places are the ones that hold Things.
    assert board["things"] == 12
    assert board["status_counts"] == {"owned": 10, "wanted": 1, "gone": 1}
    assert board["places"] == 3
    assert board["top_level_places"] == 1
    assert board["added_last_7_days"] == 12
    # The newest 8 of the 12.
    assert len(board["recently_added"]) == 8
    assert board["recently_added"][0]["name"] == "Steam Deck OLED"
    assert [(w["thing"]["name"], w["days_left"]) for w in board["warranties_ending"]] == [
        ("Old router", -5),
        ("Pixel 8", 14),
    ]
    # Attention comes from classes (test_classes_api): none applied, none needed.
    assert board["needs_attention_count"] == 0
    assert board["needs_attention"] == []
    assert board["classes"] == []


async def test_events_page_newest_first(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    # Renames: quantity steps would join into one entry.
    for number in range(2, 7):
        await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"name": f"Lamp {number}"})

    seen, cursor = [], None
    while True:
        page = await alice.ok("GET", f"/api/things/{lamp['id']}/events", limit=2, cursor=cursor)
        seen.extend(page["items"])
        cursor = page["next_cursor"]
        if not page["has_more"]:
            break
    assert [event["event_type"] for event in seen] == ["updated"] * 5 + ["created"]
    assert [event["payload"]["changes"]["name"]["to"] for event in seen[:5]] == [
        f"Lamp {number}" for number in (6, 5, 4, 3, 2)
    ]
    assert all(event["created_by_id"] for event in seen)


async def test_deleting_a_history_entry_removes_only_that_entry(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp", notes="desk")
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"quantity": 2})
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"status": "wanted"})
    before = await alice.ok("GET", f"/api/things/{lamp['id']}")
    updated, created = (await _events(alice, lamp["id"]))[1:]
    assert updated["event_type"] == "updated"

    status, body, _cookies = await alice.call(
        "DELETE", f"/api/things/{lamp['id']}/events/{updated['id']}"
    )
    assert (status, body) == (204, {})

    # The entry is gone, no entry records the delete, and the Thing is as it was.
    events = await _events(alice, lamp["id"])
    assert [event["event_type"] for event in events] == ["status_changed", "created"]
    assert events[1]["id"] == created["id"]
    assert await alice.ok("GET", f"/api/things/{lamp['id']}") == before

    # Gone means gone: a second delete finds nothing.
    status, body, _cookies = await alice.call(
        "DELETE", f"/api/things/{lamp['id']}/events/{updated['id']}"
    )
    assert status == 404
    assert body["detail"]["code"] == "thing.event_not_found"


async def test_a_history_entry_is_deleted_only_through_its_own_thing(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    lamp = await alice.thing("Lamp")
    desk = await alice.thing("Desk")
    bobs = await bob.thing("Bob's lamp")
    entry = (await _events(alice, lamp["id"]))[0]
    bobs_entry = (await _events(bob, bobs["id"]))[0]

    attempts = [
        # Alice's entry named under another of her Things.
        (alice, f"/api/things/{desk['id']}/events/{entry['id']}", "thing.event_not_found"),
        # An id that was never an entry.
        (alice, f"/api/things/{lamp['id']}/events/{desk['id']}", "thing.event_not_found"),
        # Bob's entry under Alice's Thing, and through Bob's own Thing by Alice.
        (alice, f"/api/things/{lamp['id']}/events/{bobs_entry['id']}", "thing.event_not_found"),
        (alice, f"/api/things/{bobs['id']}/events/{bobs_entry['id']}", "thing.not_found"),
        # Alice's entry by Bob.
        (bob, f"/api/things/{lamp['id']}/events/{entry['id']}", "thing.not_found"),
    ]
    for who, path, code in attempts:
        status, body, _cookies = await who.call("DELETE", path)
        assert (status, body["detail"]["code"]) == (404, code), path

    assert [event["id"] for event in await _events(alice, lamp["id"])] == [entry["id"]]
    assert [event["id"] for event in await _events(bob, bobs["id"])] == [bobs_entry["id"]]


async def test_names_that_casefold_longer_still_fit(api_database) -> None:
    # "ß" casefolds to "ss": a name or tag at its length limit must still save.
    alice = await member(api_database, "alice")
    street = await alice.thing("ß" * 200, tags=["ß" * 64])
    renamed = await alice.ok("PATCH", f"/api/things/{street['id']}", {"name": "ﬁ" * 200})
    assert renamed["name"] == "ﬁ" * 200
    assert renamed["tags"] == ["ß" * 64]


async def test_a_priced_thing_keeps_a_currency(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp", price="10", currency="UAH")
    cleared = await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"currency": None})
    assert (cleared["price"], cleared["currency"]) == ("10.00", "EUR")
