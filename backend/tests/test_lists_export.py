"""Lists in the whole workspace's export (format version 2) and back.

A static list comes back with its Things in its own order and their notes, a
dynamic one with its search, filters, view, columns and sort as saved. The
exports are made by one member and imported by another; the rest are hand-made
archives. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import io
import json
import zipfile
from uuid import uuid4

import pytest

from tests.export_support import fetch_export, import_own, own_zip, upload_own
from tests.homebox_support import run_queued_import
from tests.test_lists_api import SERVERS
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _static(owner: Member, name: str, things: list[dict], notes: dict | None = None) -> dict:
    created = await owner.ok("POST", "/api/lists", {"kind": "static", "name": name})
    for thing in things:
        note = (notes or {}).get(thing["name"])
        await owner.ok(
            "POST", f"/api/lists/{created['id']}/items", {"thing_id": thing["id"], "note": note}
        )
    return created


async def _lists(owner: Member) -> dict[str, dict]:
    return {item["name"]: item for item in (await owner.ok("GET", "/api/lists"))["items"]}


async def _items(owner: Member, list_id: str) -> list[tuple[str, str | None]]:
    body = await owner.ok("GET", f"/api/lists/{list_id}/items")
    return [(item["thing"]["name"], item["note"]) for item in body["items"]]


def _saved(view: dict) -> dict:
    keys = ("kind", "q", "status", "tag", "view", "columns", "sort", "sort_field", "direction")
    return {key: view[key] for key in keys}


def _with_lists(data: bytes, lists: object, version: int = 2) -> bytes:
    """``own_zip``'s archive at ``version`` with a ``lists.json`` of ``lists``."""

    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as old, zipfile.ZipFile(out, "w") as new:
        manifest = json.loads(old.read("manifest.json"))
        manifest["version"] = version
        new.writestr("manifest.json", json.dumps(manifest))
        new.writestr("things.json", old.read("things.json"))
        new.writestr("lists.json", json.dumps(lists))
    return out.getvalue()


async def test_a_round_trip_keeps_a_static_lists_order_and_notes(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage")
    amp = await alice.thing("Amp", parent_id=garage["id"])
    tape = await alice.thing("Tape deck")
    radio = await alice.thing("Radio")
    wishlist = await _static(alice, "Wishlist", [amp, tape, radio], {"Tape deck": "the blue one"})
    order = [radio["id"], amp["id"], tape["id"]]
    await alice.ok("PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": order})
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"view": "cards"})
    await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Empty"})

    export = await fetch_export(alice)
    assert export.manifest["version"] == 4
    assert "lists.json" in export.names()

    bob = await member(api_database, "bob")
    status, preview = await upload_own(bob, export.raw)
    assert status == 201
    assert preview["preview"]["counts"]["lists"] == 2
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done"
    assert (done["result"]["lists_created"], done["result"]["lists_matched"]) == (2, 0)

    lists = await _lists(bob)
    assert sorted(lists) == ["Empty", "Wishlist"]
    assert (lists["Wishlist"]["kind"], lists["Wishlist"]["view"]) == ("static", "cards")
    assert lists["Wishlist"]["sort"] == "manual"
    assert await _items(bob, lists["Wishlist"]["id"]) == [
        ("Radio", None),
        ("Amp", None),
        ("Tape deck", "the blue one"),
    ]
    assert await _items(bob, lists["Empty"]["id"]) == []
    # Bob's own Things, not Alice's.
    alices = {amp["id"], tape["id"], radio["id"]}
    body = await bob.ok("GET", f"/api/lists/{lists['Wishlist']['id']}/items")
    assert not {item["thing"]["id"] for item in body["items"]} & alices


async def test_a_dynamic_list_keeps_its_search_filters_and_sort(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage")
    shed = await alice.thing("Shed")
    servers = await alice.ok("POST", "/api/lists", {**SERVERS, "place_id": garage["id"]})
    await alice.ok(
        "POST", "/api/lists", {"name": "In the shed", "q": "has:children", "place_id": shed["id"]}
    )
    await alice.ok("DELETE", f"/api/things/{shed['id']}")

    bob = await member(api_database, "bob")
    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    lists = await _lists(bob)
    assert _saved(lists["Servers by RAM"]) == _saved(servers)
    (bobs_garage,) = (await bob.ok("GET", "/api/things", q="Garage"))["items"]
    assert lists["Servers by RAM"]["place_id"] == bobs_garage["id"] != garage["id"]
    # Its place was deleted before the export: it still finds nothing.
    shed_list = lists["In the shed"]
    assert shed_list["q"] == "has:children" and shed_list["place_id"] not in (None, shed["id"])
    found = await bob.ok("GET", "/api/things", within=shed_list["place_id"])
    assert found["items"] == []


async def _server(owner: Member, name: str, ram_type: str, thing: str) -> dict:
    created = await owner.ok(
        "POST", "/api/classes", {"name": name, "fields": [{"name": "RAM", "type": ram_type}]}
    )
    made = await owner.thing(thing)
    await owner.ok("POST", f"/api/things/{made['id']}/classes", {"class_id": created["id"]})
    return made


async def test_a_list_names_a_class_that_came_under_another_name_by_that_name(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await _server(alice, "Server", "number", "Eva")
    servers = {
        "name": "My servers",
        "q": 'class:server|lamp server.ram>=16 OR class:"Server"',
        "view": "table",
        "columns": ["name", "server.ram"],
        "sort": "field",
        "sort_field": "Server.RAM",
    }
    await alice.ok("POST", "/api/lists", servers)
    await alice.ok("POST", "/api/lists", {"name": "Plain", "q": "class:server"})
    long = "class:server " + "x" * 487
    await alice.ok("POST", "/api/lists", {"name": "Long", "q": long})
    bob = await member(api_database, "bob")
    # Bob's own server, a name the search reads as Alice's: hers comes as "Server (2)".
    await _server(bob, "Server!", "text", "Bob's box")
    await bob.ok("POST", "/api/lists", {"name": "Plain", "q": "class:server"})

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    lists = await _lists(bob)
    mine = lists["My servers"]
    assert mine["q"] == "class:server_2|lamp server_2.ram>=16 OR class:server_2"
    assert (mine["columns"], mine["sort_field"]) == (["name", "server_2.ram"], "server_2.RAM")
    found = await bob.ok("GET", "/api/things", q="class:server_2")
    assert [item["name"] for item in found["items"]] == ["Eva"]
    # Bob's own "Plain" finds his server; Alice's is another list now.
    assert lists["Plain (2)"]["q"] == "class:server_2"
    warnings = [item for item in done["result"]["warnings"] if item["code"] == "list_class_renamed"]
    assert sorted(item["message"].split(":")[0] for item in warnings) == [
        "Long",
        "My servers",
        "Plain",
    ]
    # Too long to rename: as it was, and said so.
    assert lists["Long"]["q"] == long
    (said,) = (item["message"] for item in warnings if item["message"].startswith("Long"))
    assert "too long to rename" in said


async def test_a_total_names_a_class_that_came_under_another_name_by_that_name(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await _server(alice, "Server", "number", "Eva")
    await alice.ok(
        "POST",
        "/api/lists",
        {
            "name": "Big racks",
            "q": "total(server.ram)>=16 sort:total(server.ram):desc",
            "view": "table",
            "columns": ["name", "total(server.ram)", "total(price)"],
        },
    )
    bob = await member(api_database, "bob")
    await _server(bob, "Server!", "text", "Bob's box")

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    mine = (await _lists(bob))["Big racks"]
    assert mine["q"].startswith("total(server_2.ram)>=16 ")
    assert mine["columns"] == ["name", "total(server_2.ram)", "total(price)"]


async def test_a_thing_export_carries_no_lists(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await _static(alice, "Wishlist", [lamp])

    export = await fetch_export(alice, f"/api/things/{lamp['id']}/export")

    assert "lists.json" not in export.names()
    bob = await member(api_database, "bob")
    done = await import_own(api_database, bob, export.raw)
    assert done["preview"]["counts"]["lists"] == 0
    assert await _lists(bob) == {}


async def test_a_version_1_export_still_imports_without_lists(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [{"id": "t1", "name": "Lamp"}]
    # A version 1 archive has no lists; a lists.json in one is not read.
    data = _with_lists(own_zip(things), {"lists": [{"name": "Wishlist", "kind": "static"}]}, 1)

    done = await import_own(api_database, bob, data)

    assert done["status"] == "done" and done["result"]["things"] == 1
    assert done["preview"]["counts"]["lists"] == 0
    assert done["result"]["lists_created"] == 0
    assert "entry_ignored" in {warning["code"] for warning in done["preview"]["warnings"]}
    assert await _lists(bob) == {}


async def test_an_export_from_before_added_and_changed_keeps_its_lists_order(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    things = [{"id": "t1", "name": "Lamp"}]
    # As the export wrote lists sorted the one way these sorts had.
    lists = {
        "lists": [
            {"name": "Edited", "kind": "dynamic", "sort": "updated_desc"},
            {"name": "Newest", "kind": "static", "sort": "created_desc", "direction": "desc"},
        ]
    }

    done = await import_own(api_database, bob, _with_lists(own_zip(things), lists))

    assert done["status"] == "done"
    assert "list_details" not in {warning["code"] for warning in done["preview"]["warnings"]}
    found = await _lists(bob)
    assert (found["Edited"]["sort"], found["Edited"]["direction"]) == ("changed", "desc")
    assert (found["Newest"]["sort"], found["Newest"]["direction"]) == ("added", "desc")


async def test_an_item_whose_thing_is_not_in_the_archive_is_left_out(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [{"id": "t1", "name": "Lamp"}, {"id": "t2", "name": "Desk"}]
    lists = {
        "lists": [
            {
                "name": "Wishlist",
                "kind": "static",
                "items": [{"thing": "t9"}, {"thing": "t2", "note": "oak"}, {"thing": "t1"}],
            }
        ]
    }

    status, preview = await upload_own(bob, _with_lists(own_zip(things), lists))

    assert status == 201
    warnings = {item["code"]: item["count"] for item in preview["preview"]["warnings"]}
    assert warnings["list_item_missing"] == 1
    assert preview["preview"]["counts"]["lists"] == 1
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    wishlist = (await _lists(bob))["Wishlist"]
    assert await _items(bob, wishlist["id"]) == [("Desk", "oak"), ("Lamp", None)]


async def test_an_item_whose_thing_was_not_imported_is_left_out_with_a_warning(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp", asset_id=7)
    desk = await alice.thing("Desk", asset_id=8)
    await _static(alice, "Wishlist", [lamp, desk])
    bob = await member(api_database, "bob")
    await bob.thing("Bob's own", asset_id=7)

    done = await import_own(
        api_database, bob, (await fetch_export(alice)).raw, conflict_policy="skip"
    )

    assert done["result"]["skipped_conflicts"] == 1
    assert "list_item_missing" in {warning["code"] for warning in done["result"]["warnings"]}
    wishlist = (await _lists(bob))["Wishlist"]
    assert await _items(bob, wishlist["id"]) == [("Desk", None)]


async def test_a_taken_name_gets_a_number_and_the_same_export_again_adds_none(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await _static(alice, "Wishlist", [lamp], {"Lamp": "for the desk"})
    await alice.ok("POST", "/api/lists", SERVERS)
    data = (await fetch_export(alice)).raw
    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/lists", {"kind": "static", "name": "wishlist"})
    await bob.ok("POST", "/api/lists", SERVERS)

    first = await import_own(api_database, bob, data)
    again = await import_own(api_database, bob, data)

    assert (first["result"]["lists_created"], first["result"]["lists_matched"]) == (1, 1)
    assert (again["result"]["lists_created"], again["result"]["lists_matched"]) == (0, 2)
    lists = await _lists(bob)
    assert set(lists) == {"Servers by RAM", "wishlist", "Wishlist (2)"}
    assert await _items(bob, lists["Wishlist (2)"]["id"]) == [("Lamp", "for the desk")]
    assert await _items(bob, lists["wishlist"]["id"]) == []


async def test_a_run_stopped_after_its_things_makes_its_lists_once(
    api_database, storage, monkeypatch
) -> None:
    from dataclasses import replace

    from app.application.imports import own_lists, sources

    alice = await member(api_database, "alice")
    await _static(alice, "Wishlist", [await alice.thing("Lamp")])
    bob = await member(api_database, "bob")
    status, preview = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})

    async def stops_after_the_lists(*args, **kwargs):
        await own_lists.add_lists(*args, **kwargs)
        raise OSError("the disk went away")

    monkeypatch.setitem(
        sources.SOURCES,
        "thinginator",
        replace(sources.SOURCES["thinginator"], finish_run=stops_after_the_lists),
    )
    assert await run_queued_import(api_database)
    monkeypatch.undo()
    stopped = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert stopped["status"] == "failed"
    assert await _lists(bob) == {}

    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done" and done["result"]["lists_created"] == 1
    (wishlist,) = (await _lists(bob)).values()
    assert await _items(bob, wishlist["id"]) == [("Lamp", None)]


async def test_hostile_lists_are_made_to_fit(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [{"id": f"t{number}", "name": f"Thing {number}"} for number in range(1, 4)]
    lists = {
        "lists": [
            {
                "name": "Bad\x00 name\ud800 " + "x" * 200,
                "kind": "static",
                "secret_owner": "eve@example.org",
                "view": "gallery",
                "columns": ["name", "name", "bad column!", 5],
                "sort": "price",
                "direction": "sideways",
                "items": [
                    {"thing": "t1", "note": "line one\nline two\x00"},
                    {"thing": "t1"},
                    {"thing": 3},
                    "not an item",
                ],
            },
            {
                "name": "Search",
                "kind": "dynamic",
                "q": "a\x00b" + "q" * 600,
                "status": "stolen",
                "sort": "manual",
                "place": "t99",
            },
            {"name": "search", "kind": "dynamic"},
            {"name": "No kind"},
            {"kind": "static"},
            "not a list",
            *({"name": f"List {number}", "kind": "dynamic"} for number in range(150)),
        ]
    }

    status, preview = await upload_own(bob, _with_lists(own_zip(things), lists))

    assert status == 201, preview
    warnings = {item["code"] for item in preview["preview"]["warnings"]}
    assert {"list_left_out", "list_detail_left_out", "list_item_left_out"} <= warnings
    assert {"list_item_missing", "list_place_missing", "text_shortened"} <= warnings
    assert preview["preview"]["counts"]["lists"] == 100
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["status"] == "done", done["error"]

    lists = await _lists(bob)
    assert len(lists) == 100
    (bad,) = (item for name, item in lists.items() if name.startswith("Bad"))
    assert "\x00" not in bad["name"] and "\ud800" not in bad["name"] and len(bad["name"]) == 80
    assert (bad["view"], bad["columns"], bad["sort"]) == ("rows", ["name"], "manual")
    assert await _items(bob, bad["id"]) == [("Thing 1", "line one line two")]
    search = lists["Search"]
    assert (search["q"], search["status"], search["sort"]) == ("ab" + "q" * 498, None, "name")
    assert search["place_id"] is not None
    # Each one stays editable through the API.
    for item in (bad, search):
        await bob.ok("PATCH", f"/api/lists/{item['id']}", {"name": f"Renamed {uuid4().hex[:6]}"})


async def test_a_list_naming_a_class_no_thing_carries_still_reads_after_the_trip(
    api_database, storage
) -> None:
    """The whole workspace's export carries every class: one no Thing carries
    yet may be what a list searches for or shows."""

    alice = await member(api_database, "alice")
    await alice.ok(
        "POST", "/api/classes", {"name": "Unused", "fields": [{"name": "Size", "type": "text"}]}
    )
    await alice.thing("Box")
    await alice.ok(
        "POST",
        "/api/lists",
        {
            "kind": "dynamic",
            "name": "Unused ones",
            "q": "class:unused",
            "columns": ["unused.size"],
        },
    )
    export = await fetch_export(alice)

    bob = await member(api_database, "bob")
    done = await import_own(api_database, bob, export.raw)

    assert done["status"] == "done", done
    status, found, _ = await bob.call("GET", "/api/things", q="class:unused", fields="unused.size")
    assert (status, found.get("items")) == (200, []), found
    classes = {row["name"]: row for row in (await bob.ok("GET", "/api/classes"))["items"]}
    assert [item["name"] for item in classes["Unused"]["fields"]] == ["Size"]


async def test_an_imported_lists_view_is_its_searchs_layout(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    lists = {
        "lists": [
            {"name": "Tools", "kind": "dynamic", "q": "tag:tools layout:table", "view": "cards"},
            {"name": "Plain", "kind": "dynamic", "q": "tag:tools", "view": "cards"},
        ]
    }

    await import_own(api_database, bob, _with_lists(own_zip([]), lists))

    imported = await _lists(bob)
    assert (imported["Tools"]["q"], imported["Tools"]["view"]) == (
        "tag:tools layout:table",
        "table",
    )
    assert imported["Plain"]["view"] == "cards"


async def test_an_export_from_before_layout_tree_brings_its_layout_rows_as_layout_tree(
    api_database, storage
) -> None:
    # An export made while the term was layout:rows, restored after 0038 rewrote
    # the stored ones: its lists read as they did, and nothing is said of it.
    bob = await member(api_database, "bob")
    await bob.thing("Drill", tags=["tools"])
    lists = {
        "lists": [
            {
                "name": "Tools",
                "kind": "dynamic",
                "q": 'tag:tools LAYOUT:Rows name:"layout:rows"',
                "view": "cards",
            },
        ]
    }

    done = await import_own(api_database, bob, _with_lists(own_zip([]), lists))

    tools = (await _lists(bob))["Tools"]
    assert (tools["q"], tools["view"]) == ('tag:tools LAYOUT:tree name:"layout:rows"', "rows")
    assert [item["code"] for item in done["result"]["warnings"]] == []
    status, body, _ = await bob.call("GET", "/api/things", q="list:tools")
    assert status == 200, body
