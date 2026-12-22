"""What a class's fields do on their own travels with a Thinginator export:
their default values, the field or the built-in column they follow, and the
Things on which a following field was changed by hand.
"""

from __future__ import annotations

import pytest

from tests.export_support import (
    fetch_export,
    import_own,
    own_zip,
    things_by_name,
    upload_own,
    warning_counts,
)
from tests.export_workspace import field_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _class(owner: Member, name: str) -> dict:
    return next(
        row for row in (await owner.ok("GET", "/api/classes"))["items"] if row["name"] == name
    )


def _values(thing: dict) -> dict[str, str | None]:
    return {
        item["name"]: item["value"] for cls in thing["applied_classes"] for item in cls["fields"]
    }


async def _phone(owner: Member) -> dict:
    return await owner.ok(
        "POST",
        "/api/classes",
        {
            "name": "Phone",
            "fields": [
                {"name": "Color", "type": "text", "default": "black"},
                {"name": "Cost", "type": "number", "follows": {"column": "price"}},
            ],
        },
    )


async def test_a_moved_workspace_keeps_defaults_and_links(api_database, storage) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    phone = await _phone(alice)
    await alice.thing("Pixel", price="10.00", class_ids=[phone["id"]])
    typed = await alice.thing("Typed by hand", price="10.00", class_ids=[phone["id"]])
    await alice.ok(
        "PUT",
        f"/api/things/{typed['id']}/fields",
        {"values": [{"field_id": field_id(phone, "Cost"), "value": "7"}]},
    )

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert (done["preview"]["warnings"], done["result"]["warnings"]) == ([], [])
    for owner in (alice, bob):
        things = await things_by_name(owner)
        for name in ("Pixel", "Typed by hand"):
            await owner.ok("PATCH", f"/api/things/{things[name]['id']}", {"price": "20.00"})
        cls = await _class(owner, "Phone")
        await owner.thing("New one", price="5.00", class_ids=[cls["id"]])
        after = {name: _values(thing) for name, thing in (await things_by_name(owner)).items()}
        assert after == {
            "Pixel": {"Color": "black", "Cost": "20"},
            "Typed by hand": {"Color": "black", "Cost": "7"},
            "New one": {"Color": "black", "Cost": "5"},
        }


async def test_a_field_follows_another_classs_field_after_the_move(api_database, storage) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    rig = await alice.ok(
        "POST", "/api/classes", {"name": "Rig", "fields": [{"name": "Hostname", "type": "text"}]}
    )
    # Before ``Rig`` by name, so it is made first there: the link comes after both.
    label = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Label",
            "fields": [
                {
                    "name": "Printed name",
                    "type": "text",
                    "follows": {"field_id": field_id(rig, "Hostname")},
                }
            ],
        },
    )
    await alice.thing(
        "Server",
        class_ids=[rig["id"], label["id"]],
        field_values=[{"field_id": field_id(rig, "Hostname"), "value": "eva-01"}],
    )
    sticker = await alice.thing("Sticker", class_ids=[label["id"]])

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    copy = (await things_by_name(bob))["Server"]
    theirs = await _class(bob, "Rig")
    renamed = await bob.ok(
        "PUT",
        f"/api/things/{copy['id']}/fields",
        {"values": [{"field_id": field_id(theirs, "Hostname"), "value": "eva-09"}]},
    )
    assert _values(renamed) == {"Hostname": "eva-09", "Printed name": "eva-09"}
    # A part of the workspace brings the class its field follows a field of.
    part = await fetch_export(alice, f"/api/things/{sticker['id']}/export")
    assert {row["name"] for row in part.document["classes"]} == {"Label", "Rig"}


async def test_a_class_that_is_here_already_keeps_its_own_defaults_and_links(
    api_database, storage
) -> None:
    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    await _phone(alice)
    phone = await _class(alice, "Phone")
    await alice.thing("Pixel", price="10.00", class_ids=[phone["id"]])
    await bob.ok(
        "POST",
        "/api/classes",
        {
            "name": "Phone",
            "fields": [
                {"name": "Color", "type": "text", "default": "white"},
                {"name": "Cost", "type": "number"},
            ],
        },
    )
    # The import's own words say so: the class here is not the one of the export.
    status, answer = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201
    assert {row["code"]: row["count"] for row in answer["preview"]["warnings"]} == {
        "defaults_kept": 2
    }
    fields = {item["name"]: item for item in (await _class(bob, "Phone"))["fields"]}
    assert (fields["Color"]["default"], fields["Cost"]["follows"]) == ("white", None)


async def test_an_older_export_says_what_it_lacks_and_keeps_values_of_their_own(
    api_database, storage
) -> None:
    """An export of version 4 names no defaults or links. Set by hand on the
    class here first, a link leaves alone the value that is not its source's."""

    bob = await member(api_database, "bob")
    await _phone(bob)
    fields = [{"id": "f1", "name": "Color", "type": "text"}]
    fields.append({"id": "f2", "name": "Cost", "type": "number"})
    data = own_zip(
        [
            {
                "id": f"t{number}",
                "name": name,
                "price": "10.00",
                "currency": "EUR",
                "classes": ["c1"],
                "values": [{"field": "f2", "number": cost}],
            }
            for number, (name, cost) in enumerate({"Same": "10", "Own": "7"}.items(), 1)
        ],
        classes=[{"id": "c1", "name": "Phone", "fields": fields}],
        manifest={"version": 4},
    )

    done = await import_own(api_database, bob, data)

    assert done["status"] == "done"
    assert warning_counts(done["preview"]["warnings"]) == {"defaults_not_in_file": 1}
    for thing in (await things_by_name(bob)).values():
        await bob.ok("PATCH", f"/api/things/{thing['id']}", {"price": "20.00"})
    after = {name: _values(thing)["Cost"] for name, thing in (await things_by_name(bob)).items()}
    assert after == {"Same": "20", "Own": "7"}


async def test_links_no_class_may_have_are_left_out(api_database, storage) -> None:
    bob = await member(api_database, "bob")

    def number(ref: str, **more) -> dict:
        return {"id": ref, "name": ref, "type": "number", **more}

    fields = [
        number("f1", follows={"column": "price"}, default="1.50"),
        # A chain, a field of another type, itself, none, a column of another type.
        number("f2", follows={"field": "f1"}),
        {"id": "f3", "name": "f3", "type": "text", "follows": {"field": "f1"}},
        number("f4", follows={"field": "f4"}),
        number("f5", follows={"field": "f99"}),
        number("f6", follows={"column": "vendor"}, default="many"),
        number("f7", follows="price"),
        number("f8", follows={"field": "f7"}),
    ]
    data = own_zip(
        [{"id": "t1", "name": "Pixel", "classes": ["c1"]}],
        classes=[{"id": "c1", "name": "Phone", "fields": fields}],
    )

    done = await import_own(api_database, bob, data)

    assert (done["status"], done["result"]["things"]) == ("done", 1)
    assert warning_counts(done["preview"]["warnings"]) == {"detail_left_out": 7}
    made = {item["name"]: item for item in (await _class(bob, "Phone"))["fields"]}
    assert {name for name, item in made.items() if item["follows"]} == {"f1", "f8"}
    assert {name: item["default"] for name, item in made.items() if item["default"]} == {
        "f1": "1.5"
    }


async def test_a_link_to_a_field_left_out_is_left_out_with_a_word(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    classes = [
        {"id": "c1", "name": "Rig", "fields": [{"id": "f1", "name": "Host", "type": "text"}]},
        {
            "id": "c2",
            "name": "Label",
            "fields": [{"id": "f2", "name": "Printed", "type": "text", "follows": {"field": "f1"}}],
        },
    ]
    things = [
        {"id": "t1", "name": "A", "classes": ["c2"], "values": [{"field": "f2", "text": "a"}]}
    ]

    done = await import_own(
        api_database, bob, own_zip(things, classes=classes), choices={"classes": {"c1": "skip"}}
    )

    assert warning_counts(done["result"]["warnings"]) == {"follows_left_out": 1}
    assert "Label · Printed" in done["result"]["warnings"][0]["message"]
    assert _values((await things_by_name(bob))["A"]) == {"Printed": "a"}


async def test_a_field_sent_to_imported_extras_has_no_default_and_follows_nothing(
    api_database, storage
) -> None:
    """That class is on the Things of several: a default or a link of one of
    its fields would fill it on Things that never had it."""

    alice, bob = await member(api_database, "alice"), await member(api_database, "bob")
    phone = await _phone(alice)
    await alice.thing("Pixel", price="10.00", class_ids=[phone["id"]])
    export = await fetch_export(alice)
    ref = export.class_named("Phone")["id"]

    await import_own(api_database, bob, export.raw, choices={"classes": {ref: "extras"}})

    extras = await _class(bob, "Imported extras")
    assert [(item["default"], item["follows"]) for item in extras["fields"]] == [(None, None)] * 2
    pixel = (await things_by_name(bob))["Pixel"]
    after = await bob.ok("PATCH", f"/api/things/{pixel['id']}", {"price": "20.00"})
    assert _values(after) == {"Phone · Color": "black", "Phone · Cost": "10"}
