"""A workspace moved by export and import behaves like the one it came from.

A workspace with one of everything (``export_workspace``) goes into another
one, and what a member sees is the same on both sides, before and after the
same edits: a price changed, a host renamed, a new Thing added. Its second
export says what the first one said.
"""

from __future__ import annotations

import io
import json
import zipfile
from datetime import timedelta

import pytest
from sqlalchemy import update

from db.models import Thing, ThingFile, utc_now
from tests.export_support import Export, fetch_export, import_own, own_zip, things_by_name
from tests.export_workspace import field_id, rich_workspace
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

# What is each workspace's own, and never the same in two.
OWN = {"id", "at", "export_id", "exported_at", "receipt_file_id"}


def _seen(thing: dict) -> dict:
    """What a Thing's page shows of it, less the ids."""

    fields = [
        "asset_id",
        "status",
        "quantity",
        "manufacturer",
        "model",
        "serial_number",
        "purchased_at",
        "price",
        "currency",
        "vendor",
        "link",
        "warranty_until",
        "notes",
        "tags",
        "created_at",
        "updated_at",
        "details_shown",
        "purchase_shown",
    ]
    return {key: thing[key] for key in fields} | {
        "classes": {
            cls["name"]: {item["name"]: item["value"] for item in cls["fields"]}
            for cls in thing["applied_classes"]
        },
    }


async def _purchases(owner: Member, thing: dict) -> list[dict]:
    rows = (await owner.ok("GET", f"/api/things/{thing['id']}/purchases"))["items"]
    return [{key: value for key, value in row.items() if key not in OWN} for row in rows]


async def _files(owner: Member, thing: dict) -> list[tuple]:
    rows = []
    for what in ("photos", "documents"):
        rows += (await owner.ok("GET", f"/api/things/{thing['id']}/{what}"))["items"]
    return [(row["name"], row.get("kind"), row["size_bytes"], row["created_at"]) for row in rows]


async def _all(owner: Member) -> dict[str, dict]:
    return {name: _seen(thing) for name, thing in (await things_by_name(owner)).items()}


def _lists(export: Export) -> dict:
    with zipfile.ZipFile(io.BytesIO(export.raw)) as archive:
        return json.loads(archive.read("lists.json"))


def _comparable(document: dict) -> dict:
    """An export's content by names, its order and its own ids set aside."""

    names = {cls["id"]: cls["name"] for cls in document["classes"]}
    blocks = document["builtin"].items()
    for owner, fields in [
        *((cls["name"], cls.get("fields", [])) for cls in document["classes"]),
        *((key, block.get("fields", [])) for key, block in blocks),
    ]:
        names |= {item["id"]: f"{owner}.{item['name']}" for item in fields}
    names |= {thing["id"]: thing["name"] for thing in document["things"]}

    def named(value):
        if isinstance(value, dict):
            return {key: named(item) for key, item in value.items() if key != "id"}
        if isinstance(value, list):
            return [named(item) for item in value]
        return names.get(value, value) if isinstance(value, str) else value

    things = {}
    for thing in named(document["things"]):
        # Each import adds an entry of its own, and orders a Thing's values its way.
        thing["events"] = [row for row in thing["events"] if row["type"] != "imported"]
        for key in ("values", "unfollowed"):
            thing[key] = sorted(thing.get(key, []), key=str)
        things[thing["name"]] = thing
    return {
        "things": things,
        "classes": {cls["name"]: cls for cls in named(document["classes"])},
        "builtin": named(document["builtin"]),
        "tags": sorted(document["tags"], key=lambda tag: tag["name"]),
        "default_classes": named(document["default_classes"]),
    }


async def _same_edits(owner: Member) -> None:
    things = await things_by_name(owner)
    rig = next(
        row for row in (await owner.ok("GET", "/api/classes"))["items"] if row["name"] == "Rig"
    )
    for name in ("Server", "Loner"):
        path = f"/api/things/{things[name]['id']}"
        await owner.ok("PATCH", path, {"price": "250.00"})
        host = {"field_id": field_id(rig, "Hostname"), "value": f"new-{name}"}
        await owner.ok("PUT", f"{path}/fields", {"values": [host]})
    await owner.ok("POST", "/api/things", {"name": "Added after", "price": "9.00"})


async def test_a_moved_workspace_behaves_like_its_source(api_database, storage) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    made = await rich_workspace(alice)
    # Added and changed long ago, each file on a day of its own.
    long_ago = utc_now() - timedelta(days=400)
    async with api_database.session_factory() as db:
        await db.execute(update(Thing).values(created_at=long_ago, updated_at=long_ago))
        await db.execute(update(ThingFile).values(created_at=long_ago + timedelta(days=3)))
        await db.commit()

    first = await fetch_export(alice)
    done = await import_own(api_database, bob, first.raw)

    assert (done["preview"]["warnings"], done["result"]["warnings"]) == ([], [])
    before = await _all(alice)
    assert await _all(bob) == before
    assert before["Server"]["price"] == "100.00", "not the latest purchase's"
    copies = await things_by_name(bob)
    for name in ("Server", "Loner", "Old"):
        assert await _purchases(bob, copies[name]) == await _purchases(alice, made[name])
        assert await _files(bob, copies[name]) == await _files(alice, made[name])
    again = await fetch_export(bob)
    assert _comparable(again.document) == _comparable(first.document)
    assert [row["name"] for row in _lists(again)["lists"]] == ["Picked", "Rigs"]

    await _same_edits(alice)
    await _same_edits(bob)

    after, theirs = await _all(alice), await _all(bob)
    for thing in (*after.values(), *theirs.values()):
        # When each side was edited is its own.
        del thing["updated_at"], thing["created_at"]
    assert theirs == after
    classes = after["Server"]["classes"]
    assert (classes["Rig"]["Cost"], classes["Label"]["Printed name"]) == ("250", "new-Server")
    classes = after["Loner"]["classes"]
    assert (classes["Rig"]["Cost"], classes["Label"]["Printed name"]) == ("7", "mine")
    added = after["Added after"]["classes"]
    assert list(added) == ["Label", "Rig"]
    assert (added["Rig"]["Room"], added["Rig"]["Cost"]) == ("Attic", "9")


async def test_a_day_yet_to_come_in_an_edited_export_is_today(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    lamp = {"id": "t1", "name": "Lamp", "updated_at": "2999-01-01T00:00:00+00:00"}

    await import_own(api_database, bob, own_zip([lamp]))

    changed = (await things_by_name(bob))["Lamp"]["updated_at"]
    assert changed[:4] < "2999"
