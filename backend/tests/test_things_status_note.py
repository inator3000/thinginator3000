"""Why a status changed: an optional note kept on the ``status_changed`` history entry."""

from __future__ import annotations

import pytest

from tests.export_support import events_of, fetch_export, import_own, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _status_entries(alice: Member, thing: dict) -> list[dict]:
    return [row for row in await events_of(alice, thing) if row["event_type"] == "status_changed"]


async def test_the_note_goes_on_the_status_entry(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Дриль Makita")

    saved = await alice.ok(
        "PATCH",
        f"/api/things/{drill['id']}",
        {"status": "gone", "status_note": "  Продав на OLX  "},
    )

    assert saved["status"] == "gone"
    (entry,) = await _status_entries(alice, drill)
    assert entry["payload"] == {"from": "owned", "to": "gone", "note": "Продав на OLX"}


@pytest.mark.parametrize("note", [None, "", "   "])
async def test_no_note_leaves_the_entry_as_it_was(api_database, note) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    body: dict = {"status": "wanted"}
    if note is not None:
        body["status_note"] = note

    await alice.ok("PATCH", f"/api/things/{drill['id']}", body)

    (entry,) = await _status_entries(alice, drill)
    assert entry["payload"] == {"from": "owned", "to": "wanted"}


async def test_a_note_without_a_change_of_status_writes_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    before = await events_of(alice, drill)

    await alice.ok("PATCH", f"/api/things/{drill['id']}", {"status": "owned", "status_note": "x"})

    assert await events_of(alice, drill) == before


async def test_a_note_needs_the_status_it_explains(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")

    status, body, _ = await alice.call(
        "PATCH", f"/api/things/{drill['id']}", {"status_note": "Sold", "notes": "kept?"}
    )

    assert status == 422, body
    again = await alice.ok("GET", f"/api/things/{drill['id']}")
    assert again["notes"] is None and again["status"] == "owned"
    # Without a note, an edit needs no status.
    saved = await alice.ok("PATCH", f"/api/things/{drill['id']}", {"notes": "kept"})
    assert saved["notes"] == "kept"


async def test_the_note_is_one_line_of_at_most_500_characters(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    path = f"/api/things/{drill['id']}"

    longest = "ї" * 500
    await alice.ok("PATCH", path, {"status": "gone", "status_note": longest})
    assert (await _status_entries(alice, drill))[0]["payload"]["note"] == longest

    for note, kind in (
        ("ї" * 501, "string_too_long"),
        ("first\nsecond", None),
        ("nul\x00here", None),
        ("half \ud800 a pair", None),
    ):
        status, body, _ = await alice.call("PATCH", path, {"status": "owned", "status_note": note})
        assert status == 422, (note, body)
        if kind:
            assert body["detail"][0]["type"] == kind, body
    # Nothing of the refused ones was saved.
    assert (await alice.ok("GET", path))["status"] == "gone"
    assert len(await _status_entries(alice, drill)) == 1


async def test_an_edit_form_save_carries_the_note_with_the_rest(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill", price="10")

    await alice.ok(
        "PATCH",
        f"/api/things/{drill['id']}",
        {"name": "Old drill", "price": "5", "status": "gone", "status_note": "Gave to Taras"},
    )

    rows = await events_of(alice, drill)
    status_row = next(row for row in rows if row["event_type"] == "status_changed")
    updated = next(row for row in rows if row["event_type"] == "updated")
    assert status_row["payload"]["note"] == "Gave to Taras"
    assert "note" not in updated["payload"] and "status_note" not in updated["payload"]["fields"]


async def test_an_export_carries_the_note_into_another_workspace(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    drill = await alice.thing("Дриль")
    await alice.ok(
        "PATCH", f"/api/things/{drill['id']}", {"status": "gone", "status_note": "Продав «Тарасу»"}
    )

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    copy = (await things_by_name(bob))["Дриль"]
    (entry,) = await _status_entries(bob, copy)
    assert entry["payload"] == {"from": "owned", "to": "gone", "note": "Продав «Тарасу»"}
