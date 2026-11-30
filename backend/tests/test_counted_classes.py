"""A counted class: its Things are counted, as consumables are, and have −
and + beside their quantity on their page and in lists (``counted`` on the
Thing and on each Thing of a list). A class extending a counted one counts
its Things too. A ``PUT`` that leaves ``counted`` out keeps it; class files
(version 5) and the own export carry it.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _consumable(owner: Member, **more) -> dict:
    return await owner.ok(
        "POST",
        "/api/classes",
        {"name": "Consumable", "fields": [{"name": "Keep", "type": "number"}], **more},
    )


async def _listed(owner: Member, q: str = "") -> dict[str, bool]:
    page = await owner.ok("GET", "/api/things", q=q)
    return {item["name"]: item["counted"] for item in page["items"]}


async def test_the_things_of_a_counted_class_and_of_one_extending_it_are_counted(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    consumable = await _consumable(alice, counted=True)
    board = await alice.ok(
        "POST", "/api/classes", {"name": "Dev board", "parent_id": consumable["id"]}
    )
    tool = await alice.ok("POST", "/api/classes", {"name": "Tool"})
    atom = await alice.thing("M5 Atom Lite", quantity=7, class_ids=[board["id"]])
    await alice.thing("Fuse", quantity=0, class_ids=[consumable["id"]])
    await alice.thing("Drill", class_ids=[tool["id"]])
    await alice.thing("Lamp")

    assert consumable["counted"] is True
    got = await alice.ok("GET", f"/api/classes/{board['id']}")
    assert (got["counted"], got["counted_inherited"]) == (False, True)
    assert (await alice.ok("GET", f"/api/things/{atom['id']}"))["counted"] is True
    assert await _listed(alice) == {
        "Drill": False,
        "Fuse": True,
        "Lamp": False,
        "M5 Atom Lite": True,
    }


async def test_a_put_leaving_counted_out_keeps_it_and_false_clears_it(api_database) -> None:
    alice = await member(api_database, "alice")
    consumable = await _consumable(alice, counted=True)
    await alice.thing("Fuse", class_ids=[consumable["id"]])
    path = f"/api/classes/{consumable['id']}"
    keep = {"id": consumable["fields"][0]["id"], "name": "Keep", "type": "number"}

    renamed = await alice.edit_class_ok(path, {"name": "Spare", "fields": [keep]})
    assert renamed["counted"] is True

    cleared = await alice.edit_class_ok(path, {"name": "Spare", "fields": [keep], "counted": False})
    assert cleared["counted"] is False
    assert await _listed(alice) == {"Fuse": False}


async def test_a_class_file_carries_a_counted_class_as_version_5(api_database) -> None:
    alice = await member(api_database, "alice")
    consumable = await _consumable(alice, counted=True)
    tool = await alice.ok("POST", "/api/classes", {"name": "Tool"})

    one = await alice.ok("GET", "/api/classes/export", class_id=consumable["id"])
    every = await alice.ok("GET", "/api/classes/export")

    assert (one["version"], one["classes"][0]["counted"]) == (5, True)
    by_key = {item["key"]: item for item in every["classes"]}
    assert "counted" not in by_key["tool"]
    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/classes/import", {"file": every})
    made = {
        item["name"]: item["counted"] for item in (await bob.ok("GET", "/api/classes"))["items"]
    }
    assert made == {"Consumable": True, "Tool": False}
    # A file with no counted class is the version it was.
    plain = await alice.ok("GET", "/api/classes/export", class_id=tool["id"])
    assert plain["version"] == 1


async def test_the_own_export_brings_a_counted_class_back_counted(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    consumable = await _consumable(alice, counted=True)
    tool = await alice.ok("POST", "/api/classes", {"name": "Tool"})
    await alice.thing("Fuse", quantity=2, class_ids=[consumable["id"]])
    await alice.thing("Drill", class_ids=[tool["id"]])

    bob = await member(api_database, "bob")
    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    made = {
        item["name"]: item["counted"] for item in (await bob.ok("GET", "/api/classes"))["items"]
    }
    assert made == {"Consumable": True, "Tool": False}
    assert await _listed(bob) == {"Drill": False, "Fuse": True}
