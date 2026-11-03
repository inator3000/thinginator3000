"""The history entries of one save share its ``save_id``, so History can show
them as one entry; two saves never share one. Exports carry it as the save's
name in the export (``s1``), and an import gives each named save a new id.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.export_support import events_of, fetch_export, import_own, own_zip, things_by_name
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _lens(alice) -> tuple[dict, str]:
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Lens", "fields": [{"name": "Mount", "type": "text"}]}
    )
    return cls, cls["fields"][0]["id"]


def _saves(events: list[dict]) -> dict[str, object]:
    """Each field edit's save, by what it changed."""

    out = {}
    for item in events:
        if item["event_type"] == "updated":
            out[",".join(item["payload"]["fields"])] = item["save_id"]
        elif item["event_type"] == "fields_changed":
            out[",".join(change["field"] for change in item["payload"]["changes"])] = item[
                "save_id"
            ]
    return out


async def test_the_field_edits_of_one_save_share_its_id(api_database) -> None:
    alice = await member(api_database, "alice")
    lens, mount = await _lens(alice)
    camera = await alice.thing("Camera", manufacturer="Sony", class_ids=[lens["id"]])

    await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {
            "manufacturer": "Sony Corp",
            "notes": "Body only",
            "status": "gone",
            "field_values": [{"field_id": mount, "value": "E"}],
        },
    )
    await alice.ok("PATCH", f"/api/things/{camera['id']}", {"model": "ILCE-7M3"})
    await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"field_values": [{"field_id": mount, "value": "FE"}], "vendor": "Rozetka"},
    )

    events = await events_of(alice, camera)
    saves = _saves(events)
    assert set(saves) == {"manufacturer,notes", "Mount", "model", "vendor"}, events
    # The Thing's own fields and its class values, saved together.
    assert saves["manufacturer,notes"] is not None
    assert saves["manufacturer,notes"] == saves["Mount"]
    # Mount was changed twice: each save is its own.
    second = [item["save_id"] for item in events if item["event_type"] == "fields_changed"]
    assert len(second) == 2 and second[0] != second[1]
    assert second[0] == saves["vendor"]
    assert len({saves["manufacturer,notes"], saves["model"], saves["vendor"]}) == 3
    # The status is no field edit: its entry stands on its own.
    status = next(item for item in events if item["event_type"] == "status_changed")
    assert status["save_id"] is None


async def test_an_export_carries_saves_and_an_import_gives_them_new_ids(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    lens, mount = await _lens(alice)
    camera = await alice.thing("Camera", class_ids=[lens["id"]])
    await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"manufacturer": "Sony", "field_values": [{"field_id": mount, "value": "E"}]},
    )
    await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"model": "A7", "field_values": [{"field_id": mount, "value": "FE"}]},
    )
    ours = {item["save_id"] for item in await events_of(alice, camera)} - {None}

    export = await fetch_export(alice)
    exported = export.document["things"][0]["events"]
    # Named for this export only: no row id leaves.
    assert sorted({entry["save"] for entry in exported if "save" in entry}) == ["s1", "s2"]
    assert not any(str(save) in export.raw.decode("latin-1") for save in ours)
    assert all("save" not in entry for entry in exported if entry["type"] == "created")

    await import_own(api_database, bob, export.raw)
    theirs = (await things_by_name(bob))["Camera"]
    events = await events_of(bob, theirs)
    saves = _saves(events)
    by_save: dict[object, set[str]] = {}
    for item in events:
        if item["save_id"] is not None:
            by_save.setdefault(item["save_id"], set()).add(item["event_type"])
    # Two saves again, each with both its entries, under ids of their own.
    assert sorted(map(sorted, by_save.values())) == [["fields_changed", "updated"]] * 2
    assert saves["manufacturer"] != saves["model"]
    assert not set(by_save) & ours


async def test_a_save_name_that_is_not_one_leaves_the_entry_on_its_own(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    entry = {"type": "updated", "payload": {"fields": ["model"], "changes": {}}}
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Bike",
                "events": [
                    {**entry, "save": "s1"},
                    {**entry, "save": "s1"},
                    # Only field edits are kept together.
                    {"type": "moved", "payload": {}, "save": "s1"},
                    {**entry, "save": "a5f0c1d2-0000-7000-8000-000000000000"},
                    {**entry, "save": 7},
                    {**entry, "save": "s0"},
                ],
            },
            {"id": "t2", "name": "Lamp", "events": [{**entry, "save": "s1"}]},
        ]
    )

    result = await import_own(api_database, bob, data)

    assert result["result"]["history"] == 7
    things = await things_by_name(bob)
    bike = [item["save_id"] for item in await events_of(bob, things["Bike"])]
    named = [save for save in bike if save is not None]
    # Every entry came, two of them as one save; the others stand alone.
    assert len(bike) == 7 and len(named) == 2 and named[0] == named[1]
    # The same name on another Thing is another save.
    lamp = [item["save_id"] for item in await events_of(bob, things["Lamp"])]
    assert named[0] not in lamp


async def test_deleting_an_entry_of_a_save_deletes_the_whole_save(api_database) -> None:
    alice = await member(api_database, "alice")
    lens, mount = await _lens(alice)
    camera = await alice.thing("Camera", class_ids=[lens["id"]])
    path = f"/api/things/{camera['id']}"
    await alice.ok(
        "PATCH", path, {"model": "A7", "field_values": [{"field_id": mount, "value": "E"}]}
    )
    await alice.ok("PATCH", path, {"vendor": "Rozetka"})
    events = await events_of(alice, camera)
    saved = [item for item in events if item["save_id"] == _saves(events)["model"]]
    assert len(saved) == 2

    await alice.ok("DELETE", f"{path}/events/{saved[1]['id']}")

    left = await events_of(alice, camera)
    assert {item["id"] for item in left} == {item["id"] for item in events} - {
        item["id"] for item in saved
    }
    # An entry of no save goes alone; one already gone is not found.
    created = next(item for item in left if item["event_type"] == "created")
    assert created["save_id"] is None
    await alice.ok("DELETE", f"{path}/events/{created['id']}")
    assert len(await events_of(alice, camera)) == len(left) - 1
    status, _body, _cookies = await alice.call("DELETE", f"{path}/events/{saved[0]['id']}")
    assert status == 404
