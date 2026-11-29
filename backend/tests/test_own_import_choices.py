"""What a Thinginator export's classes and fields become, as the start chose.

The preview lists every class and field the import would add, with what it
carries; the start says for each: add, skip, or send it to one class of its
own, Imported extras. Hand-made archives into a workspace that has a class of
the same name with other fields.
"""

from __future__ import annotations

import pytest

from tests.export_support import import_own, own_zip, things_by_name, upload_own
from tests.homebox_support import run_queued_import
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

CLASSES = [
    {
        "id": "c-server",
        "name": "server",
        "fields": [
            {"id": "f-host", "name": "Hostname", "type": "text"},
            # Bob's Server has RAM in GB, a number: this one cannot be added.
            {"id": "f-ram", "name": "RAM", "type": "text"},
            {"id": "f-rack", "name": "Rack unit", "type": "text"},
        ],
    },
    {
        "id": "c-cable",
        "name": "Cable",
        "fields": [{"id": "f-length", "name": "Length", "type": "number", "unit": "m"}],
    },
    {
        "id": "c-patch",
        "name": "Patch panel",
        "fields": [
            {"id": "f-ports", "name": "Ports", "type": "item", "accepts": ["c-cable", "c-server"]}
        ],
    },
]
BUILTIN = {
    "details": {"fields": [{"id": "f-firmware", "name": "Firmware", "type": "text"}]},
}
THINGS = [
    {
        "id": "t1",
        "name": "eva-01",
        "classes": ["c-server"],
        "values": [
            {"field": "f-host", "text": "eva-01"},
            {"field": "f-ram", "text": "64 GB"},
            {"field": "f-rack", "text": "U3"},
            {"field": "f-firmware", "text": "2.10"},
        ],
    },
    {
        "id": "t2",
        "name": "eva-02",
        "classes": ["c-server"],
        "values": [{"field": "f-host", "text": "eva-02"}, {"field": "f-rack", "text": "U4"}],
    },
    {
        "id": "t3",
        "name": "Blue cable",
        "classes": ["c-cable"],
        "values": [{"field": "f-length", "number": "2"}],
    },
]


def _export(things=THINGS, classes=CLASSES) -> bytes:
    return own_zip(things, classes=classes, builtin=BUILTIN)


async def _bob_with_a_server(api_database) -> tuple[Member, dict]:
    bob = await member(api_database, "bob")
    server = await bob.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "Hostname", "type": "text"},
                {"name": "RAM", "type": "number", "unit": "GB"},
            ],
        },
    )
    return bob, server


async def _classes(owner: Member) -> dict[str, dict]:
    return {item["name"]: item for item in (await owner.ok("GET", "/api/classes"))["items"]}


def _values(thing: dict) -> dict[str, dict[str, str | None]]:
    """Each applied class's field values by name."""

    return {
        cls["name"]: {item["name"]: item["value"] for item in cls["fields"]}
        for cls in thing["applied_classes"]
    }


async def test_the_preview_lists_what_it_would_add_with_what_each_carries(
    api_database, storage
) -> None:
    bob, _server = await _bob_with_a_server(api_database)

    status, created = await upload_own(bob, _export())

    assert status == 201
    preview = created["preview"]
    # A class of a name Bob has is Bob's class, not a "server (2)".
    assert preview["classes"][0] == {"exported_name": "server", "name": "Server", "matched": True}
    rows = {(row["class_name"], row["field_name"]): row for row in preview["additions"]}
    assert set(rows) == {
        ("Server", "RAM"),
        ("Server", "Rack unit"),
        ("Cable", None),
        ("Patch panel", None),
        ("Details", "Firmware"),
    }
    ram, rack = rows["Server", "RAM"], rows["Server", "Rack unit"]
    assert (ram["kind"], ram["ref"], ram["can_add"], ram["why"]) == (
        "field",
        "f-ram",
        False,
        "type",
    )
    assert (ram["values"], ram["things"]) == (1, 1)
    assert (rack["can_add"], rack["values"], rack["things"]) == (True, 2, 2)
    cable = rows["Cable", None]
    assert (cable["kind"], cable["ref"], cable["values"], cable["things"]) == (
        "class",
        "c-cable",
        1,
        1,
    )
    assert cable["fields"] == 1
    assert rows["Patch panel", None]["accepts"] == ["c-cable", "c-server"]
    firmware = rows["Details", "Firmware"]
    assert firmware["builtin"] is True and (firmware["values"], firmware["things"]) == (1, 1)
    assert preview["extras_name"] == "Imported extras"
    assert preview["extras_fields_max"] == 64


async def test_a_start_without_choices_adds_everything_it_can(api_database, storage) -> None:
    bob, server = await _bob_with_a_server(api_database)

    done = await import_own(api_database, bob, _export())

    assert done["status"] == "done"
    classes = await _classes(bob)
    assert set(classes) == {"Server", "Cable", "Patch panel", "Imported extras"}
    assert classes["Server"]["id"] == server["id"]
    assert [item["name"] for item in classes["Server"]["fields"]] == [
        "Hostname",
        "RAM",
        "Rack unit",
    ]
    after = await things_by_name(bob)
    assert _values(after["eva-01"]) == {
        "Server": {"Hostname": "eva-01", "RAM": None, "Rack unit": "U3"},
        # The RAM Bob's class has as a number: kept apart, under its class's name.
        "Imported extras": {"Server · RAM": "64 GB"},
    }
    # Nothing of eva-02 went there: it does not get the class.
    assert _values(after["eva-02"]) == {
        "Server": {"Hostname": "eva-02", "RAM": None, "Rack unit": "U4"}
    }
    assert _values(after["Blue cable"]) == {"Cable": {"Length": "2"}}
    assert (done["result"]["classes_created"], done["result"]["classes_matched"]) == (3, 1)


async def test_skipped_classes_and_fields_leave_their_values_out(api_database, storage) -> None:
    bob, _server = await _bob_with_a_server(api_database)
    choices = {
        "classes": {"c-cable": "skip"},
        "fields": {"f-ram": "skip", "f-rack": "skip", "f-firmware": "skip"},
    }

    done = await import_own(api_database, bob, _export(), choices=choices)

    classes = await _classes(bob)
    # Nothing was sent to Imported extras: there is no such class.
    assert set(classes) == {"Server", "Patch panel"}
    assert [item["name"] for item in classes["Server"]["fields"]] == ["Hostname", "RAM"]
    # A slot accepting a class that was not added accepts it no more.
    ports = classes["Patch panel"]["fields"][0]
    assert [item["name"] for item in ports["accepts_classes"]] == ["Server"]
    after = await things_by_name(bob)
    assert _values(after["eva-01"]) == {"Server": {"Hostname": "eva-01", "RAM": None}}
    assert after["Blue cable"]["applied_classes"] == []
    assert [item["name"] for item in after["eva-01"]["builtin_fields"]["details"]] == []
    # Left out as chosen: no warning about values that could not be kept.
    assert "value_left_out" not in {item["code"] for item in done["result"]["warnings"]}


async def test_imported_extras_holds_every_field_sent_there(api_database, storage) -> None:
    bob, _server = await _bob_with_a_server(api_database)
    # Bob has a class of that name already: this one comes with a number.
    await bob.ok("POST", "/api/classes", {"name": "Imported extras", "fields": []})
    choices = {
        "classes": {"c-cable": "extras"},
        "fields": {"f-rack": "extras", "f-firmware": "extras"},
    }

    status, created = await upload_own(bob, _export())
    assert status == 201
    assert created["preview"]["extras_name"] == "Imported extras (2)"
    await bob.ok("POST", f"/api/imports/{created['id']}/start", {"choices": choices})
    assert await run_queued_import(api_database)

    classes = await _classes(bob)
    assert "Cable" not in classes and classes["Imported extras"]["fields"] == []
    extras = classes["Imported extras (2)"]
    assert [item["name"] for item in extras["fields"]] == [
        "Server · RAM",
        "Server · Rack unit",
        "Cable · Length",
        "Details · Firmware",
    ]
    after = await things_by_name(bob)
    assert _values(after["eva-01"])["Imported extras (2)"] == {
        "Server · RAM": "64 GB",
        "Server · Rack unit": "U3",
        "Cable · Length": None,
        "Details · Firmware": "2.10",
    }
    assert _values(after["eva-02"])["Imported extras (2)"]["Server · Rack unit"] == "U4"
    assert _values(after["Blue cable"]) == {
        "Imported extras (2)": {
            "Server · RAM": None,
            "Server · Rack unit": None,
            "Cable · Length": "2",
            "Details · Firmware": None,
        }
    }


async def test_a_stopped_run_carries_on_with_the_choices_it_started_with(
    api_database, storage, monkeypatch
) -> None:
    from tests.test_own_import_api import _stopped_after

    bob, _server = await _bob_with_a_server(api_database)
    choices = {"classes": {"c-cable": "extras"}, "fields": {"f-rack": "skip"}}
    status, created = await upload_own(bob, _export())
    assert status == 201
    await bob.ok("POST", f"/api/imports/{created['id']}/start", {"choices": choices})
    stopped = await _stopped_after(api_database, bob, created, 1, monkeypatch)
    assert stopped["status"] == "failed" and stopped["done"] == 1
    classes_before = await _classes(bob)

    # Other choices for a run that imported Things already are refused...
    status, body, _ = await bob.call(
        "POST", f"/api/imports/{created['id']}/start", {"choices": {"classes": {}, "fields": {}}}
    )
    assert status == 409
    assert body["detail"]["code"] == "import.run_settings_fixed"
    # ...and a start without any carries on with the ones it has.
    await bob.ok("POST", f"/api/imports/{created['id']}/start", {})
    assert await run_queued_import(api_database)

    done = await bob.ok("GET", f"/api/imports/{created['id']}")
    assert done["status"] == "done"
    classes = await _classes(bob)
    # The Imported extras it made before it stopped, not a second one.
    assert set(classes) == set(classes_before) == {"Server", "Patch panel", "Imported extras"}
    assert [item["name"] for item in classes["Server"]["fields"]] == ["Hostname", "RAM"]
    after = await things_by_name(bob)
    assert _values(after["eva-02"]) == {"Server": {"Hostname": "eva-02", "RAM": None}}
    assert _values(after["Blue cable"])["Imported extras"]["Cable · Length"] == "2"
    assert (done["result"]["classes_created"], done["result"]["classes_matched"]) == (2, 1)


async def test_the_same_export_again_adds_no_class_and_no_field(api_database, storage) -> None:
    bob, _server = await _bob_with_a_server(api_database)
    data = _export()
    await import_own(api_database, bob, data)
    classes = await _classes(bob)
    second = own_zip(
        [{**thing, "id": f"again-{thing['id']}"} for thing in THINGS],
        classes=CLASSES,
        builtin=BUILTIN,
    )

    status, created = await upload_own(bob, second)

    assert status == 201
    # Only the field Bob's Server has as a number is still to add.
    assert [(row["class_name"], row["field_name"]) for row in created["preview"]["additions"]] == [
        ("Server", "RAM")
    ]
    assert all(row["matched"] for row in created["preview"]["classes"])
    await bob.ok(
        "POST", f"/api/imports/{created['id']}/start", {"choices": {"fields": {"f-ram": "skip"}}}
    )
    assert await run_queued_import(api_database)
    assert {
        name: [item["name"] for item in cls["fields"]]
        for name, cls in (await _classes(bob)).items()
    } == {name: [item["name"] for item in cls["fields"]] for name, cls in classes.items()}


async def test_an_extras_field_of_another_kind_comes_beside_the_earlier_one(
    api_database, storage
) -> None:
    """The same field again in another type or unit goes to Imported extras
    beside the one an earlier import put there, numbered, its values kept;
    and the preview counts the room Imported extras has left."""

    bob, _server = await _bob_with_a_server(api_database)
    # Bob's RAM is a number in GB: the export's text RAM goes to Imported extras.
    await import_own(api_database, bob, _export())
    extras = (await _classes(bob))["Imported extras"]
    assert [item["name"] for item in extras["fields"]] == ["Server · RAM"]

    # The same export again: its RAM would go into that field again, taking
    # none of the 63 fields Imported extras can still take.
    again = own_zip(
        [{**thing, "id": f"again-{thing['id']}"} for thing in THINGS],
        classes=CLASSES,
        builtin=BUILTIN,
    )
    status, created = await upload_own(bob, again)
    assert status == 201
    assert created["preview"]["extras_name"] == "Imported extras"
    assert created["preview"]["extras_fields_max"] == 63
    rows = {(row["class_name"], row["field_name"]): row for row in created["preview"]["additions"]}
    assert rows[("Server", "RAM")]["extras_reused"] == 1
    await bob.ok("DELETE", f"/api/imports/{created['id']}")

    # Another export's RAM is a number in MB: neither Bob's GB nor the text one.
    in_mb = [
        {**cls, "fields": [{"id": "f-ram", "name": "RAM", "type": "number", "unit": "MB"}]}
        if cls["id"] == "c-server"
        else cls
        for cls in CLASSES
    ]
    eva = {
        "id": "t9",
        "name": "eva-03",
        "classes": ["c-server"],
        "values": [{"field": "f-ram", "number": "16384"}],
    }
    data = own_zip([eva], classes=in_mb, builtin=BUILTIN)
    status, created = await upload_own(bob, data)
    assert status == 201
    rows = {(row["class_name"], row["field_name"]): row for row in created["preview"]["additions"]}
    assert rows[("Server", "RAM")]["why"] == "type"
    # One of the 64 is taken by the earlier RAM, which this one does not go into.
    assert created["preview"]["extras_fields_max"] == 63
    assert rows[("Server", "RAM")]["extras_reused"] == 0
    await bob.ok("POST", f"/api/imports/{created['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{created['id']}")

    assert [item["code"] for item in done["result"]["warnings"]] == []
    extras = (await _classes(bob))["Imported extras"]
    assert [(item["name"], item["type"], item["unit"]) for item in extras["fields"]] == [
        ("Server · RAM", "text", None),
        ("Server · RAM (2)", "number", "MB"),
    ]
    after = await things_by_name(bob)
    assert _values(after["eva-03"])["Imported extras"]["Server · RAM (2)"] == "16384"

    # The MB export once more: its RAM goes into "Server · RAM (2)" again, a
    # field Imported extras holds, so it takes no new room.
    again = own_zip([{**eva, "id": "t10", "name": "eva-04"}], classes=in_mb, builtin=BUILTIN)
    status, created = await upload_own(bob, again)
    assert status == 201
    rows = {(row["class_name"], row["field_name"]): row for row in created["preview"]["additions"]}
    assert rows[("Server", "RAM")]["extras_reused"] == 1
    assert created["preview"]["extras_fields_max"] == 62


async def test_a_full_imported_extras_takes_no_new_field_and_the_preview_says_so(
    api_database, storage
) -> None:
    """An earlier Imported extras with its 64 fields: the preview says it can
    take none, so a field the class here cannot take is told it will not fit,
    not "Goes to Imported extras"; one it holds already still goes there."""

    bob, _server = await _bob_with_a_server(api_database)
    await import_own(api_database, bob, _export())
    extras = (await _classes(bob))["Imported extras"]
    await bob.edit_class_ok(
        f"/api/classes/{extras['id']}",
        {
            "name": "Imported extras",
            "fields": [
                {"id": item["id"], "name": item["name"], "type": item["type"]}
                for item in extras["fields"]
            ]
            + [{"name": f"Spare {n}", "type": "text"} for n in range(63)],
        },
    )

    status, created = await upload_own(bob, _export())

    assert status == 201
    assert created["preview"]["extras_fields_max"] == 0
    rows = {(row["class_name"], row["field_name"]): row for row in created["preview"]["additions"]}
    # Its text RAM is there already: it takes no new room.
    assert rows[("Server", "RAM")]["extras_reused"] == 1
