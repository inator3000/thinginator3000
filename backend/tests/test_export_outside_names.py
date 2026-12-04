"""An export may keep the names of Things it does not hold out of its history.

By default history comes as it is; ``hide_outside_names`` names a Thing that is
not in the archive by what it is. Its own Things keep their names, and the
archive imports like any other.
"""

from __future__ import annotations

import json

import pytest

from tests.export_support import events_of, fetch_export, import_own, own_zip, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

RACK = "Стійка в гаражі"
SERVER = "Сервер «eva-02»"
STICK = "DDR5 32 GB"


async def _rack_server_stick(alice: Member) -> dict:
    """A server in a place, with a stick in its slot: history names all three."""

    box = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "item"}]}
    )
    rack = await alice.thing(RACK)
    server = await alice.thing(SERVER, parent_id=rack["id"], class_ids=[box["id"]])
    stick = await alice.thing(STICK, parent_id=server["id"], slot_field_id=box["fields"][0]["id"])
    return {"rack": rack, "server": server, "stick": stick}


def _history_text(export, name: str) -> str:
    return json.dumps(export.thing(name)["events"], ensure_ascii=False)


async def test_history_names_things_outside_the_export_by_default(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _rack_server_stick(alice)

    alone = await fetch_export(alice, f"/api/things/{parts['server']['id']}/export?contents=false")

    history = _history_text(alone, SERVER)
    assert RACK in history and STICK in history


async def test_hidden_names_leave_only_what_the_things_outside_were(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _rack_server_stick(alice)

    alone = await fetch_export(
        alice,
        f"/api/things/{parts['server']['id']}/export?contents=false&hide_outside_names=true",
    )

    everything = alone.document_text()
    assert RACK not in everything and STICK not in everything
    events = {event["type"]: event["payload"] for event in alone.thing(SERVER)["events"]}
    assert events["created"]["parent"] == {"name": "another thing", "status": "owned"}
    assert events["slot_filled"]["child"] == {"name": "another thing", "status": "owned"}
    assert alone.thing(SERVER)["name"] == SERVER


async def test_a_renamed_thing_keeps_its_own_created_entry_with_hidden_names(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Old name")
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"name": "New name"})

    export = await fetch_export(alice, f"/api/things/{lamp['id']}/export?hide_outside_names=true")

    events = {event["type"]: event["payload"] for event in export.thing("New name")["events"]}
    # Its own entries are no reference to a Thing outside, whatever name they carry.
    assert events["created"]["name"] == "Old name"


async def test_things_in_the_export_keep_their_names_in_history(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _rack_server_stick(alice)

    export = await fetch_export(
        alice, f"/api/things/{parts['server']['id']}/export?hide_outside_names=true"
    )

    events = {event["type"]: event["payload"] for event in export.thing(SERVER)["events"]}
    assert events["slot_filled"]["child"]["name"] == STICK
    assert events["created"]["parent"]["name"] == "another thing"
    created = next(e for e in export.thing(STICK)["events"] if e["type"] == "created")
    assert created["payload"]["parent"]["name"] == SERVER
    assert RACK not in export.document_text()


async def test_a_whole_workspace_hides_only_things_no_longer_there(api_database) -> None:
    alice = await member(api_database, "alice")
    parts = await _rack_server_stick(alice)
    await alice.ok("DELETE", f"/api/things/{parts['stick']['id']}")

    export = await fetch_export(alice, "/api/export?hide_outside_names=true")

    assert sorted(thing["name"] for thing in export.things) == [SERVER, RACK]
    history = _history_text(export, SERVER)
    assert RACK in history and STICK not in history


async def test_an_export_with_hidden_names_imports_as_any_other(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    parts = await _rack_server_stick(alice)
    alone = await fetch_export(
        alice,
        f"/api/things/{parts['server']['id']}/export?contents=false&hide_outside_names=true",
    )

    done = await import_own(api_database, bob, alone.raw)

    assert done["status"] == "done" and done["result"]["warnings"] == [], done
    after = await things_by_name(bob)
    assert sorted(after) == [SERVER]
    history = json.dumps(await events_of(bob, after[SERVER]), ensure_ascii=False)
    assert "another thing" in history
    assert RACK not in history and STICK not in history


async def test_history_brought_by_an_import_hides_outside_names_too(api_database, storage) -> None:
    """Imported history names Things without their ids: a name stays only when
    the archive holds a Thing of that name."""

    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    parts = await _rack_server_stick(alice)
    with_stick = await fetch_export(alice, f"/api/things/{parts['server']['id']}/export")
    await import_own(api_database, bob, with_stick.raw)
    server = (await things_by_name(bob))[SERVER]

    again = await fetch_export(bob, f"/api/things/{server['id']}/export?hide_outside_names=true")
    alone = await fetch_export(
        bob, f"/api/things/{server['id']}/export?contents=false&hide_outside_names=true"
    )

    assert RACK not in again.document_text()
    assert STICK in _history_text(again, SERVER)
    assert RACK not in alone.document_text() and STICK not in alone.document_text()
    assert "another thing" in _history_text(alone, SERVER)


async def test_imported_history_naming_a_thing_by_no_text_still_exports(
    api_database, storage
) -> None:
    """A hand-made archive may name a Thing in history by any JSON value: no
    Thing of the export is called that, so it is named by what it was."""

    bob = await member(api_database, "bob")
    moved = {"from": {"name": ["x"], "status": "gone"}, "to": {"name": {"a": 1}, "status": "owned"}}
    archive = own_zip(
        [{"id": "t1", "name": "Box", "events": [{"type": "moved", "payload": moved}]}]
    )
    done = await import_own(api_database, bob, archive)
    assert done["status"] == "done", done

    for path in (
        "/api/export?hide_outside_names=true",
        f"/api/things/{(await things_by_name(bob))['Box']['id']}/export?hide_outside_names=true",
    ):
        export = await fetch_export(bob, path)
        (entry,) = [e for e in export.thing("Box")["events"] if e["type"] == "moved"]
        assert entry["payload"]["from"] == {"name": "another thing", "status": "gone"}
        assert entry["payload"]["to"] == {"name": "another thing", "status": "owned"}


async def test_a_change_from_before_0067_is_no_thing_named_outside(api_database, storage) -> None:
    """Before 0067 one save could rename a Thing and turn it into a place: its
    ``changes`` held ``name`` and ``is_place`` side by side, each a change."""

    bob = await member(api_database, "bob")
    changes = {
        "name": {"from": "Old", "to": "Box"},
        "is_place": {"from": False, "to": True},
    }
    payload = {"fields": ["name", "is_place"], "changes": changes}
    archive = own_zip(
        [{"id": "t1", "name": "Box", "events": [{"type": "updated", "payload": payload}]}]
    )
    done = await import_own(api_database, bob, archive)
    assert done["status"] == "done", done

    box = (await things_by_name(bob))["Box"]
    export = await fetch_export(bob, f"/api/things/{box['id']}/export?hide_outside_names=true")
    (entry,) = [e for e in export.thing("Box")["events"] if e["type"] == "updated"]
    assert entry["payload"]["changes"]["name"] == {"from": "Old", "to": "Box"}


async def test_a_copy_of_a_thing_outside_carries_neither_its_name_nor_its_number(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    source = await alice.thing("Лампа", asset_id=12)
    status, copy, _ = await alice.call("POST", f"/api/things/{source['id']}/duplicate")
    assert status == 201, copy

    kept = await fetch_export(alice, f"/api/things/{copy['id']}/export")
    hidden = await fetch_export(alice, f"/api/things/{copy['id']}/export?hide_outside_names=true")

    (duplicated,) = [e for e in kept.things[0]["events"] if e["type"] == "duplicated"]
    assert duplicated["payload"]["from"]["name"] == "Лампа"
    assert duplicated["payload"]["from_asset_id"] == 12
    (duplicated,) = [e for e in hidden.things[0]["events"] if e["type"] == "duplicated"]
    assert duplicated["payload"]["from"] == {"name": "another thing", "status": "owned"}
    assert "from_asset_id" not in duplicated["payload"]
    # The copy's own number stays: it is in the archive.
    assert duplicated["payload"]["asset_id"] == copy["asset_id"]
