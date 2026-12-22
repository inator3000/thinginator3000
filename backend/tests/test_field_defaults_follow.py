"""Values a Thing gets without typing them: defaults, following fields, and the
workspace's default classes for new things.

A class field may have a default: a Thing gets it when the class is applied
to it, into the field only while it is empty. A field may follow another
field (Duplicate field in the class editor) or a built-in field: when the
source's value changes on a Thing, the server writes it into the follower
there, in the Thing's history, until the follower is changed by hand on that
Thing. A workspace may name classes every new Thing (not a place) gets unless
its request names its own.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from app.application.things import auto_names
from tests.databases import database_bundle
from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _value(thing: dict, class_name: str, field_name: str):
    block = next(block for block in thing["applied_classes"] if block["name"] == class_name)
    return next(f for f in block["fields"] if f["name"] == field_name)["value"]


def _spec(field: dict, **changes) -> dict:
    """A field of a class as the editor sends it back (``ClassFieldIn``)."""

    keep = {"id", "name", "type", "unit", "required", "min", "max", "default"}
    spec = {key: value for key, value in field.items() if key in keep}
    if field.get("follows"):
        source = field["follows"]
        spec["follows"] = {"field_id": source["field_id"], "column": source["column"]}
    return {**spec, **changes}


async def _events(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def _changes(alice, thing_id: str) -> list[tuple]:
    """Each history change of a class field: (field, from, to, reason)."""

    return [
        (change["field"], change["from"], change["to"], item["payload"].get("reason"))
        for item in await _events(alice, thing_id)
        if item["event_type"] == "fields_changed"
        for change in item["payload"]["changes"]
    ]


async def _box(alice, **height) -> dict:
    return await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Box",
            "fields": [
                {"name": "Height", "type": "number", "unit": "cm", **height},
                {"name": "Colour", "type": "text", "default": "grey"},
                {"name": "Shop page", "type": "url"},
                {"name": "Lid", "type": "item"},
            ],
        },
    )


async def test_a_class_applied_fills_only_its_empty_fields_with_their_defaults(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice, default=" 2,50 ")
    fields = {field["name"]: field for field in box["fields"]}
    # Stored as the field stores a value: 2,50 is 2.5.
    assert fields["Height"]["default"] == "2.5"
    assert fields["Colour"]["default"] == "grey"
    assert fields["Shop page"]["default"] is None

    made = await alice.thing(
        "Shoe box",
        class_ids=[box["id"]],
        field_values=[{"field_id": fields["Colour"]["id"], "value": "red"}],
    )
    assert _value(made, "Box", "Height") == "2.5"
    assert _value(made, "Box", "Colour") == "red"
    assert _value(made, "Box", "Shop page") is None
    assert ("Height", None, "2.5", "class_applied") in await _changes(alice, made["id"])

    later = await alice.thing("Crate")
    applied = await alice.ok("POST", f"/api/things/{later['id']}/classes", {"class_id": box["id"]})
    assert (_value(applied, "Box", "Height"), _value(applied, "Box", "Colour")) == ("2.5", "grey")

    # Cleared in the same save that applies the class: the save wins.
    cleared = await alice.thing(
        "Bag",
        class_ids=[box["id"]],
        field_values=[{"field_id": fields["Colour"]["id"], "value": None}],
    )
    assert _value(cleared, "Box", "Colour") is None


async def test_a_default_is_a_value_the_field_takes(api_database) -> None:
    alice = await member(api_database, "alice")
    for field, reason in (
        ({"name": "Height", "type": "number", "default": "tall"}, "a number"),
        ({"name": "Page", "type": "url", "default": "not a link"}, "an http"),
    ):
        status, body, _ = await alice.call(
            "POST", "/api/classes", {"name": "Box", "fields": [field]}
        )
        assert status == 422 and body["detail"]["code"] == "class.field_default_invalid", body
        assert body["detail"]["params"]["reason"].startswith(reason)
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {"name": "Box", "fields": [{"name": "Lid", "type": "item", "default": "x"}]},
    )
    assert status == 422, body


async def test_fill_empty_gives_the_default_to_things_that_have_the_class_already(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice)
    height = box["fields"][0]
    empty = await alice.thing("Empty", class_ids=[box["id"]])
    tall = await alice.thing(
        "Tall", class_ids=[box["id"]], field_values=[{"field_id": height["id"], "value": "40"}]
    )

    # A default alone writes into no Thing that has the class already.
    edited = await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {"name": "Box", "fields": [_spec(height, default="10"), *map(_spec, box["fields"][1:])]},
    )
    thing = await alice.ok("GET", f"/api/things/{empty['id']}")
    assert _value(thing, "Box", "Height") is None

    await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {
            "name": "Box",
            "fields": [
                _spec(edited["fields"][0], fill_empty=True),
                *map(_spec, edited["fields"][1:]),
            ],
        },
    )
    thing = await alice.ok("GET", f"/api/things/{empty['id']}")
    assert _value(thing, "Box", "Height") == "10"
    assert ("Height", None, "10", "default") in await _changes(alice, empty["id"])
    thing = await alice.ok("GET", f"/api/things/{tall['id']}")
    assert _value(thing, "Box", "Height") == "40"


async def test_a_duplicate_copies_the_values_and_follows_its_source_until_edited_by_hand(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice)
    height = box["fields"][0]
    low = await alice.thing(
        "Low", class_ids=[box["id"]], field_values=[{"field_id": height["id"], "value": "3"}]
    )
    unknown = await alice.thing("Unknown", class_ids=[box["id"]])

    source = {"field_id": height["id"], "column": None}
    edited = await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {
            "name": "Box",
            "fields": [
                *map(_spec, box["fields"]),
                {
                    "name": "Height outside",
                    "type": "number",
                    "unit": "cm",
                    "follows": source,
                    "copy_values_from": source,
                },
            ],
        },
    )
    copy = edited["fields"][-1]
    assert copy["follows"] == {"field_id": height["id"], "column": None, "name": "Box → Height"}

    thing = await alice.ok("GET", f"/api/things/{low['id']}")
    assert _value(thing, "Box", "Height outside") == "3"
    assert ("Height outside", None, "3", "copied") in await _changes(alice, low["id"])
    thing = await alice.ok("GET", f"/api/things/{unknown['id']}")
    assert _value(thing, "Box", "Height outside") is None

    # The source written: the follower takes it, in the same history entry.
    thing = await alice.ok(
        "PUT",
        f"/api/things/{low['id']}/fields",
        {"values": [{"field_id": height["id"], "value": "4"}]},
    )
    assert _value(thing, "Box", "Height outside") == "4"
    last = (await _events(alice, low["id"]))[0]["payload"]["changes"]
    assert [(c["field"], c["from"], c["to"]) for c in last] == [
        ("Height", "3", "4"),
        ("Height outside", "3", "4"),
    ]

    # Changed by hand, it lives on its own on that Thing; another still follows.
    await alice.ok(
        "PUT",
        f"/api/things/{low['id']}/fields",
        {"values": [{"field_id": copy["id"], "value": "7"}]},
    )
    thing = await alice.ok(
        "PUT",
        f"/api/things/{low['id']}/fields",
        {"values": [{"field_id": height["id"], "value": "8"}]},
    )
    assert (_value(thing, "Box", "Height"), _value(thing, "Box", "Height outside")) == ("8", "7")
    thing = await alice.ok(
        "PATCH",
        f"/api/things/{unknown['id']}",
        {"field_values": [{"field_id": height["id"], "value": "9"}]},
    )
    assert _value(thing, "Box", "Height outside") == "9"

    # A new Thing made with the class: the follower starts with its source's value.
    made = await alice.thing(
        "New", class_ids=[box["id"]], field_values=[{"field_id": height["id"], "value": "5"}]
    )
    assert _value(made, "Box", "Height outside") == "5"


async def test_a_field_follows_a_built_in_field(api_database) -> None:
    alice = await member(api_database, "alice")
    paid = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Bought",
            "fields": [{"name": "Paid", "type": "number", "follows": {"column": "price"}}],
        },
    )
    assert paid["fields"][0]["follows"] == {
        "field_id": None,
        "column": "price",
        "name": "Purchase & warranty → Price",
    }
    thing = await alice.thing("Lamp", price="100", class_ids=[paid["id"]])
    assert _value(thing, "Bought", "Paid") == "100"
    thing = await alice.ok("PATCH", f"/api/things/{thing['id']}", {"price": "120.50"})
    assert _value(thing, "Bought", "Paid") == "120.5"


async def test_a_field_follows_only_a_source_it_can_take(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice)
    height, colour = box["fields"][0], box["fields"][1]
    follower = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Shelf",
            "fields": [
                {"name": "Depth", "type": "number", "follows": {"field_id": height["id"]}},
            ],
        },
    )
    depth = follower["fields"][0]
    wrong = [
        ({"name": "Tone", "type": "number", "follows": {"field_id": colour["id"]}}, "another type"),
        ({"name": "Deep", "type": "number", "follows": {"field_id": depth["id"]}}, "a field that"),
        # Bought on is a date: only a date field follows it.
        ({"name": "Since", "type": "text", "follows": {"column": "purchased_at"}}, "another type"),
        ({"name": "What", "type": "text", "follows": {"column": "nope"}}, "no such"),
        ({"name": "Slot", "type": "item", "follows": {"field_id": height["id"]}}, None),
    ]
    for field, reason in wrong:
        status, body, _ = await alice.call(
            "POST", "/api/classes", {"name": "Odd", "fields": [field]}
        )
        assert status == 422, (field, body)
        if reason:
            assert body["detail"]["code"] == "class.field_source_invalid", body
            assert body["detail"]["params"]["reason"].startswith(reason), body
    # A followed field starts to follow one itself: a chain.
    status, body, _ = await alice.edit_class(
        f"/api/classes/{box['id']}",
        {
            "name": "Box",
            "fields": [
                _spec(height, follows={"field_id": None, "column": "price"}),
                *map(_spec, box["fields"][1:]),
            ],
        },
    )
    assert status == 422 and body["detail"]["code"] == "class.field_source_invalid", body
    # Itself.
    status, body, _ = await alice.edit_class(
        f"/api/classes/{follower['id']}",
        {
            "name": "Shelf",
            "fields": [_spec(depth, follows={"field_id": depth["id"], "column": None})],
        },
    )
    assert status == 422 and body["detail"]["params"]["reason"] == "itself", body
    # Another workspace's field is no such field.
    bob = await member(api_database, "bob")
    status, body, _ = await bob.call(
        "POST",
        "/api/classes",
        {
            "name": "Mine",
            "fields": [{"name": "H", "type": "number", "follows": {"field_id": height["id"]}}],
        },
    )
    assert status == 422 and body["detail"]["params"]["reason"] == "no such field", body


async def test_a_source_removed_leaves_its_followers_on_their_own(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice)
    height = box["fields"][0]
    shelf = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Shelf",
            "fields": [{"name": "Depth", "type": "number", "follows": {"field_id": height["id"]}}],
        },
    )
    thing = await alice.thing(
        "Unit",
        class_ids=[box["id"], shelf["id"]],
        field_values=[{"field_id": height["id"], "value": "30"}],
    )
    assert _value(thing, "Shelf", "Depth") == "30"
    await alice.edit_class_ok(
        f"/api/classes/{box['id']}", {"name": "Box", "fields": list(map(_spec, box["fields"][1:]))}
    )
    shelf = await alice.ok("GET", f"/api/classes/{shelf['id']}")
    assert shelf["fields"][0]["follows"] is None
    thing = await alice.ok("GET", f"/api/things/{thing['id']}")
    assert _value(thing, "Shelf", "Depth") == "30"


async def test_new_things_get_the_workspaces_default_classes(api_database) -> None:
    alice = await member(api_database, "alice")
    home = await personal_id(alice)
    box = await _box(alice, default="10")
    shelf = await alice.ok("POST", "/api/classes", {"name": "Shelf"})
    assert (await alice.ok("GET", "/api/settings"))["default_classes"] == []

    saved = await alice.ok(
        "PUT", f"/api/workspaces/{home}/default-classes", {"class_ids": [shelf["id"], box["id"]]}
    )
    expected = [{"id": shelf["id"], "name": "Shelf"}, {"id": box["id"], "name": "Box"}]
    assert saved["default_classes"] == expected
    assert (await alice.ok("GET", "/api/settings"))["default_classes"] == expected
    assert (await alice.ok("GET", f"/api/workspaces/{home}"))["default_classes"] == expected
    # Another setting saved leaves them as they are.
    await alice.ok("PUT", "/api/settings", {"default_currency": "EUR"})
    assert (await alice.ok("GET", "/api/settings"))["default_classes"] == expected

    made = await alice.thing("Drawer")
    assert [cls["name"] for cls in made["applied_classes"]] == ["Shelf", "Box"]
    assert _value(made, "Box", "Height") == "10"
    named = await alice.thing("Plain", class_ids=[])
    assert named["applied_classes"] == []

    status, body, _ = await alice.call(
        "PUT",
        f"/api/workspaces/{home}/default-classes",
        {"class_ids": ["00000000-0000-7000-8000-000000000000"]},
    )
    assert status == 422 and body["detail"]["code"] == "settings.default_class_not_found"

    # A class deleted leaves the list.
    await alice.ok("DELETE", f"/api/classes/{shelf['id']}", None, detach="true")
    left = (await alice.ok("GET", "/api/settings"))["default_classes"]
    assert left == [{"id": box["id"], "name": "Box"}]


async def test_owners_and_editors_set_the_default_classes_of_their_workspace(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    await joined(alice, carol, space, "viewer")
    status, lab, _ = await call_in(alice, space, "POST", "/api/classes", {"name": "Lab"})
    assert status in (200, 201), lab
    status, home_box, _ = await call_in(
        alice, await personal_id(alice), "POST", "/api/classes", {"name": "Home"}
    )
    assert status in (200, 201), home_box

    path = f"/api/workspaces/{space}/default-classes"
    status, body, _ = await bob.call("PUT", path, {"class_ids": [lab["id"]]})
    assert (status, body["default_classes"]) == (200, [{"id": lab["id"], "name": "Lab"}])
    status, body, _ = await carol.call("PUT", path, {"class_ids": []})
    assert (status, body["detail"]["code"]) == (403, "workspace.editor_required")
    # A class of another workspace (Alice's own) is none of this one's.
    status, body, _ = await alice.call("PUT", path, {"class_ids": [home_box["id"]]})
    assert status == 422 and body["detail"]["code"] == "settings.default_class_not_found"
    dave = await member(api_database, "dave")
    status, _body, _ = await dave.call("PUT", path, {"class_ids": []})
    assert status == 404


async def test_sources_are_checked_against_the_class_as_it_is_saved(api_database) -> None:
    """One save may delete a source, make a loop or a chain, or change a
    followed field's type: each is refused, and nothing is stored."""

    alice = await member(api_database, "alice")
    box = await _box(alice)
    height, colour = box["fields"][0], box["fields"][1]
    path = f"/api/classes/{box['id']}"

    async def refused(fields: list[dict], reason: str) -> None:
        status, body, _ = await alice.edit_class(path, {"name": "Box", "fields": fields})
        assert status == 422, body
        assert body["detail"]["code"] == "class.field_source_invalid", body
        assert body["detail"]["params"]["reason"].startswith(reason), body

    source = {"field_id": height["id"], "column": None}
    copy = {
        "name": "Height (copy)",
        "type": "number",
        "follows": source,
        "copy_values_from": source,
    }
    # Duplicated, then the original deleted before Save.
    await refused([copy, *map(_spec, box["fields"][1:])], "no such field")
    # Two fields that follow each other.
    other = {"field_id": colour["id"], "column": None}
    await refused(
        [
            _spec(height, type="text", unit=None, follows=other),
            _spec(colour, follows={"field_id": height["id"], "column": None}),
            *map(_spec, box["fields"][2:]),
        ],
        "a field that follows another",
    )
    # A chain: Height starts to follow Price while a new field follows Height.
    await refused(
        [
            _spec(height, follows={"field_id": None, "column": "price"}),
            *map(_spec, box["fields"][1:]),
            {"name": "Height again", "type": "number", "follows": source},
        ],
        "a field that follows another",
    )
    unchanged = await alice.ok("GET", path)
    assert [field["name"] for field in unchanged["fields"]] == [f["name"] for f in box["fields"]]
    assert all(field["follows"] is None for field in unchanged["fields"])

    # A field another class follows keeps its type.
    await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Shelf", "fields": [{"name": "Depth", "type": "number", "follows": source}]},
    )
    await refused(
        [_spec(height, type="text", unit=None), *map(_spec, box["fields"][1:])],
        "other fields follow it",
    )

    # What one save makes of its own fields counts: a field that stops
    # following may become a source in the same save, and a copy may start
    # with the values of a field that follows another.
    follower = await alice.edit_class_ok(
        path,
        {
            "name": "Box",
            "fields": [
                *map(_spec, box["fields"]),
                {"name": "Outside", "type": "number", "follows": source},
            ],
        },
    )
    outside = follower["fields"][-1]
    saved = await alice.edit_class_ok(
        path,
        {
            "name": "Box",
            "fields": [
                *map(_spec, follower["fields"]),
                {
                    "name": "Outside (copy)",
                    "type": "number",
                    "follows": source,
                    "copy_values_from": {"field_id": outside["id"], "column": None},
                },
            ],
        },
    )
    assert saved["fields"][-1]["follows"]["field_id"] == height["id"]


async def test_a_follower_the_save_deletes_does_not_hold_its_sources_type(
    api_database,
) -> None:
    """A copy kept holds its source's type; deleting the copy and retyping the
    source in one save is allowed, as the save leaves nothing following it."""

    alice = await member(api_database, "alice")
    crate = await alice.ok(
        "POST", "/api/classes", {"name": "Crate", "fields": [{"name": "Width", "type": "number"}]}
    )
    path = f"/api/classes/{crate['id']}"
    width = crate["fields"][0]
    crate = await alice.edit_class_ok(
        path,
        {
            "name": "Crate",
            "fields": [
                _spec(width),
                {
                    "name": "Width (copy)",
                    "type": "number",
                    "follows": {"field_id": width["id"], "column": None},
                },
            ],
        },
    )
    width, copy = crate["fields"]
    status, body, _ = await alice.edit_class(
        path, {"name": "Crate", "fields": [_spec(width, type="text", unit=None), _spec(copy)]}
    )
    assert status == 422 and body["detail"]["code"] == "class.field_source_invalid", body

    saved = await alice.edit_class_ok(
        path, {"name": "Crate", "fields": [_spec(width, type="text", unit=None)]}
    )
    assert [(f["name"], f["type"]) for f in saved["fields"]] == [("Width", "text")]


async def test_a_built_in_blocks_field_the_save_deletes_is_no_source(api_database) -> None:
    """Details' custom field duplicated, then the original deleted before Save."""

    alice = await member(api_database, "alice")
    path = "/api/classes/builtin/details"
    out = await alice.edit_class_ok(
        path, {"hidden_fields": [], "fields": [{"name": "Firmware", "type": "text"}]}
    )
    firmware = out["custom_fields"][0]["id"]
    status, body, _ = await alice.edit_class(
        path,
        {
            "hidden_fields": [],
            "fields": [
                {
                    "name": "Firmware (copy)",
                    "type": "text",
                    "follows": {"field_id": firmware, "column": None},
                }
            ],
        },
    )
    assert status == 422 and body["detail"]["code"] == "class.field_source_invalid", body
    assert body["detail"]["params"]["reason"] == "no such field", body
    assert [f["name"] for f in (await _builtin_details(alice))["custom_fields"]] == ["Firmware"]


async def _builtin_details(alice) -> dict:
    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]
    return next(item for item in items if item["key"] == "details")


async def _gadget(alice) -> tuple[dict, dict, dict]:
    """A Gadget class with Price and Current price, and its two fields."""

    gadget = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Gadget",
            "fields": [
                {"name": "Price", "type": "number"},
                {"name": "Current price", "type": "number"},
                {"name": "Shop", "type": "text"},
            ],
        },
    )
    price, current = gadget["fields"][0], gadget["fields"][1]
    return gadget, price, current


async def _priced(alice, gadget: dict, name: str, price: str | None, current: str | None) -> dict:
    values = [
        {"field_id": field["id"], "value": value}
        for field, value in zip(gadget["fields"][:2], (price, current), strict=True)
        if value is not None
    ]
    return await alice.thing(name, class_ids=[gadget["id"]], field_values=values)


async def _prices(alice, thing: dict) -> tuple:
    got = await alice.ok("GET", f"/api/things/{thing['id']}")
    return (_value(got, "Gadget", "Price"), _value(got, "Gadget", "Current price"))


async def test_an_existing_field_copies_values_only_into_the_things_that_leave_it_empty(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    gadget, price, current = await _gadget(alice)
    empty = await _priced(alice, gadget, "Empty", "100", None)
    own = await _priced(alice, gadget, "Own", "120", "110")
    nothing = await _priced(alice, gadget, "Nothing", None, None)

    saved = await alice.edit_class_ok(
        f"/api/classes/{gadget['id']}",
        {
            "name": "Gadget",
            "fields": [
                _spec(price),
                _spec(current, copy_values_from={"field_id": price["id"], "column": None}),
                _spec(gadget["fields"][2]),
            ],
        },
    )
    # A copy, once: the field follows nothing.
    assert saved["fields"][1]["follows"] is None

    assert await _prices(alice, empty) == ("100", "100")
    assert ("Current price", None, "100", "copied") in await _changes(alice, empty["id"])
    # A value of its own stays, with nothing in its history.
    assert await _prices(alice, own) == ("120", "110")
    assert [c for c in await _changes(alice, own["id"]) if c[3] == "copied"] == []
    assert await _prices(alice, nothing) == (None, None)

    # Once: a later write of the source is not copied.
    await alice.ok(
        "PUT",
        f"/api/things/{empty['id']}/fields",
        {"values": [{"field_id": price["id"], "value": "105"}]},
    )
    assert await _prices(alice, empty) == ("105", "100")


async def test_an_existing_field_follows_where_it_is_empty_or_holds_the_old_value(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    gadget, price, current = await _gadget(alice)
    empty = await _priced(alice, gadget, "Empty", "100", None)
    own = await _priced(alice, gadget, "Own", "120", "110")
    same = await _priced(alice, gadget, "Same", "90", "90")
    nothing = await _priced(alice, gadget, "Nothing", None, None)

    source = {"field_id": price["id"], "column": None}
    await alice.edit_class_ok(
        f"/api/classes/{gadget['id']}",
        {
            "name": "Gadget",
            "fields": [
                _spec(price),
                _spec(current, copy_values_from=source, follows=source),
                _spec(gadget["fields"][2]),
            ],
        },
    )
    assert await _prices(alice, empty) == ("100", "100")

    async def write(thing: dict, value: str) -> tuple:
        await alice.ok(
            "PUT",
            f"/api/things/{thing['id']}/fields",
            {"values": [{"field_id": price["id"], "value": value}]},
        )
        return await _prices(alice, thing)

    # Copied (it held the old value), the same value, and empty: they follow.
    assert await write(empty, "105") == ("105", "105")
    assert await write(same, "95") == ("95", "95")
    assert await write(nothing, "50") == ("50", "50")
    # A value of its own is not overwritten, now or later.
    assert await write(own, "125") == ("125", "110")
    assert await write(own, "130") == ("130", "110")
    # Changed by hand where it followed: from then on it is that Thing's own.
    await alice.ok(
        "PUT",
        f"/api/things/{same['id']}/fields",
        {"values": [{"field_id": current["id"], "value": "80"}]},
    )
    assert await write(same, "99") == ("99", "80")


# Copy or follow offers the fields of every class. A copy
# from another class's field fills only the Things that have that class too;
# the save used to refuse it ("a field of another class").
async def test_an_existing_field_copies_values_from_a_field_of_another_class(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    gadget, price, current = await _gadget(alice)
    box = await _box(alice)
    height = box["fields"][0]
    both = await alice.thing(
        "Both",
        class_ids=[gadget["id"], box["id"]],
        field_values=[{"field_id": height["id"], "value": "30"}],
    )
    own = await alice.thing(
        "Own",
        class_ids=[gadget["id"], box["id"]],
        field_values=[
            {"field_id": height["id"], "value": "40"},
            {"field_id": current["id"], "value": "7"},
        ],
    )
    gadget_only = await _priced(alice, gadget, "Gadget only", "100", None)

    await alice.edit_class_ok(
        f"/api/classes/{gadget['id']}",
        {
            "name": "Gadget",
            "fields": [
                _spec(price),
                _spec(current, copy_values_from={"field_id": height["id"], "column": None}),
                _spec(gadget["fields"][2]),
            ],
        },
    )

    assert await _prices(alice, both) == (None, "30")
    assert ("Current price", None, "30", "copied") in await _changes(alice, both["id"])
    # A value of its own stays; a Thing without Box gets nothing from it.
    assert await _prices(alice, own) == (None, "7")
    assert await _prices(alice, gadget_only) == ("100", None)
    assert [c for c in await _changes(alice, gadget_only["id"]) if c[3] == "copied"] == []


async def test_an_existing_field_takes_only_a_source_it_can(api_database) -> None:
    """Of its type, not itself, of its workspace, no loop."""

    alice = await member(api_database, "alice")
    gadget, price, current = await _gadget(alice)
    shop = gadget["fields"][2]
    box = await _box(alice)
    path = f"/api/classes/{gadget['id']}"

    async def refused(fields: list[dict], reason: str) -> None:
        status, body, _ = await alice.edit_class(path, {"name": "Gadget", "fields": fields})
        assert status == 422, body
        assert body["detail"]["code"] == "class.field_source_invalid", body
        assert body["detail"]["params"]["reason"].startswith(reason), body

    def source(field: dict) -> dict:
        return {"field_id": field["id"], "column": None}

    await refused(
        [_spec(price), _spec(current, copy_values_from=source(shop)), _spec(shop)], "another type"
    )
    await refused(
        [_spec(price), _spec(current, copy_values_from=source(current)), _spec(shop)], "itself"
    )
    # Another class's field is a source of its own type only.
    await refused(
        [_spec(price), _spec(current, copy_values_from=source(box["fields"][1])), _spec(shop)],
        "another type",
    )
    # A loop: each follows the other.
    await refused(
        [
            _spec(price, follows=source(current)),
            _spec(current, follows=source(price)),
            _spec(shop),
        ],
        "a field that follows another",
    )
    bob = await member(api_database, "bob")
    _, bob_price, _ = await _gadget(bob)
    await refused(
        [_spec(price), _spec(current, copy_values_from=source(bob_price)), _spec(shop)],
        "no such field",
    )
    # Nothing was stored.
    unchanged = await alice.ok("GET", path)
    assert [field.get("follows") for field in unchanged["fields"]] == [None, None, None]


# "A field of any class" includes the built-in classes'
# custom fields. A class's field copies and follows Details' Firmware, and
# Details' own custom field copies and follows a class's field: one is a
# ClassField like the other.
async def test_a_class_and_a_built_in_block_copy_and_follow_each_others_fields(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    details = "/api/classes/builtin/details"
    out = await alice.edit_class_ok(
        details,
        {
            "hidden_fields": [],
            "fields": [{"name": "Firmware", "type": "text"}, {"name": "Batch", "type": "text"}],
        },
    )
    firmware, batch = out["custom_fields"]
    gadget, _, _ = await _gadget(alice)
    shop = gadget["fields"][2]
    tool = await alice.thing(
        "Tool",
        class_ids=[gadget["id"]],
        details_shown=True,
        field_values=[
            {"field_id": firmware["id"], "value": "1.0"},
            {"field_id": shop["id"], "value": "Hardware store"},
        ],
    )

    def builtin_value(thing: dict, name: str):
        return next(f["value"] for f in thing["builtin_fields"]["details"] if f["name"] == name)

    # A class's field takes Details' custom field.
    box = await _box(alice)
    colour = box["fields"][1]
    await alice.edit_class_ok(
        f"/api/classes/{box['id']}",
        {
            "name": "Box",
            "fields": [
                _spec(box["fields"][0]),
                _spec(
                    colour,
                    copy_values_from={"field_id": firmware["id"], "column": None},
                    follows={"field_id": firmware["id"], "column": None},
                ),
                _spec(box["fields"][2]),
                _spec(box["fields"][3]),
            ],
        },
    )
    crate = await alice.thing(
        "Crate",
        class_ids=[box["id"]],
        details_shown=True,
        field_values=[{"field_id": firmware["id"], "value": "1.0"}],
    )
    assert _value(crate, "Box", "Colour") == "1.0"
    await alice.ok(
        "PATCH",
        f"/api/things/{crate['id']}",
        {"field_values": [{"field_id": firmware["id"], "value": "2.0"}]},
    )
    assert _value(await alice.ok("GET", f"/api/things/{crate['id']}"), "Box", "Colour") == "2.0"

    # Details' custom field takes a class's field.
    saved = await alice.edit_class_ok(
        details,
        {
            "hidden_fields": [],
            "fields": [
                {"id": firmware["id"], "name": "Firmware", "type": "text"},
                {
                    "id": batch["id"],
                    "name": "Batch",
                    "type": "text",
                    "copy_values_from": {"field_id": shop["id"], "column": None},
                    "follows": {"field_id": shop["id"], "column": None},
                },
            ],
        },
    )
    assert saved["custom_fields"][1]["follows"]["name"] == "Gadget → Shop"
    assert builtin_value(await alice.ok("GET", f"/api/things/{tool['id']}"), "Batch") == (
        "Hardware store"
    )
    await alice.ok(
        "PATCH",
        f"/api/things/{tool['id']}",
        {"field_values": [{"field_id": shop["id"], "value": "Online"}]},
    )
    assert builtin_value(await alice.ok("GET", f"/api/things/{tool['id']}"), "Batch") == "Online"


def _field(thing: dict, class_name: str, field_name: str) -> dict:
    block = next(block for block in thing["applied_classes"] if block["name"] == class_name)
    return next(f for f in block["fields"] if f["name"] == field_name)


async def test_a_thing_says_which_fields_follow_and_which_it_changed_by_hand(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    box = await _box(alice)
    height = box["fields"][0]
    shelf = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Shelf",
            "fields": [
                {"name": "Depth", "type": "number", "follows": {"field_id": height["id"]}},
                {"name": "Paid", "type": "number", "follows": {"column": "price"}},
            ],
        },
    )
    details = await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [{"name": "Batch", "type": "number", "follows": {"field_id": height["id"]}}],
        },
    )
    (batch,) = details["custom_fields"]
    values = [{"field_id": height["id"], "value": "30"}]
    unit = await alice.thing(
        "Unit",
        price="10",
        details_shown=True,
        class_ids=[box["id"], shelf["id"]],
        field_values=values,
    )
    other = await alice.thing("Other", class_ids=[box["id"], shelf["id"]], field_values=values)

    def state(field: dict) -> tuple:
        return (field["follows"] and field["follows"]["name"], field["unfollowed"])

    depth = _field(unit, "Shelf", "Depth")
    assert state(depth) == ("Box → Height", False)
    assert state(_field(unit, "Shelf", "Paid")) == ("Purchase & warranty → Price", False)
    assert state(_field(unit, "Box", "Height")) == (None, False)
    (batch_out,) = unit["builtin_fields"]["details"]
    assert state(batch_out) == ("Box → Height", False)

    # Changed by hand on Unit: it no longer follows there, and still does on Other.
    unit = await alice.ok(
        "PATCH",
        f"/api/things/{unit['id']}",
        {
            "field_values": [
                {"field_id": depth["id"], "value": "45"},
                {"field_id": batch["id"], "value": "7"},
            ]
        },
    )
    assert state(_field(unit, "Shelf", "Depth")) == ("Box → Height", True)
    assert state(unit["builtin_fields"]["details"][0]) == ("Box → Height", True)
    assert state(_field(unit, "Shelf", "Paid")) == ("Purchase & warranty → Price", False)
    other = await alice.ok("GET", f"/api/things/{other['id']}")
    assert state(_field(other, "Shelf", "Depth")) == ("Box → Height", False)

    # The class stops following: the field follows nothing, changed by hand or not.
    await alice.edit_class_ok(
        f"/api/classes/{shelf['id']}",
        {"name": "Shelf", "fields": [_spec(f, follows=None) for f in shelf["fields"]]},
    )
    unit = await alice.ok("GET", f"/api/things/{unit['id']}")
    assert state(_field(unit, "Shelf", "Depth")) == (None, False)


async def test_a_follower_takes_its_sources_default_whatever_the_order_of_fields_and_classes(
    api_database,
) -> None:
    """A class applied gives a follower the default its source was just given,
    whether the follower comes before the source in its class, or its class
    before the source's (as the Thing form shows it before Save)."""

    alice = await member(api_database, "alice")
    cpu = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "CPU", "fields": [{"name": "Cores", "type": "number", "default": "4"}]},
    )
    cores = cpu["fields"][0]
    # Threads listed above the Cores it follows.
    cpu = await alice.edit_class_ok(
        f"/api/classes/{cpu['id']}",
        {
            "name": "CPU",
            "fields": [
                {"name": "Threads", "type": "number", "follows": {"field_id": cores["id"]}},
                _spec(cores),
            ],
        },
    )
    board = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Board",
            "fields": [
                {"name": "CPU cores", "type": "number", "follows": {"field_id": cores["id"]}}
            ],
        },
    )

    made = await alice.thing("Ryzen", class_ids=[cpu["id"]])
    assert (_value(made, "CPU", "Cores"), _value(made, "CPU", "Threads")) == ("4", "4")

    for order in ([cpu["id"], board["id"]], [board["id"], cpu["id"]]):
        made = await alice.thing("PC", class_ids=order)
        assert _value(made, "Board", "CPU cores") == "4", order

    # Added to a Thing in one save, the board's class first.
    plain = await alice.thing("Box")
    edited = await alice.ok(
        "PATCH", f"/api/things/{plain['id']}", {"add_class_ids": [board["id"], cpu["id"]]}
    )
    assert _value(edited, "Board", "CPU cores") == "4"
    assert _value(edited, "CPU", "Threads") == "4"


async def test_a_follower_the_thing_carries_already_takes_the_default_its_source_is_given(
    api_database,
) -> None:
    """A source starting to apply with its default (its class applied, its
    block shown) passes it on to the followers the Thing has already, another
    class's or a built-in block's, as any change of the source does."""

    alice = await member(api_database, "alice")
    cpu = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "CPU", "fields": [{"name": "Cores", "type": "number", "default": "4"}]},
    )
    cores = cpu["fields"][0]
    board = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Board",
            "fields": [
                {"name": "CPU cores", "type": "number", "follows": {"field_id": cores["id"]}}
            ],
        },
    )
    details = await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {
            "hidden_fields": [],
            "fields": [
                {"name": "Batch", "type": "number", "follows": {"field_id": cores["id"]}},
                {"name": "Firmware", "type": "text", "default": "1.0"},
            ],
        },
    )
    firmware = details["custom_fields"][1]

    def batch(thing: dict):
        return next(f["value"] for f in thing["builtin_fields"]["details"] if f["name"] == "Batch")

    # The board's class applied in an earlier save, the CPU's added later.
    pc = await alice.thing("PC", class_ids=[board["id"]])
    assert _value(pc, "Board", "CPU cores") is None
    pc = await alice.ok("PATCH", f"/api/things/{pc['id']}", {"add_class_ids": [cpu["id"]]})
    assert _value(pc, "Board", "CPU cores") == "4"
    other = await alice.thing("Other PC", class_ids=[board["id"]])
    await alice.ok("POST", f"/api/things/{other['id']}/classes", {"class_id": cpu["id"]})
    other = await alice.ok("GET", f"/api/things/{other['id']}")
    assert _value(other, "Board", "CPU cores") == "4"

    # Details' follower, shown in the same save as the CPU class, or before it.
    made = await alice.thing("Ryzen", class_ids=[cpu["id"]], details_shown=True)
    assert batch(made) == "4"
    shown = await alice.thing("Shown", details_shown=True)
    shown = await alice.ok("PATCH", f"/api/things/{shown['id']}", {"add_class_ids": [cpu["id"]]})
    assert batch(shown) == "4"

    # A block's source shown after the class whose field follows it.
    await alice.edit_class_ok(
        f"/api/classes/{board['id']}",
        {
            "name": "Board",
            "fields": [
                _spec(board["fields"][0]),
                {"name": "BIOS", "type": "text", "follows": {"field_id": firmware["id"]}},
            ],
        },
    )
    plain = await alice.thing("Plain", class_ids=[board["id"]], details_shown=False)
    assert _value(plain, "Board", "BIOS") is None
    plain = await alice.ok("PATCH", f"/api/things/{plain['id']}", {"details_shown": True})
    assert _value(plain, "Board", "BIOS") == "1.0"


async def test_a_bulk_edit_revealing_a_block_passes_its_defaults_on_as_a_single_edit_does(
    api_database,
) -> None:
    """A bulk edit that shows Purchase & warranty (a price written) fills its
    custom fields as a single edit does: sources first, and a source filled
    with its default passes it on to followers in the block and outside it."""

    alice = await member(api_database, "alice")
    purchase = await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {
            "hidden_fields": [],
            "fields": [{"name": "Warranty", "type": "number", "default": "2"}],
        },
    )
    (warranty,) = purchase["custom_fields"]
    await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {
            "hidden_fields": [],
            "fields": [
                {
                    "name": "Ext",
                    "type": "number",
                    "default": "5",
                    "follows": {"field_id": warranty["id"]},
                },
                {"id": warranty["id"], "name": "Warranty", "type": "number", "default": "2"},
            ],
        },
    )
    care = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Care",
            "fields": [
                {"name": "Years", "type": "number", "follows": {"field_id": warranty["id"]}}
            ],
        },
    )

    def purchase_value(thing: dict, name: str):
        return next(f["value"] for f in thing["builtin_fields"]["purchase"] if f["name"] == name)

    single = await alice.thing("Single", class_ids=[care["id"]], purchase_shown=False)
    bulk = await alice.thing("Bulk", class_ids=[care["id"]], purchase_shown=False)
    assert _value(bulk, "Care", "Years") is None
    single = await alice.ok(
        "PATCH",
        f"/api/things/{single['id']}",
        {"purchase_shown": True, "price": "30.00", "currency": "EUR"},
    )
    await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [bulk["id"]], "edit": {"set": {"price": "30.00", "currency": "EUR"}}},
    )
    bulk = await alice.ok("GET", f"/api/things/{bulk['id']}")
    for thing in (single, bulk):
        assert purchase_value(thing, "Warranty") == "2", thing["name"]
        assert purchase_value(thing, "Ext") == "2", thing["name"]
        assert _value(thing, "Care", "Years") == "2", thing["name"]
        # The history tells it the same way: one fill by the shown block.
        assert sorted(await _changes(alice, thing["id"]), key=repr) == [
            ("Ext", None, "2", "builtin_added"),
            ("Warranty", None, "2", "builtin_added"),
            ("Years", None, "2", "builtin_added"),
        ], thing["name"]


async def test_a_bulk_edit_that_shows_a_block_keeps_a_value_typed_into_it(api_database) -> None:
    """Typing a field of the block the same bulk edit shows wins over its
    default, and its followers take the typed value. The history lists the
    block's defaults, then the typed value and what follows it in the
    edit's own entry. A follower outside the block that had nothing shows
    only the typed value there (a single edit lists it under the block's
    defaults first): the bulk account is the shorter one."""

    alice = await member(api_database, "alice")
    purchase = await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {
            "hidden_fields": [],
            "fields": [{"name": "Warranty", "type": "number", "default": "2"}],
        },
    )
    (warranty,) = purchase["custom_fields"]
    await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {
            "hidden_fields": [],
            "fields": [
                {"id": warranty["id"], "name": "Warranty", "type": "number", "default": "2"},
                {"name": "Ext", "type": "number", "follows": {"field_id": warranty["id"]}},
            ],
        },
    )
    care = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Care",
            "fields": [
                {"name": "Years", "type": "number", "follows": {"field_id": warranty["id"]}}
            ],
        },
    )
    thing = await alice.thing("Bulk", class_ids=[care["id"]], purchase_shown=False)
    await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {
            "ids": [thing["id"]],
            "edit": {
                "set": {"price": "30.00", "currency": "EUR"},
                "field_values": [{"field_id": warranty["id"], "value": "7"}],
            },
        },
    )
    thing = await alice.ok("GET", f"/api/things/{thing['id']}")
    values = {f["name"]: f["value"] for f in thing["builtin_fields"]["purchase"]}
    assert (values["Warranty"], values["Ext"], _value(thing, "Care", "Years")) == ("7", "7", "7")
    assert sorted(await _changes(alice, thing["id"]), key=repr) == [
        ("Ext", "2", "7", None),
        ("Ext", None, "2", "builtin_added"),
        ("Warranty", "2", "7", None),
        ("Warranty", None, "2", "builtin_added"),
        ("Years", None, "7", None),
    ]


async def test_a_default_or_a_copy_given_to_a_field_reaches_what_follows_it(api_database) -> None:
    """The class editor's "default into the empty ones" and "Copy values now"
    change the field on every Thing that leaves it empty: what follows it
    there changes too, but a value set by hand stays."""

    alice = await member(api_database, "alice")
    source = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Source",
            "fields": [{"name": "Size", "type": "text"}, {"name": "Maker", "type": "text"}],
        },
    )
    size, maker = (field["id"] for field in source["fields"])
    follower = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Follower",
            "name_template": "{Copy} {Brand}",
            "fields": [
                {"name": "Copy", "type": "text", "follows": {"field_id": size}},
                {"name": "Brand", "type": "text", "follows": {"field_id": maker}},
            ],
        },
    )
    copy = follower["fields"][0]["id"]
    both = [follower["id"], source["id"]]
    plain = await alice.thing(None, class_ids=both, manufacturer="Asus")
    by_hand = await alice.thing(
        "By hand", class_ids=both, field_values=[{"field_id": copy, "value": "mine"}]
    )

    await alice.edit_class_ok(
        f"/api/classes/{source['id']}",
        {
            "name": "Source",
            "fields": [
                {**_spec(source["fields"][0]), "default": "M", "fill_empty": True},
                {**_spec(source["fields"][1]), "copy_values_from": {"column": "manufacturer"}},
            ],
        },
    )

    now = await alice.ok("GET", f"/api/things/{plain['id']}")
    assert (_value(now, "Source", "Size"), _value(now, "Follower", "Copy")) == ("M", "M")
    assert (_value(now, "Source", "Maker"), _value(now, "Follower", "Brand")) == ("Asus", "Asus")
    changes = await _changes(alice, plain["id"])
    assert ("Copy", None, "M", "default") in changes
    assert ("Brand", None, "Asus", "copied") in changes
    kept = await alice.ok("GET", f"/api/things/{by_hand['id']}")
    assert (_value(kept, "Source", "Size"), _value(kept, "Follower", "Copy")) == ("M", "mine")
    # Named by its followers, it is renamed in the background.
    while await auto_names.refresh_stale(api_database.session_factory):
        pass
    assert (await alice.ok("GET", f"/api/things/{plain['id']}"))["name"] == "M Asus"


async def test_an_archived_value_put_back_by_hand_reaches_what_follows_its_field(
    api_database,
) -> None:
    alice = await member(api_database, "alice")

    async def made(name: str, field: dict) -> dict:
        return await alice.ok("POST", "/api/classes", {"name": name, "fields": [field]})

    old = await made("Old", {"name": "Size", "type": "text"})
    new = await made("New", {"name": "Size", "type": "text"})
    follower = await made(
        "Follower",
        {"name": "Copy", "type": "text", "follows": {"field_id": new["fields"][0]["id"]}},
    )
    box = await alice.thing(
        "Box",
        class_ids=[old["id"], new["id"], follower["id"]],
        field_values=[{"field_id": old["fields"][0]["id"], "value": "XL"}],
    )
    path = f"/api/things/{box['id']}"
    await alice.ok("DELETE", f"{path}/classes/{old['id']}")
    [archived] = (await alice.ok("GET", path))["archived_values"]

    now = await alice.ok("POST", f"{path}/archived-values/{archived['id']}/restore")

    assert (_value(now, "New", "Size"), _value(now, "Follower", "Copy")) == ("XL", "XL")
    assert ("Copy", None, "XL", None) in await _changes(alice, box["id"])


@pytest.mark.parametrize("how", ["button", "save"])
async def test_a_block_switched_off_clears_what_follows_its_fields(api_database, how) -> None:
    """Purchase & warranty taken off a Thing clears its price and the block's
    own fields: what follows them is cleared as when the price itself is."""

    alice = await member(api_database, "alice")
    block = await alice.edit_class_ok(
        "/api/classes/builtin/purchase",
        {"hidden_fields": [], "fields": [{"name": "Order", "type": "text"}]},
    )
    order = block["custom_fields"][0]["id"]
    asset = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "fields": [
                {"name": "Cost", "type": "number", "follows": {"column": "price"}},
                {"name": "Ref", "type": "text", "follows": {"field_id": order}},
            ],
        },
    )
    drill = await alice.thing(
        "Drill",
        class_ids=[asset["id"]],
        price="5.00",
        currency="EUR",
        field_values=[{"field_id": order, "value": "A-1"}],
    )
    assert (_value(drill, "Asset", "Cost"), _value(drill, "Asset", "Ref")) == ("5", "A-1")

    path = f"/api/things/{drill['id']}"
    if how == "button":
        now = await alice.ok("DELETE", f"{path}/builtin/purchase")
    else:
        now = await alice.ok("PATCH", path, {"purchase_shown": False})

    assert (_value(now, "Asset", "Cost"), _value(now, "Asset", "Ref")) == (None, None)


@pytest.mark.parametrize("how", ["duplicate", "split"])
async def test_a_value_changed_by_hand_is_one_on_the_copy_too(api_database, how) -> None:
    alice = await member(api_database, "alice")
    asset = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "fields": [{"name": "Cost", "type": "number", "follows": {"column": "price"}}],
        },
    )
    drill = await alice.thing(
        "Drill",
        class_ids=[asset["id"]],
        quantity=3,
        price="5.00",
        currency="EUR",
        field_values=[{"field_id": asset["fields"][0]["id"], "value": "7"}],
    )
    path = f"/api/things/{drill['id']}"
    if how == "duplicate":
        copy = await alice.ok("POST", f"{path}/duplicate")
    else:
        copy = await alice.ok("POST", f"{path}/move", {"parent_id": None, "quantity": 1})

    now = await alice.ok("PATCH", f"/api/things/{copy['id']}", {"price": "9.00"})

    assert _value(now, "Asset", "Cost") == "7"


async def test_a_class_made_while_its_source_changes_type_never_follows_another_type_on_postgresql(
    postgres_schema_database: str,
) -> None:
    """A new class's text field follows a field that another save makes a number
    at the same moment: one of the two is refused, whichever comes second."""

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for n in range(6):
            source = await alice.ok(
                "POST",
                "/api/classes",
                {"name": f"Source {n}", "fields": [{"name": "Size", "type": "text"}]},
            )
            [size] = source["fields"]
            answers = await asyncio.gather(
                alice.call(
                    "POST",
                    "/api/classes",
                    {
                        "name": f"Follower {n}",
                        "fields": [
                            {"name": "Copy", "type": "text", "follows": {"field_id": size["id"]}}
                        ],
                    },
                ),
                alice.call(
                    "PUT",
                    f"/api/classes/{source['id']}",
                    {
                        "name": f"Source {n}",
                        "updated_at": source["updated_at"],
                        "fields": [{"id": size["id"], "name": "Size", "type": "number"}],
                    },
                ),
            )
            statuses = [status for status, _body, _cookies in answers]
            assert sum(status < 300 for status in statuses) == 1, statuses
            assert max(statuses) < 500, statuses
