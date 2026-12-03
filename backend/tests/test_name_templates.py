"""Things nobody named: their class's name template names them, and the name
follows their values (docs/reference/name-templates.md).

API tests run on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
PostgreSQL too.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.application.things import auto_names
from app.contracts.name_templates import (
    FieldSpec,
    rename_tokens,
    render,
    unknown_tokens,
)
from db.models import Thing
from tests.export_support import fetch_export, import_own
from tests.things_support import member

COLUMNS = {"manufacturer": "WD", "model": "Red", "serial_number": None}


def _render(template, class_name="HDD", columns=None, **values) -> str:
    specs = {
        "capacity": (FieldSpec("Capacity", "number", "TB"), values.get("capacity")),
        "bios version": (FieldSpec("BIOS version", "text"), values.get("bios")),
        "ecc": (FieldSpec("ECC", "boolean"), values.get("ecc")),
    }
    columns = COLUMNS if columns is None else columns
    return render(template, class_name, columns.get, specs)


def test_a_template_renders_values_with_units_and_skips_empty_tokens() -> None:
    assert _render("{class} {maker} {model} {capacity}", capacity="4") == "HDD WD Red 4 TB"
    # Any case; a field name with spaces is written as it reads.
    assert _render("{Maker} {BIOS  Version}", bios="1.2") == "WD 1.2"
    # A token with nothing in it leaves no gap, no empty brackets, no dangling dash.
    assert _render("{class} {capacity} ({bios version}) - {model}") == "HDD - Red"
    assert _render("{capacity} - {model}") == "Red"
    assert _render("{class} {ECC}", ecc="true") == "HDD ECC"
    assert _render("{class} {ECC}", ecc="false") == "Untitled HDD"
    # A class with no template of its own: the default.
    assert _render(None) == "HDD WD Red"
    assert _render("  ") == "HDD WD Red"


def test_a_template_with_nothing_filled_names_the_thing_untitled() -> None:
    empty = {"manufacturer": None, "model": None}
    assert _render("{class} {maker} {model}", columns=empty) == "Untitled HDD"
    assert _render(None, class_name=None, columns=empty) == "Untitled thing"
    # Only the class named: the class's name is the name.
    assert _render("{class}", columns=empty) == "HDD"
    assert _render(None, class_name=None) == "WD Red"
    # An unknown token renders as nothing.
    assert _render("{class} {nope}", columns=empty) == "Untitled HDD"


def test_unknown_tokens_and_renamed_fields() -> None:
    fields = ["Capacity", "BIOS version"]
    assert unknown_tokens("{class} {maker} {capacity} {bios version}", fields) == []
    assert unknown_tokens("{class} {Speed} {speed} {Rpm}", fields) == ["Speed", "Rpm"]
    assert (
        rename_tokens("{class} {CAPACITY} {model}", {"Capacity": "Size"})
        == "{class} {Size} {model}"
    )
    # A built-in token is never renamed.
    assert rename_tokens("{model}", {"Model": "Type"}) == "{model}"


async def _hdd(alice, template: str | None = "{class} {maker} {model} {capacity}") -> dict:
    payload = {
        "name": "HDD",
        "fields": [
            {"name": "Capacity", "type": "number", "unit": "TB"},
            {"name": "Speed", "type": "text"},
        ],
    }
    if template is not None:
        payload["name_template"] = template
    return await alice.ok("POST", "/api/classes", payload)


def _field_id(cls: dict, name: str) -> str:
    return next(f["id"] for f in cls["fields"] if f["name"] == name)


async def _put_class(alice, cls: dict, **changes) -> dict:
    fields = changes.pop("fields", None) or [
        {"id": f["id"], "name": f["name"], "type": f["type"], "unit": f["unit"]}
        for f in cls["fields"]
    ]
    payload = {"name": cls["name"], "fields": fields, "updated_at": cls["updated_at"], **changes}
    return await alice.edit_class_ok(f"/api/classes/{cls['id']}", payload)


async def _refresh_all(api_database) -> None:
    while await auto_names.refresh_stale(api_database.session_factory):
        pass


@pytest.mark.asyncio
async def test_a_thing_left_unnamed_is_named_by_its_template_and_follows_its_values(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    assert hdd["name_template"] == "{class} {maker} {model} {capacity}"
    capacity = _field_id(hdd, "Capacity")
    thing = await alice.ok(
        "POST",
        "/api/things",
        {
            "manufacturer": "WD",
            "model": "Red",
            "class_ids": [hdd["id"]],
            "field_values": [{"field_id": capacity, "value": "4"}],
        },
    )
    assert (thing["name"], thing["name_is_auto"]) == ("HDD WD Red 4 TB", True)

    changed = await alice.ok(
        "PATCH",
        f"/api/things/{thing['id']}",
        {"model": "Plus", "field_values": [{"field_id": capacity, "value": "8"}]},
    )
    assert (changed["name"], changed["name_is_auto"]) == ("HDD WD Plus 8 TB", True)
    # A blank name is no name either.
    blank = await alice.ok("POST", "/api/things", {"name": "  "})
    assert (blank["name"], blank["name_is_auto"]) == ("Untitled thing", True)

    # The auto name is the Thing's name everywhere: search and sort read it.
    await alice.thing("Aardvark")
    found = await alice.ok("GET", "/api/things", q="plus")
    assert [item["name"] for item in found["items"]] == ["HDD WD Plus 8 TB"]
    listed = await alice.ok("GET", "/api/things", sort="name", direction="asc")
    assert [item["name"] for item in listed["items"]] == [
        "Aardvark",
        "HDD WD Plus 8 TB",
        "Untitled thing",
    ]


@pytest.mark.asyncio
async def test_an_unnamed_thing_created_into_a_slot_is_named_in_both_histories(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    server_class = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [{"name": "Storage", "type": "item", "accepts_class_ids": [hdd["id"]]}],
        },
    )
    storage = _field_id(server_class, "Storage")
    server = await alice.thing("eva-02", class_ids=[server_class["id"]])

    status, disk, _ = await alice.call(
        "POST",
        "/api/things",
        {
            "name": None,
            "manufacturer": "WD",
            "model": "Red",
            "parent_id": server["id"],
            "slot_field_id": storage,
            "class_ids": [hdd["id"]],
            "field_values": [{"field_id": _field_id(hdd, "Capacity"), "value": "4"}],
        },
    )
    assert status == 201
    assert (disk["name"], disk["name_is_auto"]) == ("HDD WD Red 4 TB", True)
    assert disk["slot_field_id"] == storage

    created = (await alice.ok("GET", f"/api/things/{disk['id']}/events"))["items"]
    assert [e["payload"]["name"] for e in created if e["event_type"] == "created"] == [
        "HDD WD Red 4 TB"
    ]
    holder = (await alice.ok("GET", f"/api/things/{server['id']}/events"))["items"]
    filled = [e["payload"] for e in holder if e["event_type"] == "slot_filled"]
    assert [(p["field"]["name"], p["child"]["id"], p["child"]["name"]) for p in filled] == [
        ("Storage", disk["id"], "HDD WD Red 4 TB")
    ]


@pytest.mark.asyncio
async def test_a_typed_name_is_kept_and_clearing_it_names_the_thing_again(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    capacity = _field_id(hdd, "Capacity")
    thing = await alice.ok(
        "POST",
        "/api/things",
        {"name": "Backup disk", "manufacturer": "WD", "class_ids": [hdd["id"]]},
    )
    assert (thing["name"], thing["name_is_auto"]) == ("Backup disk", False)
    kept = await alice.ok(
        "PATCH",
        f"/api/things/{thing['id']}",
        {"model": "Red", "field_values": [{"field_id": capacity, "value": "2"}]},
    )
    assert (kept["name"], kept["name_is_auto"]) == ("Backup disk", False)
    # A class change renames nothing typed by hand.
    await _put_class(alice, hdd, name_template="{model} {class}")
    await _refresh_all(api_database)
    assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["name"] == "Backup disk"

    for cleared in (None, ""):
        auto = await alice.ok("PATCH", f"/api/things/{thing['id']}", {"name": cleared})
        assert (auto["name"], auto["name_is_auto"]) == ("Red HDD", True)
        typed = await alice.ok("PATCH", f"/api/things/{thing['id']}", {"name": "Mine"})
        assert (typed["name"], typed["name_is_auto"]) == ("Mine", False)
    events = (await alice.ok("GET", f"/api/things/{thing['id']}/events"))["items"]
    renames = [
        e["payload"]["changes"]["name"]
        for e in events
        if e["event_type"] == "updated" and "name" in e["payload"]["changes"]
    ]
    assert {"from": "Backup disk", "to": "Red HDD"} in renames


@pytest.mark.asyncio
async def test_a_class_change_renames_its_auto_named_things_in_the_background(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    capacity = _field_id(hdd, "Capacity")
    ids = []
    for size in ("2", "4"):
        thing = await alice.ok(
            "POST",
            "/api/things",
            {
                "manufacturer": "WD",
                "class_ids": [hdd["id"]],
                "field_values": [{"field_id": capacity, "value": size}],
            },
        )
        ids.append(thing["id"])
    before = await alice.ok("GET", f"/api/things/{ids[0]}")
    assert before["name"] == "HDD WD 2 TB"

    # Renaming the class and its field: the template follows the field's new name.
    hdd = await _put_class(
        alice,
        hdd,
        name="Disk",
        fields=[
            {"id": capacity, "name": "Size", "type": "number", "unit": "TB"},
            {"id": _field_id(hdd, "Speed"), "name": "Speed", "type": "text"},
        ],
    )
    assert hdd["name_template"] == "{class} {maker} {model} {Size}"
    await _refresh_all(api_database)
    names = [(await alice.ok("GET", f"/api/things/{i}"))["name"] for i in ids]
    assert names == ["Disk WD 2 TB", "Disk WD 4 TB"]

    hdd = await _put_class(alice, hdd, name_template="{Size} {class}")
    await _refresh_all(api_database)
    after = await alice.ok("GET", f"/api/things/{ids[0]}")
    assert after["name"] == "2 TB Disk"
    # A rename nobody made: no History entry, the Thing not marked as edited.
    assert after["updated_at"] == before["updated_at"]
    events = (await alice.ok("GET", f"/api/things/{ids[0]}/events"))["items"]
    assert not [e for e in events if e["event_type"] == "updated"]


@pytest.mark.asyncio
async def test_a_template_naming_an_unknown_field_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {"name": "HDD", "name_template": "{class} {Rpm}", "fields": []},
    )
    assert status == 422 and body["detail"]["code"] == "class.name_template_unknown"
    assert body["detail"]["params"] == {"field": "name_template", "tokens": "Rpm"}

    hdd = await _hdd(alice, "{class} {Speed}")
    # A field dropped from a class whose template is not sent: kept, flagged.
    kept = await _put_class(
        alice,
        hdd,
        fields=[{"id": _field_id(hdd, "Capacity"), "name": "Capacity", "type": "number"}],
    )
    assert kept["name_template"] == "{class} {Speed}"
    assert kept["name_template_unknown"] == ["Speed"]


@pytest.mark.asyncio
async def test_the_first_class_names_a_thing_of_several(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    spare = await alice.ok(
        "POST", "/api/classes", {"name": "Spare", "name_template": "Spare {model}", "fields": []}
    )
    thing = await alice.ok(
        "POST",
        "/api/things",
        {"model": "Red", "class_ids": [spare["id"], hdd["id"]]},
    )
    assert thing["name"] == "Spare Red"
    removed = await alice.ok(
        "PATCH", f"/api/things/{thing['id']}", {"remove_class_ids": [spare["id"]]}
    )
    assert removed["name"] == "HDD Red"
    plain = await alice.ok("PATCH", f"/api/things/{thing['id']}", {"remove_class_ids": [hdd["id"]]})
    assert plain["name"] == "Red"


@pytest.mark.asyncio
async def test_stored_auto_names_are_plain_names(api_database) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.ok("POST", "/api/things", {"manufacturer": "Bosch"})
    async with api_database.session_factory() as db:
        row = (await db.execute(select(Thing).where(Thing.name == "Bosch"))).scalar_one()
        assert (row.name_is_auto, row.name_stale, str(row.id)) == (True, False, thing["id"])
        assert row.name_key == "bosch"


@pytest.mark.asyncio
async def test_an_export_keeps_templates_and_auto_names_through_an_import(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    hdd = await _hdd(alice)
    capacity = _field_id(hdd, "Capacity")
    await alice.ok(
        "POST",
        "/api/things",
        {
            "manufacturer": "WD",
            "class_ids": [hdd["id"]],
            "field_values": [{"field_id": capacity, "value": "4"}],
        },
    )
    await alice.ok("POST", "/api/things", {"name": "Spare disk", "class_ids": [hdd["id"]]})
    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    (imported,) = [c for c in (await bob.ok("GET", "/api/classes"))["items"] if c["name"] == "HDD"]
    assert imported["name_template"] == "{class} {maker} {model} {capacity}"
    things = {i["name"]: i for i in (await bob.ok("GET", "/api/things", limit=50))["items"]}
    assert things["HDD WD 4 TB"]["name_is_auto"] is True
    assert things["Spare disk"]["name_is_auto"] is False
    # Still named by the template there: a change of its values renames it.
    thing = things["HDD WD 4 TB"]
    renamed = await bob.ok("PATCH", f"/api/things/{thing['id']}", {"model": "Red"})
    assert renamed["name"] == "HDD WD Red 4 TB"


async def _auto_hdd(alice, hdd: dict, maker: str = "WD") -> dict:
    return await alice.ok(
        "POST",
        "/api/things",
        {
            "manufacturer": maker,
            "class_ids": [hdd["id"]],
            "field_values": [{"field_id": _field_id(hdd, "Capacity"), "value": "4"}],
        },
    )


@pytest.mark.asyncio
async def test_a_bulk_edit_renames_the_auto_named_things_it_changes(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    things = [await _auto_hdd(alice, hdd) for _ in range(2)]
    typed = await alice.ok("POST", "/api/things", {"name": "Spare", "class_ids": [hdd["id"]]})
    ids = [thing["id"] for thing in (*things, typed)]
    await alice.ok(
        "POST", "/api/things:bulk-edit", {"ids": ids, "edit": {"set": {"manufacturer": "Seagate"}}}
    )
    names = [(await alice.ok("GET", f"/api/things/{i}"))["name"] for i in ids]
    assert names == ["HDD Seagate 4 TB", "HDD Seagate 4 TB", "Spare"]

    # A bulk rename names them by hand.
    await alice.ok("POST", "/api/things:bulk-edit", {"ids": ids[:1], "edit": {"name": "Disk {n}"}})
    renamed = await alice.ok("GET", f"/api/things/{ids[0]}")
    assert (renamed["name"], renamed["name_is_auto"]) == ("Disk 1", False)


@pytest.mark.asyncio
async def test_undoing_a_bulk_rename_names_the_auto_named_things_by_their_template_again(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    auto = await _auto_hdd(alice, hdd)
    typed = await alice.ok("POST", "/api/things", {"name": "Spare", "class_ids": [hdd["id"]]})
    ids = [auto["id"], typed["id"]]
    edit = await alice.ok(
        "POST", "/api/things:bulk-edit", {"ids": ids, "edit": {"name": "Disk {n}"}}
    )
    await alice.ok("POST", f"/api/things:bulk-edit/{edit['edit_id']}/undo")

    back = [await alice.ok("GET", f"/api/things/{i}") for i in ids]
    assert [(t["name"], t["name_is_auto"]) for t in back] == [
        ("HDD WD 4 TB", True),
        ("Spare", False),
    ]
    # Named by its template again: it follows its values.
    await alice.ok("PATCH", f"/api/things/{auto['id']}", {"manufacturer": "Seagate"})
    assert (await alice.ok("GET", f"/api/things/{auto['id']}"))["name"] == "HDD Seagate 4 TB"


@pytest.mark.asyncio
async def test_undoing_a_bulk_rename_names_the_thing_by_its_template_as_it_is_now(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    auto = await _auto_hdd(alice, hdd)
    edit = await alice.ok(
        "POST", "/api/things:bulk-edit", {"ids": [auto["id"]], "edit": {"name": "Disk"}}
    )
    # The template changes while the Thing has the typed name: it is not renamed then.
    await _put_class(alice, hdd, name_template="{maker} {class}")
    await alice.ok("POST", f"/api/things:bulk-edit/{edit['edit_id']}/undo")

    back = await alice.ok("GET", f"/api/things/{auto['id']}")
    assert (back["name"], back["name_is_auto"]) == ("WD HDD", True)


@pytest.mark.asyncio
async def test_a_deleted_class_leaves_its_things_named_without_it(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    thing = await _auto_hdd(alice, hdd)
    assert thing["name"] == "HDD WD 4 TB"
    await alice.ok("DELETE", f"/api/classes/{hdd['id']}", detach="true")
    await _refresh_all(api_database)
    assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["name"] == "WD"


@pytest.mark.asyncio
async def test_a_class_file_replacing_the_class_renames_its_things(api_database) -> None:
    alice = await member(api_database, "alice")
    hdd = await _hdd(alice)
    thing = await _auto_hdd(alice, hdd)
    file = {
        "kind": "classes",
        "version": 1,
        "classes": [
            {
                "key": "hdd",
                "name": "HDD",
                "name_template": "{Capacity} disk by {maker}",
                "fields": [{"name": "Capacity", "type": "number", "unit": "TB"}],
            }
        ],
    }
    preview = await alice.ok("POST", "/api/classes/import/preview", {"file": file})
    resolutions = {
        item["key"]: {"choice": "replace", "updated_at": item["updated_at"]}
        for item in preview["conflicts"]
    }
    await alice.ok("POST", "/api/classes/import", {"file": file, "resolutions": resolutions})
    await _refresh_all(api_database)
    assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["name"] == "4 TB disk by WD"
    exported = await alice.ok("GET", "/api/classes/export")
    assert exported["classes"][0]["name_template"] == "{Capacity} disk by {maker}"

    file["classes"][0]["name_template"] = "{class} {Rpm}"
    status, _body, _ = await alice.call("POST", "/api/classes/import/preview", {"file": file})
    assert status == 422
