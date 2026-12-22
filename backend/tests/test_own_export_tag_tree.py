"""Thinginator's own export carries its tag tree (version 4): an import
puts each tag under the one it sat under, with its icon and colour, filling in
only what a tag of the same name here lacks. An export of part of the
workspace carries its Things' tags and the tags above them, nothing else.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL."""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _tag(person: Member, name: str) -> dict:
    return await person.ok("POST", "/api/things/tags", {"name": name})


def _shape(tags: list[dict]) -> dict[str, tuple]:
    names = {tag["id"]: tag["name"] for tag in tags}
    return {tag["name"]: (names.get(tag["parent_id"]), tag["icon"], tag["color"]) for tag in tags}


async def test_an_export_brings_its_tag_tree_into_another_workspace(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("USB-C cable", tags=["USB"])
    await alice.thing("Rake", tags=["Garden"])
    electronics = await _tag(alice, "Electronics")
    cables, usb = await _tag(alice, "Cables"), await _tag(alice, "USB")
    await alice.ok(
        "PATCH",
        f"/api/things/tags/{electronics['id']}",
        {"icon": "laptop", "color": "blue"},
    )
    await alice.ok("PATCH", f"/api/things/tags/{cables['id']}", {"parent_id": electronics["id"]})
    await alice.ok(
        "PATCH", f"/api/things/tags/{usb['id']}", {"parent_id": cables["id"], "icon": "🔌"}
    )
    # Bob has a USB tag of his own, red.
    await bob.thing("Hub", tags=["usb"])
    bobs_usb = (await bob.ok("GET", "/api/things/tags"))[0]
    await bob.ok("PATCH", f"/api/things/tags/{bobs_usb['id']}", {"color": "red"})

    export = await fetch_export(alice)
    assert export.manifest["version"] == 5
    done = await import_own(api_database, bob, export.raw)
    assert done["status"] == "done", done
    # Garden for the rake; Electronics and Cables only other tags sit under.
    assert done["result"]["tags_created"] == 3

    assert _shape(await bob.ok("GET", "/api/things/tags")) == {
        "Cables": ("Electronics", None, None),
        "Electronics": (None, "laptop", "blue"),
        "Garden": (None, None, None),
        # His own name and colour; where it sits and its icon from the export.
        "usb": ("Cables", "🔌", "red"),
    }


async def test_a_part_of_the_workspace_carries_its_tags_and_the_ones_above(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    cable = await alice.thing("USB-C cable", tags=["USB"])
    await alice.thing("Rake", tags=["Garden"])
    cables, usb = await _tag(alice, "Cables"), await _tag(alice, "USB")
    await alice.ok("PATCH", f"/api/things/tags/{usb['id']}", {"parent_id": cables["id"]})
    await alice.ok("PATCH", f"/api/things/tags/{cables['id']}", {"color": "teal"})

    export = await fetch_export(alice, f"/api/things/{cable['id']}/export")
    assert export.document["tags"] == [
        {"name": "Cables", "color": "teal"},
        {"name": "USB", "parent": "Cables"},
    ]
