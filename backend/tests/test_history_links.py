"""Which Things and classes a History entry names that it may link to.

History links every Thing an entry names (the place it was added in or moved
to and from, the Thing it was duplicated from, the one it went with when its
status was marked with it) and the class it names, but only while that Thing
or class is still in the workspace: a deleted one stays plain text. Every test
runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own
PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _events(alice, thing: dict) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing['id']}/events"))["items"]


async def _entry(alice, thing: dict, event_type: str) -> dict:
    (entry,) = [e for e in await _events(alice, thing) if e["event_type"] == event_type]
    return entry


def _things(entry: dict) -> set[str]:
    return set(entry["linkable_thing_ids"])


async def test_entries_link_the_things_they_name_while_they_are_here(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    office = await alice.thing("Office", is_place=True)
    shed = await alice.thing("Shed", is_place=True)

    # Added in Garage: «Added», «in Garage».
    lamp = await alice.thing("Lamp", parent_id=garage["id"])
    assert _things(await _entry(alice, lamp, "created")) == {garage["id"]}

    # «Duplicated from Lamp», «in Garage».
    copy = await alice.ok("POST", f"/api/things/{lamp['id']}/duplicate")
    assert _things(await _entry(alice, copy, "duplicated")) == {lamp["id"], garage["id"]}

    # «Moved to Office», «from Garage».
    await alice.ok("POST", f"/api/things/{lamp['id']}/move", {"parent_id": office["id"]})
    assert _things(await _entry(alice, lamp, "moved")) == {garage["id"], office["id"]}

    # Marked with the Box it is in: «with Box».
    box = await alice.thing("Box", parent_id=office["id"])
    bulb = await alice.thing("Bulb", parent_id=box["id"])
    await alice.ok("PATCH", f"/api/things/{box['id']}", {"status": "gone", "status_inside": True})
    assert _things(await _entry(alice, bulb, "status_changed")) == {box["id"]}

    # A Thing it names that is deleted since is named, linked no more:
    # «Moved to Office», «from Shed» once Shed is gone; «Duplicated from Lamp»
    # once Lamp is.
    rake = await alice.thing("Rake", parent_id=shed["id"])
    await alice.ok("POST", f"/api/things/{rake['id']}/move", {"parent_id": office["id"]})
    await alice.ok("DELETE", f"/api/things/{shed['id']}")
    assert _things(await _entry(alice, rake, "moved")) == {office["id"]}
    assert _things(await _entry(alice, rake, "created")) == set()
    await alice.ok("DELETE", f"/api/things/{lamp['id']}")
    assert _things(await _entry(alice, copy, "duplicated")) == {garage["id"]}

    # «Deleted Bulb» on the Box: the Bulb is gone, so it is plain text.
    await alice.ok("DELETE", f"/api/things/{bulb['id']}")
    assert _things(await _entry(alice, box, "child_deleted")) == set()


async def test_class_entries_link_the_class_while_it_is_here(api_database) -> None:
    alice = await member(api_database, "alice")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "Rack", "type": "text"}]}
    )
    gone = await alice.ok("POST", "/api/classes", {"name": "Router"})
    rack_field = server["fields"][0]["id"]
    box = await alice.thing(
        "eva-01",
        class_ids=[server["id"], gone["id"]],
        field_values=[{"field_id": rack_field, "value": "R1"}],
    )

    # «Server fields removed»: the class's field with a value here went.
    await alice.edit_class_ok(f"/api/classes/{server['id']}", {"name": "Server", "fields": []})
    # «No longer a Router», the class deleted from the workspace.
    await alice.ok("DELETE", f"/api/classes/{gone['id']}", detach="true")

    classes = {
        (e["event_type"], e["payload"]["class"]["name"]): e["linkable_class_ids"]
        for e in await _events(alice, box)
        if e["event_type"] in ("class_applied", "class_removed", "class_fields_removed")
    }
    assert classes == {
        ("class_applied", "Server"): [server["id"]],
        ("class_fields_removed", "Server"): [server["id"]],
        ("class_applied", "Router"): [],
        ("class_removed", "Router"): [],
    }

    # «No longer a Server», taken off the Thing: the class is still here.
    await alice.ok("DELETE", f"/api/things/{box['id']}/classes/{server['id']}")
    removed = [e for e in await _events(alice, box) if e["event_type"] == "class_removed"]
    assert {e["payload"]["class"]["name"]: e["linkable_class_ids"] for e in removed} == {
        "Server": [server["id"]],
        "Router": [],
    }
