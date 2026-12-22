"""Edit N things (``POST /things:bulk-edit``): one form over the Things picked,
or over every Thing a search finds ("Select all 312").

A dry run says what the selection holds (one value or mixed, per field; the
tags and how many carry each; the classes all of them carry) and what the
edit would do, Thing by Thing (was → will be), with the Things it cannot be
applied to; nothing is written. Applied, it changes them all in one
transaction or none, each Thing with its own History entries as its single
edit writes them, and answers an ``edit_id`` whose undo puts every one back.
A field the edit does not name is kept as each Thing has it."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import pytest
from sqlalchemy import event, select
from sqlalchemy.engine import Engine

from db.models import ThingEvent
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUTE = "/api/things:bulk-edit"


def undo_route(edit_id: str) -> str:
    return f"/api/things:bulk-edit/{edit_id}/undo"


async def get(alice, thing: dict) -> dict:
    return await alice.ok("GET", f"/api/things/{thing['id']}")


async def history(api_database, thing_id: str) -> list[tuple[str, dict]]:
    """A Thing's History as stored, oldest first."""

    async with api_database.session_factory() as db:
        rows = await db.execute(
            select(ThingEvent.event_type, ThingEvent.payload)
            .where(ThingEvent.thing_id == UUID(thing_id))
            .order_by(ThingEvent.created_at, ThingEvent.id)
        )
        return [(kind, payload) for kind, payload in rows]


def changes_of(row: dict) -> dict[str, tuple]:
    return {change["key"]: (change["was"], change["will_be"]) for change in row["changes"]}


def field_value(thing: dict, field_id: str) -> str | None:
    for cls in thing["applied_classes"]:
        for item in cls["fields"]:
            if item["id"] == field_id:
                return item["value"]
    raise AssertionError(f"{field_id} does not apply to {thing['name']}")


@contextmanager
def statements() -> Iterator[list[str]]:
    sent: list[str] = []

    def note(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        sent.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield sent
    finally:
        event.remove(Engine, "before_cursor_execute", note)


# --- What the selection holds: the form's Mixed · keep ------------------------


async def test_a_dry_run_says_which_fields_the_selection_shares_and_which_are_mixed(
    api_database,
) -> None:
    alice = await member(api_database, "editsummary")
    a = await alice.thing("Drill", manufacturer="Bosch", vendor="Shop", tags=["tools", "red"])
    b = await alice.thing("Saw", manufacturer="Makita", vendor="Shop", tags=["tools"])
    body = await alice.ok("POST", ROUTE, {"ids": [a["id"], b["id"]], "dry_run": True})
    fields = {item["key"]: item for item in body["summary"]["fields"]}
    assert fields["manufacturer"]["mixed"] is True and fields["manufacturer"]["value"] is None
    assert fields["vendor"]["mixed"] is False and fields["vendor"]["value"] == "Shop"
    assert fields["model"] == {**fields["model"], "mixed": False, "value": None}
    assert fields["status"]["value"] == "owned"
    assert {tag["name"]: tag["count"] for tag in body["summary"]["tags"]} == {"tools": 2, "red": 1}
    assert body["count"] == 2 and body["changing"] == 0 and body["rows"] == []
    assert body["edit_id"] is None


async def test_a_field_the_edit_does_not_name_is_kept_as_each_thing_has_it(api_database) -> None:
    alice = await member(api_database, "editkeep")
    a = await alice.thing("Drill", manufacturer="Bosch", model="X1", notes="old drill")
    b = await alice.thing("Saw", manufacturer="Makita", model="S2")
    body = await alice.ok(
        "POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": {"set": {"vendor": "Hardware"}}}
    )
    assert body["changing"] == 2 and body["edit_id"]
    a2, b2 = await get(alice, a), await get(alice, b)
    assert (a2["manufacturer"], a2["model"], a2["notes"]) == ("Bosch", "X1", "old drill")
    assert (b2["manufacturer"], b2["model"]) == ("Makita", "S2")
    assert a2["vendor"] == b2["vendor"] == "Hardware"
    assert a2["name"] == "Drill" and b2["name"] == "Saw"


async def test_clear_empties_a_field_on_every_thing_and_set_overwrites_it(api_database) -> None:
    alice = await member(api_database, "editclear")
    a = await alice.thing("Drill", model="X1", price="10.00", currency="EUR")
    b = await alice.thing("Saw", model="S2")
    await alice.ok(
        "POST",
        ROUTE,
        {"ids": [a["id"], b["id"]], "edit": {"clear": ["model", "price"], "status": "wanted"}},
    )
    for thing in (await get(alice, a), await get(alice, b)):
        assert thing["model"] is None and thing["price"] is None and thing["status"] == "wanted"
    assert (await get(alice, a))["currency"] is None, "the currency goes with the price"


# --- Dry run: was → will be, and nothing written ------------------------------


async def test_a_dry_run_writes_nothing_and_shows_what_apply_then_does(api_database) -> None:
    alice = await member(api_database, "editdry")
    things = [await alice.thing(f"Cable {n}", tags=["old"]) for n in range(3)]
    ids = [thing["id"] for thing in things]
    edit = {
        "name": "{name} ({n})",
        "status": "wanted",
        "set": {"manufacturer": "Anker"},
        "add_tags": ["usb"],
        "remove_tags": ["old"],
    }
    dry = await alice.ok("POST", ROUTE, {"ids": ids, "edit": edit, "dry_run": True})
    assert dry["edit_id"] is None and dry["changing"] == 3 and dry["conflicts"] == []
    first = changes_of(dry["rows"][0])
    assert first["name"] == ("Cable 0", "Cable 0 (1)")
    assert first["status"] == ("owned", "wanted")
    assert first["manufacturer"] == (None, "Anker")
    assert first["tags"] == ("old", "usb")
    # Nothing written by the dry run.
    for thing in things:
        now = await get(alice, thing)
        assert (now["name"], now["status"], now["tags"]) == (thing["name"], "owned", ["old"])
        assert [kind for kind, _ in await history(api_database, thing["id"])] == ["created"]

    applied = await alice.ok("POST", ROUTE, {"ids": ids, "edit": edit})
    assert applied["rows"] == dry["rows"], "apply does what the dry run showed"
    assert applied["edit_id"]
    for row in applied["rows"]:
        now = await alice.ok("GET", f"/api/things/{row['id']}")
        will = changes_of(row)
        assert now["name"] == will["name"][1]
        assert now["status"] == will["status"][1]
        assert now["manufacturer"] == will["manufacturer"][1]
        assert now["tags"] == ["usb"]


# --- One transaction ---------------------------------------------------------


async def test_one_thing_the_edit_cannot_take_fails_it_whole_and_nothing_changes(
    api_database,
) -> None:
    alice = await member(api_database, "editconflict")
    short = await alice.thing("Box")
    long = await alice.thing("L" * 190)
    edit = {"name": "{name} — spare part", "set": {"vendor": "Shop"}}
    dry = await alice.ok(
        "POST", ROUTE, {"ids": [short["id"], long["id"]], "edit": edit, "dry_run": True}
    )
    assert [one["id"] for one in dry["conflicts"]] == [long["id"]], dry["conflicts"]
    assert dry["conflicts"][0]["code"] == "thing.bulk_edit_name_invalid"
    status, body, _ = await alice.call(
        "POST", ROUTE, {"ids": [short["id"], long["id"]], "edit": edit}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_name_invalid", body
    assert (await get(alice, short))["name"] == "Box"
    assert (await get(alice, short))["vendor"] is None, (
        "Box, fine on its own, is not changed either"
    )
    assert [kind for kind, _ in await history(api_database, short["id"])] == ["created"]


async def test_a_failure_while_writing_rolls_every_thing_back(api_database) -> None:
    alice = await member(api_database, "editatomic")
    things = [await alice.thing(f"Lamp {n}") for n in range(4)]

    def fail_history(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        if statement.lstrip().upper().startswith("INSERT INTO THING_EVENTS"):
            raise RuntimeError("the database went away")

    event.listen(Engine, "before_cursor_execute", fail_history)
    try:
        # The test client hands the app's unexpected error on, as a 500 would end the request.
        with pytest.raises(RuntimeError, match="went away"):
            await alice.call(
                "POST",
                ROUTE,
                {"ids": [t["id"] for t in things], "edit": {"status": "gone", "add_tags": ["x"]}},
            )
    finally:
        event.remove(Engine, "before_cursor_execute", fail_history)
    for thing in things:
        now = await get(alice, thing)
        assert now["status"] == "owned" and now["tags"] == [], now["name"]


async def test_a_thing_changed_after_the_edit_was_planned_is_planned_again_as_it_is_now(
    api_database, monkeypatch
) -> None:
    """The edit is planned before the tree lock is taken. A Thing renamed and
    changed in between is read again under the lock: the name template takes
    the name it has now, and its History and its undo the values it has now,
    not those read before."""

    from app.application.things import tree

    alice = await member(api_database, "editreplan")
    a = await alice.thing("Alpha", model="X1")
    b = await alice.thing("Beta", model="X1")
    lock_tree = tree.lock_tree

    async def changed_first(db, workspace_id) -> None:
        # Once: another request changes Alpha before the edit takes the lock.
        monkeypatch.setattr(tree, "lock_tree", lock_tree)
        await alice.ok("PATCH", f"/api/things/{a['id']}", {"name": "Omega", "model": "Z"})
        await lock_tree(db, workspace_id)

    monkeypatch.setattr(tree, "lock_tree", changed_first)
    body = await alice.ok(
        "POST",
        ROUTE,
        {"ids": [a["id"], b["id"]], "edit": {"name": "{name}!", "set": {"model": "S2"}}},
    )
    assert (await get(alice, a))["name"] == "Omega!"
    assert (await get(alice, b))["name"] == "Beta!"
    updated = [p for kind, p in await history(api_database, a["id"]) if kind == "updated"]
    assert updated[-1]["changes"]["model"] == {"from": "Z", "to": "S2"}
    assert updated[-1]["changes"]["name"] == {"from": "Omega", "to": "Omega!"}
    await alice.ok("POST", undo_route(body["edit_id"]))
    now = await get(alice, a)
    assert (now["name"], now["model"]) == ("Omega", "Z"), "put back as it was just before"


def change_before_the_lock(monkeypatch, change) -> None:
    """Once, ``change`` runs as another request between the plan and the
    tree lock (the edit's or the undo's)."""

    from app.application.things import tree

    lock_tree = tree.lock_tree

    async def changed_first(db, workspace_id) -> None:
        monkeypatch.setattr(tree, "lock_tree", lock_tree)
        await change()
        await lock_tree(db, workspace_id)

    monkeypatch.setattr(tree, "lock_tree", changed_first)


async def server_class(alice, *names: str) -> tuple[dict, list[str]]:
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": name, "type": "number"} for name in names]},
    )
    return cls, [item["id"] for item in cls["fields"]]


async def drop_field(alice, cls: dict, field_id: str) -> None:
    """A class save that deletes one of its fields."""

    current = await alice.ok("GET", f"/api/classes/{cls['id']}")
    kept = [
        {"id": item["id"], "name": item["name"], "type": item["type"]}
        for item in current["fields"]
        if item["id"] != field_id
    ]
    await alice.ok(
        "PUT",
        f"/api/classes/{cls['id']}",
        {"name": current["name"], "fields": kept, "updated_at": current["updated_at"]},
    )


async def test_a_class_value_changed_after_the_edit_was_planned_is_read_again_under_the_lock(
    api_database, monkeypatch
) -> None:
    """The plan's class values are read again under the lock, not taken from
    what the request read before it: History says the value it had then, and
    the undo puts that one back, not the one read before."""

    alice = await member(api_database, "editreplanvalue")
    cls, (ram,) = await server_class(alice, "RAM")
    a = await alice.thing("Alpha", class_ids=[cls["id"]])
    b = await alice.thing("Beta", class_ids=[cls["id"]])
    values = {"field_values": [{"field_id": ram, "value": "16"}]}
    await alice.ok("PATCH", f"/api/things/{a['id']}", values)

    async def to_32() -> None:
        values = {"field_values": [{"field_id": ram, "value": "32"}]}
        await alice.ok("PATCH", f"/api/things/{a['id']}", values)

    change_before_the_lock(monkeypatch, to_32)
    edit = {"field_values": [{"field_id": ram, "value": "64"}]}
    applied = await alice.ok("POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": edit})
    assert field_value(await get(alice, a), ram) == "64"
    changed = [p for kind, p in await history(api_database, a["id"]) if kind == "fields_changed"]
    assert [(c["from"], c["to"]) for c in changed[-1]["changes"]] == [("32", "64")]
    await alice.ok("POST", undo_route(applied["edit_id"]))
    assert field_value(await get(alice, a), ram) == "32", "the value it had just before"


async def test_a_class_field_deleted_after_the_edit_was_planned_refuses_the_edit_whole(
    api_database, monkeypatch
) -> None:
    alice = await member(api_database, "editreplanfield")
    cls, (ram, disk) = await server_class(alice, "RAM", "Disk")
    a = await alice.thing("Alpha", class_ids=[cls["id"]])
    b = await alice.thing("Beta", class_ids=[cls["id"]])

    async def disk_gone() -> None:
        await drop_field(alice, cls, disk)

    change_before_the_lock(monkeypatch, disk_gone)
    edit = {"field_values": [{"field_id": ram, "value": "64"}, {"field_id": disk, "value": "2"}]}
    status, body, _ = await alice.call("POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": edit})
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable", body
    assert field_value(await get(alice, a), ram) is None, "nothing written"


async def test_a_class_value_changed_after_the_undo_was_planned_refuses_the_undo(
    api_database, monkeypatch
) -> None:
    """A Thing whose class value changed between the undo's plan and its
    lock is changed since the edit: the undo is refused, naming it, and the
    value stays as it is now."""

    alice = await member(api_database, "editundoreplanvalue")
    cls, (ram,) = await server_class(alice, "RAM")
    a = await alice.thing("Alpha", class_ids=[cls["id"]])
    b = await alice.thing("Beta", class_ids=[cls["id"]])
    edit = {"field_values": [{"field_id": ram, "value": "64"}]}
    applied = await alice.ok("POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": edit})

    async def to_32() -> None:
        values = {"field_values": [{"field_id": ram, "value": "32"}]}
        await alice.ok("PATCH", f"/api/things/{a['id']}", values)

    change_before_the_lock(monkeypatch, to_32)
    status, body, _ = await alice.call("POST", undo_route(applied["edit_id"]))
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_changed", body
    assert "Alpha" in body["detail"]["message"]
    assert field_value(await get(alice, a), ram) == "32"
    assert field_value(await get(alice, b), ram) == "64", "nothing put back"


async def test_a_class_field_deleted_after_the_undo_was_planned_refuses_the_undo(
    api_database, monkeypatch
) -> None:
    alice = await member(api_database, "editundoreplanfield")
    cls, (ram, disk) = await server_class(alice, "RAM", "Disk")
    a = await alice.thing("Alpha", class_ids=[cls["id"]])
    b = await alice.thing("Beta", class_ids=[cls["id"]])
    edit = {"field_values": [{"field_id": ram, "value": "64"}, {"field_id": disk, "value": "2"}]}
    applied = await alice.ok("POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": edit})

    async def disk_gone() -> None:
        await drop_field(alice, cls, disk)

    change_before_the_lock(monkeypatch, disk_gone)
    status, body, _ = await alice.call("POST", undo_route(applied["edit_id"]))
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_changed", body
    assert field_value(await get(alice, a), ram) == "64", "nothing put back"


# --- History and Undo --------------------------------------------------------


async def test_every_thing_edited_gets_its_own_history_entry(api_database) -> None:
    alice = await member(api_database, "edithistory")
    a = await alice.thing("Drill", manufacturer="Bosch", tags=["tools"])
    b = await alice.thing("Saw", tags=["tools"])
    await alice.ok(
        "POST",
        ROUTE,
        {
            "ids": [a["id"], b["id"]],
            "edit": {"set": {"manufacturer": "Makita"}, "add_tags": ["shed"], "status": "gone"},
        },
    )
    kinds, updated = {}, {}
    for thing in (a, b):
        entries = await history(api_database, thing["id"])
        kinds[thing["name"]] = [kind for kind, _ in entries]
        updated[thing["name"]] = next(payload for kind, payload in entries if kind == "updated")
    assert kinds == {
        "Drill": ["created", "updated", "status_changed"],
        "Saw": ["created", "updated", "status_changed"],
    }
    assert updated["Drill"]["changes"]["manufacturer"] == {"from": "Bosch", "to": "Makita"}
    assert updated["Saw"]["changes"]["manufacturer"] == {"from": None, "to": "Makita"}
    assert updated["Saw"]["tags"] == {"added": ["shed"], "removed": []}
    feed = await alice.ok("GET", f"/api/things/{a['id']}/events")
    assert {item["event_type"] for item in feed["items"]} >= {"updated", "status_changed"}


async def test_undo_puts_every_thing_back_as_it_was(api_database) -> None:
    alice = await member(api_database, "editundo")
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "number"}]}
    )
    ram = cls["fields"][0]["id"]
    a = await alice.thing("Alpha", class_ids=[cls["id"]], tags=["rack"], model="R1")
    b = await alice.thing("Beta", class_ids=[cls["id"]], model="R2")
    await alice.ok(
        "PATCH", f"/api/things/{a['id']}", {"field_values": [{"field_id": ram, "value": "16"}]}
    )
    before = [await get(alice, a), await get(alice, b)]
    applied = await alice.ok(
        "POST",
        ROUTE,
        {
            "ids": [a["id"], b["id"]],
            "edit": {
                "name": "srv-{n}",
                "status": "wanted",
                "clear": ["model"],
                "set": {"price": "99.90", "currency": "EUR"},
                "add_tags": ["dc"],
                "remove_tags": ["rack"],
                "field_values": [{"field_id": ram, "value": "64"}],
            },
        },
    )
    assert (await get(alice, a))["name"] == "srv-1"
    assert field_value(await get(alice, b), ram) == "64"

    undone = await alice.ok("POST", undo_route(applied["edit_id"]))
    assert undone == {"restored": 2, "gone": 0}
    for was in before:
        now = await get(alice, was)
        for key in ("name", "status", "model", "price", "currency", "tags", "purchase_shown"):
            assert now[key] == was[key], (was["name"], key)
        assert field_value(now, ram) == field_value(was, ram)
    # The undo is in each Thing's History too, and done once.
    assert (await history(api_database, a["id"]))[-1][0] in {"updated", "fields_changed"}
    status, body, _ = await alice.call("POST", undo_route(applied["edit_id"]))
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_undone", body


async def test_undo_after_a_thing_was_changed_again_changes_nothing_and_names_it(
    api_database,
) -> None:
    alice = await member(api_database, "editundochanged")
    a = await alice.thing("Alpha")
    b = await alice.thing("Beta")
    applied = await alice.ok(
        "POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": {"set": {"vendor": "Shop"}}}
    )
    await alice.ok("PATCH", f"/api/things/{b['id']}", {"vendor": "Other"})
    status, body, _ = await alice.call("POST", undo_route(applied["edit_id"]))
    assert status == 409 and body["detail"]["code"] == "thing.bulk_edit_changed", body
    assert "Beta" in body["detail"]["message"]
    assert (await get(alice, a))["vendor"] == "Shop", "nothing put back"


async def test_another_workspace_cannot_undo_an_edit(api_database) -> None:
    alice = await member(api_database, "editundoalice")
    bob = await member(api_database, "editundobob")
    a = await alice.thing("Alpha")
    applied = await alice.ok("POST", ROUTE, {"ids": [a["id"]], "edit": {"status": "gone"}})
    status, body, _ = await bob.call("POST", undo_route(applied["edit_id"]))
    assert status == 404 and body["detail"]["code"] == "thing.bulk_edit_not_found", body
    assert (await get(alice, a))["status"] == "gone"


# --- The name template --------------------------------------------------------


async def test_the_name_template_numbers_names_and_labels_each_thing(api_database) -> None:
    alice = await member(api_database, "edittemplate")
    a = await alice.thing("Cable", asset_id=7)
    b = await alice.thing("Plug", asset_id=None)
    c = await alice.thing("Hub", asset_id=12)
    await alice.ok(
        "POST", ROUTE, {"ids": [a["id"], b["id"], c["id"]], "edit": {"name": "#{n} {name} {asset}"}}
    )
    assert (await get(alice, a))["name"] == "#1 Cable 000-007"
    assert (await get(alice, b))["name"] == "#2 Plug", "no label: the name stays tidy"
    assert (await get(alice, c))["name"] == "#3 Hub 000-012"
    # {{ and }} are braces; an unknown placeholder is refused before anything is read.
    await alice.ok("POST", ROUTE, {"ids": [a["id"]], "edit": {"name": "{{{n}}}"}})
    assert (await get(alice, a))["name"] == "{1}"
    status, body, _ = await alice.call(
        "POST", ROUTE, {"ids": [a["id"]], "edit": {"name": "{size}"}}
    )
    assert status == 422, body


# --- Tags --------------------------------------------------------------------


async def test_tags_are_added_and_removed_whatever_their_case_and_the_others_stay(
    api_database,
) -> None:
    alice = await member(api_database, "edittags")
    a = await alice.thing("Drill", tags=["Tools", "red"])
    b = await alice.thing("Saw", tags=["blue"])
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "ids": [a["id"], b["id"]],
            "edit": {"add_tags": ["tools"], "remove_tags": ["RED", "green"]},
        },
    )
    assert body["changing"] == 2
    assert (await get(alice, a))["tags"] == ["Tools"], "had tools already; red removed"
    # The workspace's tag, as it spells it.
    assert sorted((await get(alice, b))["tags"]) == ["Tools", "blue"]
    updated = [p for kind, p in await history(api_database, a["id"]) if kind == "updated"]
    assert updated[-1]["tags"] == {"added": [], "removed": ["red"]}


async def test_a_thing_that_needs_nothing_is_unchanged_and_writes_no_history(api_database) -> None:
    alice = await member(api_database, "editunchanged")
    a = await alice.thing("Drill", tags=["tools"], vendor="Shop")
    b = await alice.thing("Saw")
    body = await alice.ok(
        "POST",
        ROUTE,
        {"ids": [a["id"], b["id"]], "edit": {"add_tags": ["tools"], "set": {"vendor": "Shop"}}},
    )
    assert (body["changing"], body["unchanged"]) == (1, 1)
    assert [row["id"] for row in body["rows"]] == [b["id"]]
    assert [kind for kind, _ in await history(api_database, a["id"])] == ["created"]


# --- Class fields: only the classes all of them carry --------------------------


async def test_class_fields_are_offered_and_taken_only_for_classes_all_of_them_carry(
    api_database,
) -> None:
    alice = await member(api_database, "editclasses")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "number"}]}
    )
    rack = await alice.ok(
        "POST", "/api/classes", {"name": "Rack", "fields": [{"name": "Row", "type": "text"}]}
    )
    ram, row = server["fields"][0]["id"], rack["fields"][0]["id"]
    a = await alice.thing("Alpha", class_ids=[server["id"], rack["id"]])
    b = await alice.thing("Beta", class_ids=[server["id"]])
    ids = [a["id"], b["id"]]
    dry = await alice.ok("POST", ROUTE, {"ids": ids, "dry_run": True})
    assert [cls["name"] for cls in dry["summary"]["classes"]] == ["Server"]
    assert [item["id"] for item in dry["summary"]["classes"][0]["fields"]] == [ram]

    # Rack's field: Beta does not carry it, so the edit is refused whole.
    edit = {"field_values": [{"field_id": ram, "value": "32"}, {"field_id": row, "value": "B"}]}
    dry = await alice.ok("POST", ROUTE, {"ids": ids, "edit": edit, "dry_run": True})
    assert [(one["id"], one["code"]) for one in dry["conflicts"]] == [
        (b["id"], "thing.field_not_applicable")
    ]
    status, body, _ = await alice.call("POST", ROUTE, {"ids": ids, "edit": edit})
    assert status in (400, 409, 422) and body["detail"]["code"] == "thing.field_not_applicable"
    assert field_value(await get(alice, a), ram) is None

    await alice.ok(
        "POST", ROUTE, {"ids": ids, "edit": {"field_values": [{"field_id": ram, "value": "32"}]}}
    )
    assert field_value(await get(alice, a), ram) == field_value(await get(alice, b), ram) == "32"
    changed = [p for kind, p in await history(api_database, b["id"]) if kind == "fields_changed"]
    assert changed[-1]["changes"] == [
        {
            "class": {"id": server["id"], "name": "Server"},
            "field": "RAM",
            "type": "number",
            "from": None,
            "to": "32",
        }
    ]
    # A value a number field cannot hold is refused before anything is read.
    status, body, _ = await alice.call(
        "POST", ROUTE, {"ids": ids, "edit": {"field_values": [{"field_id": ram, "value": "lots"}]}}
    )
    assert status in (400, 422) and body["detail"]["code"] == "thing.invalid_number", body


async def test_a_field_following_a_column_takes_the_new_value_as_a_single_edit_does(
    api_database,
) -> None:
    alice = await member(api_database, "editfollow")
    cls = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Asset",
            "fields": [{"name": "Value now", "type": "number", "follows": {"column": "price"}}],
        },
    )
    now_value = cls["fields"][0]["id"]
    a = await alice.thing("Drill", class_ids=[cls["id"]])
    await alice.ok(
        "POST", ROUTE, {"ids": [a["id"]], "edit": {"set": {"price": "30.00", "currency": "EUR"}}}
    )
    assert field_value(await get(alice, a), now_value) == "30"


# --- Select all N: the search, found again -----------------------------------


async def test_an_edit_by_search_takes_every_thing_found_but_those_let_go(api_database) -> None:
    alice = await member(api_database, "editsearch")
    bob = await member(api_database, "editsearchbob")
    cables = [await alice.thing(f"Cable {n}") for n in range(5)]
    lamp = await alice.thing("Lamp")
    bobs = await bob.thing("Cable of Bob")
    payload = {
        "search": {"q": "cable"},
        "exclude_ids": [cables[2]["id"]],
        "count": 4,
        "edit": {"set": {"vendor": "Shop"}},
    }
    dry = await alice.ok("POST", ROUTE, {**payload, "dry_run": True})
    assert dry["count"] == 4 and dry["changing"] == 4
    body = await alice.ok("POST", ROUTE, payload)
    assert body["changing"] == 4
    assert [(await get(alice, c))["vendor"] for c in cables] == [
        "Shop",
        "Shop",
        None,
        "Shop",
        "Shop",
    ]
    assert (await get(alice, lamp))["vendor"] is None
    assert (await bob.ok("GET", f"/api/things/{bobs['id']}"))["vendor"] is None

    # One more found than the page said: nothing changed, the count now said.
    await alice.thing("Cable 9")
    status, body, _ = await alice.call(
        "POST", ROUTE, {**payload, "edit": {"set": {"vendor": "Other"}}}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_count_changed", body
    assert body["detail"]["params"]["count"] == 5
    assert (await get(alice, cables[0]))["vendor"] == "Shop"


async def test_another_workspaces_things_cannot_be_named(api_database) -> None:
    alice = await member(api_database, "editforeign")
    bob = await member(api_database, "editforeignbob")
    mine = await alice.thing("Mine")
    theirs = await bob.thing("Theirs")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"ids": [mine["id"], theirs["id"]], "edit": {"status": "gone"}}
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found", body
    assert (await get(alice, mine))["status"] == "owned"
    assert (await bob.ok("GET", f"/api/things/{theirs['id']}"))["status"] == "owned"


# --- Set-based: the statements do not grow with the Things --------------------


async def test_the_statements_an_edit_sends_do_not_grow_with_the_things_it_changes(
    api_database,
) -> None:
    sent = {}
    for n in (4, 16):
        alice = await member(api_database, f"editstatements{n}")
        cls = await alice.ok(
            "POST", "/api/classes", {"name": "Kit", "fields": [{"name": "Size", "type": "text"}]}
        )
        size = cls["fields"][0]["id"]
        for i in range(n):
            await alice.thing(f"Item {i}", class_ids=[cls["id"]], tags=["a"] if i % 2 else [])
        payload = {
            "search": {"q": "item"},
            "count": n,
            "edit": {
                "name": "{name} {n}",
                "status": "wanted",
                "set": {"vendor": "Shop"},
                "add_tags": ["b"],
                "remove_tags": ["a"],
                "field_values": [{"field_id": size, "value": "L"}],
            },
        }
        # Whatever the route reads once per process is read before counting.
        await alice.ok("POST", ROUTE, {**payload, "dry_run": True})
        with statements() as seen:
            body = await alice.ok("POST", ROUTE, payload)
        assert body["changing"] == n, body
        sent[n] = len(seen)
        with statements() as seen:
            await alice.ok("POST", undo_route(body["edit_id"]))
        sent[f"undo{n}"] = len(seen)
    assert sent[4] == sent[16] and sent["undo4"] == sent["undo16"], sent


async def test_an_undo_makes_a_tag_deleted_since_again_where_it_was(api_database) -> None:
    alice = await member(api_database, "undotag")

    async def tags() -> dict[str, dict]:
        return {tag["name"]: tag for tag in await alice.ok("GET", "/api/things/tags")}

    top = await alice.ok("POST", "/api/things/tags", {"name": "Top"})
    middle = await alice.ok("POST", "/api/things/tags", {"name": "Middle", "parent_id": top["id"]})
    low = await alice.ok(
        "POST",
        "/api/things/tags",
        {"name": "A low one", "parent_id": middle["id"], "icon": "star", "color": "red"},
    )
    bolt = await alice.thing("Bolt", tags=["A low one", "Middle"])
    edit = await alice.ok(
        "POST",
        "/api/things:bulk-edit",
        {"ids": [bolt["id"]], "edit": {"remove_tags": ["A low one", "Middle"]}},
    )
    await alice.ok("DELETE", f"/api/things/tags/{low['id']}")
    await alice.ok("DELETE", f"/api/things/tags/{middle['id']}")
    assert set(await tags()) == {"Top"}

    await alice.ok("POST", f"/api/things:bulk-edit/{edit['edit_id']}/undo")

    now = await tags()
    assert now["Middle"]["parent_id"] == top["id"]
    assert (now["A low one"]["parent_id"], now["A low one"]["icon"], now["A low one"]["color"]) == (
        now["Middle"]["id"],
        "star",
        "red",
    )
    thing = await alice.ok("GET", f"/api/things/{bolt['id']}")
    assert sorted(thing["tags"]) == ["A low one", "Middle"]


async def test_tags_an_edit_adds_stop_at_what_a_thing_can_carry(api_database) -> None:
    alice = await member(api_database, "edittagsmax")
    full = await alice.thing("Full", tags=[f"t{n}" for n in range(32)])
    room = await alice.thing("Room", tags=["t0"])
    ids = [full["id"], room["id"]]
    status, body, _ = await alice.call("POST", ROUTE, {"ids": ids, "edit": {"add_tags": ["one"]}})
    assert (status, body["detail"]["code"]) == (409, "thing.bulk_edit_tags_too_many"), body
    assert (await get(alice, room))["tags"] == ["t0"], "all of them or none"
    # One out, one in: still 32.
    await alice.ok(
        "POST", ROUTE, {"ids": ids, "edit": {"add_tags": ["one"], "remove_tags": ["t0"]}}
    )
    assert len((await get(alice, full))["tags"]) == 32


async def test_an_edit_by_search_takes_only_so_many_things(api_database, monkeypatch) -> None:
    monkeypatch.setattr("app.application.things.bulk_edit.BULK_SEARCH_MAX", 2)
    alice = await member(api_database, "editsearchmax")
    for number in range(3):
        await alice.thing(f"Lamp {number}")
    edit = {"edit": {"status": "gone"}}
    three = {"search": {"q": "name:lamp"}, "count": 3, **edit}
    status, body, _ = await alice.call("POST", ROUTE, three)
    assert (status, body["detail"]["code"]) == (400, "thing.bulk_too_many"), body
    await alice.ok("POST", ROUTE, {"search": {"q": 'name:"lamp 1"'}, "count": 1, **edit})


async def test_a_thing_deleted_after_the_edit_was_planned_refuses_the_edit_whole(
    api_database, monkeypatch
) -> None:
    alice = await member(api_database, "editdeleted")
    a, b = await alice.thing("Alpha"), await alice.thing("Beta")

    async def delete_alpha() -> None:
        await alice.ok("DELETE", f"/api/things/{a['id']}")

    change_before_the_lock(monkeypatch, delete_alpha)
    status, body, _ = await alice.call(
        "POST", ROUTE, {"ids": [a["id"], b["id"]], "edit": {"status": "gone"}}
    )
    assert (status, body["detail"]["code"]) == (404, "thing.not_found"), body
    assert (await get(alice, b))["status"] == "owned"
