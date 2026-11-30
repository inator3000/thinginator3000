"""The edit form's Save as one PATCH: field edits, built-in classes removed or
shown, classes removed or applied and class values, in one transaction.

A request that fails leaves the Thing as it was, whatever part of it failed.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio

PURCHASE = {
    "purchased_at": "2024-03-02",
    "price": "1299.00",
    "currency": "USD",
    "vendor": "Rozetka",
    "warranty_until": "2027-03-02",
}
DETAILS = {"manufacturer": "Sony", "model": "ILCE-7M3", "serial_number": "S-1", "quantity": 3}


async def _history(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def _class(alice, name: str, *fields: dict) -> dict:
    return await alice.ok("POST", "/api/classes", {"name": name, "fields": list(fields)})


def _field(cls: dict, name: str) -> str:
    return next(field["id"] for field in cls["fields"] if field["name"] == name)


def _values(thing: dict, class_name: str) -> dict:
    block = next(item for item in thing["applied_classes"] if item["name"] == class_name)
    return {field["name"]: field["value"] for field in block["fields"]}


async def test_one_patch_saves_edits_removals_and_class_values_together(api_database) -> None:
    alice = await member(api_database, "alice")
    display = await _class(alice, "Display", {"name": "Size", "type": "number"})
    lens = await _class(alice, "Lens", {"name": "Mount", "type": "text"})
    camera = await alice.thing(
        "Camera",
        **PURCHASE,
        **DETAILS,
        class_ids=[display["id"], lens["id"]],
        field_values=[{"field_id": _field(display, "Size"), "value": "3"}],
    )

    saved = await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {
            "name": "Camera body",
            "manufacturer": "Sony Corp",
            "purchase_shown": False,
            "remove_class_ids": [display["id"]],
            "field_values": [{"field_id": _field(lens, "Mount"), "value": "E"}],
        },
    )

    assert saved["name"] == "Camera body" and saved["manufacturer"] == "Sony Corp"
    assert saved["purchase_shown"] is False
    assert {key: saved[key] for key in PURCHASE} == dict.fromkeys(PURCHASE)
    assert [item["name"] for item in saved["applied_classes"]] == ["Lens"]
    assert _values(saved, "Lens") == {"Mount": "E"}
    stored = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert stored["purchase_shown"] is False and stored["price"] is None
    # History says it as the separate actions did.
    # Newest first: the latest of each type.
    events = {}
    for item in await _history(alice, camera["id"]):
        events.setdefault(item["event_type"], item["payload"])
    assert events["updated"]["changes"]["manufacturer"] == {"from": "Sony", "to": "Sony Corp"}
    assert events["builtin_removed"]["block"] == "purchase"
    assert events["builtin_removed"]["dropped_values"] == 4
    assert events["class_removed"]["class"]["name"] == "Display"
    # Its value is kept on the Thing, archived.
    assert events["class_removed"]["archived_values"] == 1
    assert events["class_removed"]["dropped_values"] == 0
    assert events["fields_changed"]["changes"][0]["to"] == "E"


async def test_removing_details_in_a_patch_clears_it_and_resets_quantity(api_database) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera", **DETAILS)

    saved = await alice.ok("PATCH", f"/api/things/{camera['id']}", {"details_shown": False})

    assert saved["details_shown"] is False
    assert {key: saved[key] for key in DETAILS} == {**dict.fromkeys(DETAILS), "quantity": 1}
    removed = next(
        item
        for item in await _history(alice, camera["id"])
        if item["event_type"] == "builtin_removed"
    )
    assert removed["payload"]["changes"]["quantity"] == {"from": 3, "to": 1}


async def test_a_failing_part_leaves_the_whole_save_undone(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    lens = await _class(alice, "Lens", {"name": "Mount", "type": "text"})
    # Another workspace's class: as unknown here as a made-up id.
    foreign = await _class(bob, "Foreign", {"name": "X", "type": "text"})
    camera = await alice.thing("Camera", **PURCHASE, class_ids=[lens["id"]])
    before = await alice.ok("GET", f"/api/things/{camera['id']}")
    events_before = len(await _history(alice, camera["id"]))

    status, body, _ = await alice.call(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"name": "Renamed", "purchase_shown": False, "add_class_ids": [foreign["id"]]},
    )

    assert status == 404 and body["detail"]["code"] == "class.not_found"
    after = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert after == before
    assert len(await _history(alice, camera["id"])) == events_before


async def test_a_patch_cannot_hide_a_block_and_set_its_fields(api_database) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera", **PURCHASE, **DETAILS)

    for payload in (
        {"purchase_shown": False, "price": "10"},
        # The currency belongs to the price.
        {"purchase_shown": False, "currency": "EUR"},
        {"details_shown": False, "quantity": 1},
        {"details_shown": False, "model": None},
    ):
        status, _body, _ = await alice.call("PATCH", f"/api/things/{camera['id']}", payload)
        assert status == 422, payload
    stored = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert stored["price"] == PURCHASE["price"] and stored["quantity"] == 3
    # Setting a hidden block's fields while showing it is fine.
    status, _body, _ = await alice.call(
        "PATCH", f"/api/things/{camera['id']}", {"purchase_shown": True, "price": "10"}
    )
    assert status == 200
    for field in (
        "details_shown",
        "purchase_shown",
        "remove_class_ids",
        "add_class_ids",
        "field_values",
    ):
        status, _body, _ = await alice.call("PATCH", f"/api/things/{camera['id']}", {field: None})
        assert status == 422, field


async def test_hiding_a_hidden_block_or_naming_classes_as_they_are_changes_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lens = await _class(alice, "Lens", {"name": "Mount", "type": "text"})
    display = await _class(alice, "Display", {"name": "Size", "type": "number"})
    garage = await alice.thing("Garage", is_place=True, class_ids=[lens["id"]])
    events_before = len(await _history(alice, garage["id"]))

    saved = await alice.ok(
        "PATCH",
        f"/api/things/{garage['id']}",
        {
            "purchase_shown": False,
            "details_shown": True,
            # Removed from another tab already; applied already.
            "remove_class_ids": [display["id"]],
            "add_class_ids": [lens["id"]],
        },
    )

    assert (saved["details_shown"], saved["purchase_shown"]) == (True, False)
    assert saved["updated_at"] == garage["updated_at"]
    assert len(await _history(alice, garage["id"])) == events_before


async def test_added_classes_go_after_the_others_and_a_class_applied_elsewhere_stays(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lens = await _class(alice, "Lens", {"name": "Mount", "type": "text"})
    display = await _class(alice, "Display", {"name": "Size", "type": "number"})
    strap = await _class(alice, "Strap", {"name": "Length", "type": "number"})
    camera = await alice.thing("Camera", class_ids=[lens["id"]])
    # Another tab applies Display while this form is open; the form takes Lens off.
    await alice.ok("POST", f"/api/things/{camera['id']}/classes", {"class_id": display["id"]})

    saved = await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"remove_class_ids": [lens["id"]], "add_class_ids": [strap["id"]]},
    )

    assert [item["name"] for item in saved["applied_classes"]] == ["Display", "Strap"]
    status, _body, _ = await alice.call(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"remove_class_ids": [strap["id"]], "add_class_ids": [strap["id"]]},
    )
    assert status == 422


async def test_a_class_applied_in_the_same_request_takes_values_and_blocks_show(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lens = await _class(alice, "Lens", {"name": "Mount", "type": "text"})
    display = await _class(alice, "Display", {"name": "Size", "type": "number"})
    garage = await alice.thing("Garage", is_place=True, class_ids=[lens["id"]])

    saved = await alice.ok(
        "PATCH",
        f"/api/things/{garage['id']}",
        {
            "add_class_ids": [display["id"], lens["id"]],
            "purchase_shown": True,
            # A field of a class applied by the same request.
            "field_values": [{"field_id": _field(display, "Size"), "value": "27"}],
        },
    )

    assert [item["name"] for item in saved["applied_classes"]] == ["Lens", "Display"]
    assert _values(saved, "Display") == {"Size": "27"}
    assert saved["purchase_shown"] is True
    types = [item["event_type"] for item in await _history(alice, garage["id"])]
    assert "class_applied" in types and "builtin_added" in types


async def test_a_new_thing_can_start_without_either_block(api_database) -> None:
    alice = await member(api_database, "alice")

    bare = await alice.thing("Cable", details_shown=False, purchase_shown=False)
    # A place asked to show Purchase & warranty shows it, empty.
    shelf = await alice.thing("Shelf", is_place=True, purchase_shown=True)

    assert (bare["details_shown"], bare["purchase_shown"]) == (False, False)
    assert bare["quantity"] == 1
    assert (shelf["details_shown"], shelf["purchase_shown"]) == (True, True)
    for fields in (
        {"details_shown": False, "manufacturer": "Sony"},
        {"details_shown": False, "quantity": 2},
        {"purchase_shown": False, "price": "5", "currency": "EUR"},
    ):
        status, _body, _ = await alice.call("POST", "/api/things", {"name": "X", **fields})
        assert status == 422, fields
    # Quantity left at its default is no value of the hidden Details.
    status, _body, _ = await alice.call(
        "POST", "/api/things", {"name": "Y", "details_shown": False, "quantity": 1}
    )
    assert status == 201
