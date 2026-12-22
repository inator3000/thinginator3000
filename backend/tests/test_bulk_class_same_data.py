"""A class given to Things picked one by one (``things:bulk``) and to the same
Things by "Select all" (``things:bulk-search``) leaves the same data: values,
names, classes and History. Two copies of one household, one for each way.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import json

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _classes(alice) -> dict[str, dict]:
    """Cable extends Part: defaults, a number, a choice, fields that follow a
    built-in one, one of its own class, one of its parent's; Label, on some of
    the Things already, follows a field of Cable."""

    async def made(name: str, fields: list[dict], **more) -> dict:
        return await alice.ok("POST", "/api/classes", {"name": name, "fields": fields, **more})

    part = await made(
        "Part",
        [
            {"name": "Origin", "type": "text", "default": "EU"},
            {"name": "Weight", "type": "number", "unit": "kg"},
        ],
    )
    length = {"name": "Length", "type": "text", "default": "2m"}
    cable = await made(
        "Cable",
        [
            length,
            {"name": "Cost", "type": "number", "follows": {"column": "price"}},
            {"name": "Shop", "type": "text", "follows": {"column": "vendor"}},
            {"name": "Pins", "type": "number", "default": "2.50", "required": True},
            {
                "name": "Colour",
                "type": "choice",
                "options": ["Black", "White"],
                "default": "White",
            },
            {
                "name": "Made in",
                "type": "text",
                "default": "?",
                "follows": {"field_id": part["fields"][0]["id"]},
            },
            {"name": "End", "type": "item"},
        ],
        parent_id=part["id"],
        name_template="{class} {Length} {Colour}",
    )
    label = await made(
        "Label",
        [
            {
                "name": "Printed",
                "type": "text",
                "follows": {"field_id": cable["fields"][0]["id"]},
            },
            {"name": "Note", "type": "text", "default": "n"},
        ],
    )
    return {"Part": part, "Cable": cable, "Label": label}


async def _household(alice, classes: dict[str, dict], tag: str) -> list[dict]:
    length = classes["Cable"]["fields"][0]["id"]
    printed = classes["Label"]["fields"][0]["id"]
    label, cable, part = (classes[name]["id"] for name in ("Label", "Cable", "Part"))
    things = [
        # Nobody named it: its class names it.
        await alice.thing(None, tags=[tag], class_ids=[]),
        await alice.thing(
            None, tags=[tag], class_ids=[], price="5.00", currency="EUR", vendor="Ali"
        ),
        await alice.thing("Named", tags=[tag], class_ids=[], price="7.50", currency="EUR"),
        # Another class of its first: that one names it, and its field follows Length.
        await alice.thing(None, tags=[tag], class_ids=[label]),
        # A value of its own in the follower stays.
        await alice.thing(
            None,
            tags=[tag],
            class_ids=[label],
            field_values=[{"field_id": printed, "value": "by hand"}],
        ),
        # The parent already, given to it.
        await alice.thing(None, tags=[tag], class_ids=[part]),
        # The class already, with a value of its own.
        await alice.thing(
            None,
            tags=[tag],
            class_ids=[cable],
            field_values=[{"field_id": length, "value": "9m"}],
        ),
        await alice.thing("No purchase", tags=[tag], class_ids=[], purchase_shown=False),
    ]
    # The class before, taken off: its value waits in the archive, and what
    # follows it was given to the Thing since.
    again = await alice.thing(
        None, tags=[tag], class_ids=[cable], field_values=[{"field_id": length, "value": "5m"}]
    )
    await alice.ok("DELETE", f"/api/things/{again['id']}/classes/{cable}")
    await alice.ok("POST", f"/api/things/{again['id']}/classes", {"class_id": label})
    return [*things, again]


async def _data(alice, thing: dict) -> dict:
    now = await alice.ok("GET", f"/api/things/{thing['id']}")
    events = (await alice.ok("GET", f"/api/things/{thing['id']}/events"))["items"]

    def plain(payload: dict) -> dict:
        # The two copies' own numbers and labels aside.
        return {key: value for key, value in payload.items() if key not in ("asset_id", "tags")}

    return {
        "name": now["name"],
        "classes": [
            (
                cls["name"],
                [
                    (field["name"], field["value"], field.get("unfollowed"))
                    for field in cls["fields"]
                ],
            )
            for cls in now["applied_classes"]
        ],
        "missing": now["missing_required"],
        "archived": [(row["field_name"], row["value"]) for row in now["archived_values"]],
        "history": sorted(
            (entry["event_type"], json.dumps(plain(entry["payload"]), sort_keys=True))
            for entry in events
            if entry["event_type"] != "created"
        ),
    }


async def test_a_class_given_by_select_all_leaves_what_picking_things_one_by_one_does(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    classes = await _classes(alice)
    cable = classes["Cable"]["id"]
    picked = await _household(alice, classes, "picked")
    found = await _household(alice, classes, "found")

    one_by_one = await alice.ok(
        "POST",
        "/api/things:bulk",
        {"action": "class", "ids": [thing["id"] for thing in picked], "class_id": cable},
    )
    assert not one_by_one["failed"], one_by_one
    by_search = await alice.ok(
        "POST",
        "/api/things:bulk-search",
        {
            "action": "class",
            "search": {"q": "tag:found"},
            "count": len(found),
            "class_id": cable,
        },
    )
    assert (by_search["done"], by_search["unchanged"]) == (len(found) - 1, 1)

    for one, other in zip(picked, found, strict=True):
        assert await _data(alice, other) == await _data(alice, one)

    # And that is the class filled in, not two Things left alike and empty.
    second = await _data(alice, found[1])
    assert second["name"] == "Cable 2m White"
    [fields] = [fields for name, fields in second["classes"] if name == "Cable"]
    assert {name: value for name, value, _unfollowed in fields} == {
        "Origin": "EU",
        "Weight": None,
        "Length": "2m",
        "Cost": "5",
        "Shop": "Ali",
        "Pins": "2.5",
        "Colour": "White",
        "Made in": "EU",
        "End": None,
    }
    assert second["missing"] == []
    # A value back from the archive reaches what follows its field too.
    last = await _data(alice, found[-1])
    printed = {name: fields for name, fields in last["classes"]}["Label"][0]
    assert printed == ("Printed", "5m", False)
