"""What a whole workspace's export brings besides its Things: the classes and
tags no Thing has yet, the classes a new Thing gets, and, in a new workspace,
the starter classes as they were changed there.
"""

from __future__ import annotations

import pytest

from app import config
from tests.export_support import fetch_export, import_own, own_zip, things_by_name, upload_own
from tests.export_workspace import field_id
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _classes(owner: Member) -> dict[str, dict]:
    return {row["name"]: row for row in (await owner.ok("GET", "/api/classes"))["items"]}


async def _set_defaults(owner: Member, *class_ids: str) -> None:
    home = await personal_id(owner)
    await owner.ok("PUT", f"/api/workspaces/{home}/default-classes", {"class_ids": [*class_ids]})


async def _defaults(owner: Member) -> list[str]:
    return [row["name"] for row in (await owner.ok("GET", "/api/settings"))["default_classes"]]


async def test_classes_and_tags_no_thing_has_and_the_default_classes_move_too(
    api_database, storage
) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    box = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Box", "fields": [{"name": "Size", "type": "text", "default": "M"}]},
    )
    label = await alice.ok("POST", "/api/classes", {"name": "Label"})
    await _set_defaults(alice, label["id"], box["id"])
    lamp = await alice.thing("Lamp", class_ids=[], tags=["lit"])
    top = await alice.ok("POST", "/api/things/tags", {"name": "someday", "color": "green"})
    below = {"name": "maybe", "parent_id": top["id"], "icon": "tag"}
    await alice.ok("POST", "/api/things/tags", below)

    export = await fetch_export(alice)
    done = await import_own(api_database, bob, export.raw)

    assert set(await _classes(bob)) == {"Box", "Label"}
    tags = {row["name"]: row for row in await bob.ok("GET", "/api/things/tags")}
    assert set(tags) == {"lit", "someday", "maybe"}
    assert (tags["someday"]["color"], tags["maybe"]["icon"]) == ("green", "tag")
    assert tags["maybe"]["parent_id"] == tags["someday"]["id"]
    assert done["preview"]["counts"]["tags"] == done["preview"]["new_tags"] == 3
    assert done["result"]["tags_created"] == 3
    # A new Thing named only by its name gets the same classes here as there.
    assert await _defaults(bob) == await _defaults(alice) == ["Label", "Box"]
    for owner in (alice, bob):
        added = await owner.thing("Crate")
        assert [cls["name"] for cls in added["applied_classes"]] == ["Label", "Box"]
        assert added["applied_classes"][1]["fields"][0]["value"] == "M"
    # A part of the workspace brings none of it.
    part = (await fetch_export(alice, f"/api/things/{lamp['id']}/export")).document
    assert (part["classes"], [tag["name"] for tag in part["tags"]]) == ([], ["lit"])
    assert "default_classes" not in part


async def test_a_workspace_in_use_keeps_the_default_classes_it_has(api_database, storage) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    label = await alice.ok("POST", "/api/classes", {"name": "Label"})
    await _set_defaults(alice, label["id"])
    raw = (await fetch_export(alice)).raw
    await bob.thing("Lamp")

    await import_own(api_database, bob, raw)
    assert await _defaults(bob) == []

    # One with no Things yet, and default classes of its own, keeps those too.
    carol = await member(api_database, "carol")
    mine = await carol.ok("POST", "/api/classes", {"name": "Mine"})
    await _set_defaults(carol, mine["id"])
    await import_own(api_database, carol, raw)
    assert await _defaults(carol) == ["Mine"]


async def test_a_new_workspaces_starter_class_gives_way_to_the_exports(
    api_database, storage, monkeypatch
) -> None:
    monkeypatch.setattr(config, "THING_STARTER_CLASSES", True)
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    drive = (await _classes(alice))["Drive"]
    fields = [
        {"id": field_id(drive, "Capacity"), "name": "Capacity", "type": "number", "unit": "TB"},
        {
            "id": field_id(drive, "Interface"),
            "name": "Interface",
            "type": "text",
            "default": "SATA",
        },
        {"name": "Cost", "type": "number", "follows": {"column": "price"}},
    ]
    await alice.edit_class_ok(
        f"/api/classes/{drive['id']}",
        {"name": "Drive", "name_template": "{maker} {capacity}", "counted": True, "fields": fields},
    )
    # Bob made the phone class his own already.
    phone = (await _classes(bob))["Phone"]
    await bob.edit_class_ok(
        f"/api/classes/{phone['id']}", {"name": "Phone", "description": "Mine", "fields": []}
    )
    raw = (await fetch_export(alice)).raw

    status, answer = await upload_own(bob, raw)
    assert status == 201, answer
    plan = {row["name"]: row["matched"] for row in answer["preview"]["classes"]}
    assert [name for name, matched in plan.items() if not matched] == ["Drive"]
    await import_own(api_database, bob, raw, choices={"classes": {}, "fields": {}})

    def shape(cls: dict) -> tuple:
        keys = ("name", "type", "unit", "required", "default")
        links = [(item["follows"] or {}).get("column") for item in cls["fields"]]
        return (
            cls["description"],
            cls["name_template"],
            cls["counted"],
            [tuple(item[key] for key in keys) for item in cls["fields"]],
            links,
        )

    here, there = await _classes(bob), await _classes(alice)
    assert shape(here["Drive"]) == shape(there["Drive"])
    assert here["Phone"]["description"] == "Mine"
    # The slots of the other starter classes still take it.
    storage_slot = next(item for item in here["Server"]["fields"] if item["name"] == "Storage")
    assert [cls["name"] for cls in storage_slot["accepts_classes"]] == ["Drive"]
    # In a workspace with Things a starter class is a class like any other.
    carol = await member(api_database, "carol")
    await carol.thing("Lamp")
    await import_own(api_database, carol, raw)
    assert (await _classes(carol))["Drive"]["name_template"] is None


async def test_a_starter_class_another_field_follows_stays(
    api_database, storage, monkeypatch
) -> None:
    monkeypatch.setattr(config, "THING_STARTER_CLASSES", True)
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    drive = (await _classes(alice))["Drive"]
    await alice.edit_class_ok(
        f"/api/classes/{drive['id']}", {"name": "Drive", "counted": True, "fields": []}
    )
    # Bob's own class follows a field of a starter class he never edited.
    theirs = await _classes(bob)
    capacity = {"field_id": field_id(theirs["Drive"], "Capacity")}
    await bob.ok(
        "POST",
        "/api/classes",
        {"name": "Kit", "fields": [{"name": "Cap", "type": "number", "follows": capacity}]},
    )

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    here = await _classes(bob)
    assert here["Kit"]["fields"][0]["follows"]["field_id"] == capacity["field_id"]
    assert field_id(here["Drive"], "Capacity") == capacity["field_id"]
    assert here["Drive"]["counted"] is False


async def test_very_many_tags_no_thing_has_are_cut_off_with_a_word(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    raw = own_zip(
        [{"id": "t1", "name": "Lamp", "tags": ["last"]}],
        extra_things={"tags": [{"name": f"tag {n}"} for n in range(2001)] + [{"name": "last"}]},
    )

    status, answer = await upload_own(bob, raw)

    assert status == 201, answer
    assert answer["preview"]["counts"]["tags"] == 2001
    assert [row["code"] for row in answer["preview"]["warnings"]] == ["tag_left_out"]
    assert await things_by_name(bob) == {}
