"""One action over every Thing a search finds (``POST /things:bulk-search``):
"Select all 312" on the Things page, less the Things let go, all together.

The search is found again as the action is applied, under the tree lock: a
count other than the page's (the list changed meanwhile) changes nothing and
answers 409 with the count now. One Thing refused fails the action whole
and nothing is changed; the Things left out, and another workspace's, are
never touched; the files of the Things deleted leave the disk only once the
action is committed."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event, select
from sqlalchemy.engine import Engine

from db.models import Thing, ThingEvent
from tests.files_support import PDF
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUTE = "/api/things:bulk-search"


async def parent_of(alice, thing: dict) -> str | None:
    return (await alice.ok("GET", f"/api/things/{thing['id']}"))["parent_id"]


async def names(alice, **query) -> list[str]:
    page = await alice.ok("GET", "/api/things", limit=200, **query)
    return sorted(item["name"] for item in page["items"])


async def test_a_move_by_search_moves_every_thing_found_but_the_ones_left_out(api_database) -> None:
    alice = await member(api_database, "searchmove")
    bob = await member(api_database, "searchmovebob")
    shelf = await alice.thing("Shelf")
    cables = [await alice.thing(f"Cable {n}") for n in range(1, 6)]
    lamp = await alice.thing("Lamp")
    bobs = await bob.thing("Cable of Bob")
    # The page found 5, the user let Cable 3 go: 4 to move.
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "move",
            "search": {"q": "cable"},
            "exclude_ids": [cables[2]["id"]],
            "count": 4,
            "parent_id": shelf["id"],
        },
    )
    assert body == {"count": 4, "done": 4, "unchanged": 0}
    assert await names(alice, parent_id=shelf["id"]) == ["Cable 1", "Cable 2", "Cable 4", "Cable 5"]
    assert await parent_of(alice, cables[2]) is None, "the one left out stays"
    assert await parent_of(alice, lamp) is None, "the one the search does not find stays"
    assert (await bob.ok("GET", f"/api/things/{bobs['id']}"))["parent_id"] is None
    # Recorded as a move of each, as the single route records it.
    events = await alice.ok("GET", f"/api/things/{cables[0]['id']}/events")
    assert events["items"][0]["event_type"] == "moved"


async def test_a_search_that_finds_another_count_now_changes_nothing_and_says_the_count(
    api_database,
) -> None:
    alice = await member(api_database, "searchchanged")
    for n in range(3):
        await alice.thing(f"Drill {n}")
    # The page said 3; one more was added meanwhile.
    await alice.thing("Drill 3")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "drill"}, "count": 3, "status": "gone"}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_count_changed", body
    assert body["detail"]["params"]["count"] == 4
    assert "4" in body["detail"]["message"]
    assert await names(alice, status="gone") == [], "nothing changed"
    # Asked again with the count now: all four.
    body = await alice.ok(
        "POST", ROUTE, {"action": "status", "search": {"q": "drill"}, "count": 4, "status": "gone"}
    )
    assert body == {"count": 4, "done": 4, "unchanged": 0}
    assert await names(alice, status="gone") == ["Drill 0", "Drill 1", "Drill 2", "Drill 3"]


async def test_one_removed_meanwhile_is_a_changed_count_too(api_database) -> None:
    alice = await member(api_database, "searchremoved")
    keys = [await alice.thing(f"Key {n}") for n in range(3)]
    await alice.ok("DELETE", f"/api/things/{keys[0]['id']}")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "key"}, "count": 3, "status": "gone"}
    )
    assert status == 409 and body["detail"]["params"]["count"] == 2, body


async def test_one_thing_refused_fails_the_whole_action_and_nothing_is_changed(
    api_database,
) -> None:
    alice = await member(api_database, "searchonetx")
    # Found in name order: Amp first, then Box, which cannot go into itself.
    amp = await alice.thing("Amp")
    box = await alice.thing("Box")
    status, body, _ = await alice.call(
        "POST",
        ROUTE,
        {"action": "move", "search": {}, "count": 2, "parent_id": box["id"]},
    )
    assert status == 409 and body["detail"]["code"] == "thing.move_cycle", body
    assert body["detail"]["message"].startswith("“Box”: "), body
    assert await parent_of(alice, amp) is None, "Amp, moved before Box failed, is back where it was"
    events = await alice.ok("GET", f"/api/things/{amp['id']}/events")
    assert [one["event_type"] for one in events["items"]] == ["created"]


async def test_a_status_by_search_reads_the_filters_as_the_things_page_does(api_database) -> None:
    alice = await member(api_database, "searchfilters")
    garage = await alice.thing("Garage")
    inside = await alice.thing("Saw", parent_id=garage["id"])
    wanted = await alice.thing("Sander", parent_id=garage["id"], status="wanted")
    outside = await alice.thing("Ladder")
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "status",
            "search": {"within": garage["id"], "status": ["owned"]},
            "count": 1,
            "status": "gone",
        },
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    got = {
        thing["name"]: (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"]
        for thing in (inside, wanted, outside, garage)
    }
    assert got == {"Saw": "gone", "Sander": "wanted", "Ladder": "owned", "Garage": "owned"}


async def test_a_class_by_search_counts_the_ones_that_carry_it_already_as_unchanged(
    api_database,
) -> None:
    alice = await member(api_database, "searchclass")
    server = await alice.ok("POST", "/api/classes", {"name": "Server", "fields": []})
    one = await alice.thing("Rack A")
    two = await alice.thing("Rack B")
    await alice.ok("POST", f"/api/things/{two['id']}/classes", {"class_id": server["id"]})
    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "class", "search": {"q": "rack"}, "count": 2, "class_id": server["id"]},
    )
    assert body == {"count": 2, "done": 1, "unchanged": 1}
    for thing in (one, two):
        got = await alice.ok("GET", f"/api/things/{thing['id']}")
        assert [cls["name"] for cls in got["classes"]] == ["Server"]
    # A class the workspace does not have fails it whole.
    status, body, _ = await alice.call(
        "POST",
        ROUTE,
        {"action": "class", "search": {"q": "rack"}, "count": 2, "class_id": str(uuid4())},
    )
    assert status == 404 and body["detail"]["code"] == "class.not_found", body


def _stored(store, file_id: str) -> list[Path]:
    return sorted(store.root.glob(f"*/{UUID(file_id).hex}.*"))


async def test_a_delete_by_search_takes_a_subtree_found_with_it_and_its_files_after_the_commit(
    api_database, storage
) -> None:
    alice = await member(api_database, "searchdelete")
    store = storage["store"]
    box = await alice.thing("Old box")
    inner = await alice.thing("Old cable", parent_id=box["id"])
    keep = await alice.thing("New cable")
    status, manual = await alice.upload(
        f"/api/things/{inner['id']}/documents", PDF, "manual.pdf", kind="manual"
    )
    assert status == 201, manual
    assert _stored(store, manual["id"])

    # Without saying what happens to what the box holds: refused whole, nothing deleted.
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "delete", "search": {"q": "old"}, "count": 2}
    )
    assert status == 409 and body["detail"]["code"] == "thing.has_children", body
    assert await names(alice) == ["New cable", "Old box", "Old cable"]
    assert _stored(store, manual["id"]), "a refused action leaves the files"

    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "delete", "search": {"q": "old"}, "count": 2, "children": "delete_subtree"},
    )
    assert body == {"count": 2, "done": 2, "unchanged": 0}
    assert await names(alice) == ["New cable"]
    assert _stored(store, manual["id"]) == []
    assert (await alice.ok("GET", f"/api/things/{keep['id']}"))["name"] == "New cable"


async def test_a_thing_left_out_inside_a_deleted_one_is_never_deleted_with_it(api_database) -> None:
    alice = await member(api_database, "searchdeleteleftout")
    shelf = await alice.thing("Shelf")
    box = await alice.thing("Old box", parent_id=shelf["id"])
    keepsake = await alice.thing("Old keepsake", parent_id=box["id"])
    by_search = {"action": "delete", "search": {"q": "old"}, "exclude_ids": [keepsake["id"]]}

    # Deleting the box with all it holds would take the keepsake let go: refused whole.
    status, body, _ = await alice.call(
        "POST", ROUTE, {**by_search, "count": 1, "children": "delete_subtree"}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_left_out_inside", body
    assert "Old keepsake" in body["detail"]["message"] and "Old box" in body["detail"]["message"]
    assert await names(alice) == ["Old box", "Old keepsake", "Shelf"]

    # What the box holds moves up, the keepsake with it: it stays, in the shelf.
    body = await alice.ok("POST", ROUTE, {**by_search, "count": 1, "children": "move_to_parent"})
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    assert await names(alice) == ["Old keepsake", "Shelf"]
    assert await parent_of(alice, keepsake) == shelf["id"]


async def test_a_refused_delete_by_search_removes_no_file_of_a_thing_deleted_before_the_refusal(
    api_database, storage
) -> None:
    alice = await member(api_database, "searchdeletefiles")
    store = storage["store"]
    # "A lamp" is deleted first, then "B shelf" holds something and refuses.
    lamp = await alice.thing("A lamp")
    shelf = await alice.thing("B shelf")
    await alice.thing("Vase", parent_id=shelf["id"])
    status, manual = await alice.upload(
        f"/api/things/{lamp['id']}/documents", PDF, "lamp.pdf", kind="manual"
    )
    assert status == 201, manual
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "delete", "search": {"top_level": True}, "count": 2}
    )
    assert status == 409 and body["detail"]["message"].startswith("“B shelf”: "), body
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["name"] == "A lamp"
    assert _stored(store, manual["id"]), "the lamp's file is still there"


async def test_a_request_by_search_is_checked_before_anything_is_found(api_database) -> None:
    alice = await member(api_database, "searchrefused")
    garage = await alice.thing("Garage")
    cases = [
        ({"action": "status", "search": {}, "count": 0, "status": "gone"}, 422, None),
        (
            {"action": "status", "search": {}, "count": 1, "status": "gone", "ids": [garage["id"]]},
            422,
            None,
        ),
        (
            {
                "action": "status",
                "search": {"parent_id": garage["id"], "top_level": True},
                "count": 1,
                "status": "gone",
            },
            400,
            "thing.filter_conflict",
        ),
        (
            {"action": "status", "search": {"q": "(("}, "count": 1, "status": "gone"},
            422,
            "thing.query_invalid",
        ),
        (
            {
                "action": "status",
                "search": {},
                "count": 1,
                "status": "gone",
                "exclude_ids": [garage["id"], garage["id"]],
            },
            422,
            None,
        ),
        (
            {"action": "move", "search": {}, "count": 1, "parent_id": str(uuid4())},
            404,
            "thing.parent_not_found",
        ),
    ]
    for payload, expected, code in cases:
        status, body, _ = await alice.call("POST", ROUTE, payload)
        assert status == expected, (payload, body)
        if code:
            assert body["detail"]["code"] == code, body
    assert (await alice.ok("GET", f"/api/things/{garage['id']}"))["status"] == "owned"


async def test_another_workspaces_ids_reach_nothing_as_absent_ones(api_database) -> None:
    alice = await member(api_database, "searchforeign")
    bob = await member(api_database, "searchforeignbob")
    lamp = await alice.thing("Lamp")
    shed = await bob.thing("Shed")
    rake = await bob.thing("Rake", parent_id=shed["id"])
    bobs_class = await bob.ok("POST", "/api/classes", {"name": "Garden"})
    # B's place as the search's place finds nothing in A: a count of 1 is refused with 0.
    for search in ({"within": shed["id"]}, {"parent_id": shed["id"]}):
        status, body, _ = await alice.call(
            "POST", ROUTE, {"action": "status", "search": search, "count": 1, "status": "gone"}
        )
        assert status == 409 and body["detail"]["params"]["count"] == 0, (search, body)
    # B's place as where they go, and B's class, as absent ones.
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "move", "search": {}, "count": 1, "parent_id": shed["id"]}
    )
    assert status == 404 and body["detail"]["code"] == "thing.parent_not_found", body
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "class", "search": {}, "count": 1, "class_id": bobs_class["id"]}
    )
    assert status == 404 and body["detail"]["code"] == "class.not_found", body
    # B's Thing left out changes nothing of the count: A's one Thing is marked.
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "status",
            "search": {},
            "exclude_ids": [rake["id"]],
            "count": 1,
            "status": "gone",
        },
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["status"] == "gone"
    assert (await bob.ok("GET", f"/api/things/{rake['id']}"))["status"] == "owned"
    assert (await bob.ok("GET", f"/api/things/{rake['id']}"))["parent_id"] == shed["id"]


async def test_more_than_the_limit_is_refused_whole(api_database, monkeypatch) -> None:
    from app.application.things import bulk_search

    monkeypatch.setattr(bulk_search, "BULK_SEARCH_MAX", 2)
    alice = await member(api_database, "searchmany")
    for n in range(3):
        await alice.thing(f"Bolt {n}")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "bolt"}, "count": 2, "status": "gone"}
    )
    assert status == 400 and body["detail"]["code"] == "thing.bulk_too_many", body
    # Nor is what they hold counted for one.
    status, body, _ = await alice.call(
        "POST", "/api/things:inside", {"search": {"q": "bolt"}, "status": "gone"}
    )
    assert status == 400 and body["detail"]["code"] == "thing.bulk_too_many", body
    assert await names(alice, status="gone") == []


# --- The action's writes: one set, not a loop over the Things -----------------


@contextmanager
def statements() -> Iterator[list[str]]:
    """Every SQL statement sent while the block runs."""

    sent: list[str] = []

    def note(_conn, _cursor, statement, _parameters, _context, _executemany) -> None:
        sent.append(statement)

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield sent
    finally:
        event.remove(Engine, "before_cursor_execute", note)


async def _history(api_database, thing_id: str) -> list[tuple[str, dict]]:
    """A Thing's History as stored, newest last; a deleted Thing's too."""

    async with api_database.session_factory() as db:
        rows = await db.execute(
            select(ThingEvent.event_type, ThingEvent.payload)
            .where(ThingEvent.thing_id == UUID(thing_id))
            .order_by(ThingEvent.created_at, ThingEvent.id)
        )
        return [(kind, payload) for kind, payload in rows]


async def _set_up(alice, action: str, n: int) -> dict:
    """``n`` Things "Item …" for ``action``, shaped so each Thing takes every
    path the action has: some inside a box, some carrying the class already,
    each box holding one Thing the search does not find."""

    if action == "class":
        # Its fields filled, a field that follows one of them, the class it extends.
        kind = await alice.ok(
            "POST",
            "/api/classes",
            {"name": "Kind", "fields": [{"name": "Origin", "type": "text", "default": "EU"}]},
        )
        cls = await alice.ok(
            "POST",
            "/api/classes",
            {
                "name": "Tool",
                "parent_id": kind["id"],
                "name_template": "{class} {Size}",
                "fields": [
                    {"name": "Size", "type": "text", "default": "M"},
                    {"name": "Paid", "type": "number", "follows": {"column": "price"}},
                ],
            },
        )
        size = cls["fields"][0]["id"]
        label = await alice.ok(
            "POST",
            "/api/classes",
            {
                "name": "Label",
                "fields": [{"name": "Printed", "type": "text", "follows": {"field_id": size}}],
            },
        )
        for i in range(n):
            await alice.thing(
                f"Item {i}",
                class_ids=[cls["id"]] if i % 3 == 0 else [label["id"]],
                price="5.00",
                currency="EUR",
            )
        return {"action": "class", "class_id": cls["id"]}
    if action == "move":
        shelf = await alice.thing("Shelf")
        box = await alice.thing("Box")
        for i in range(n):
            await alice.thing(f"Item {i}", parent_id=box["id"] if i % 2 else None)
        return {"action": "move", "parent_id": shelf["id"]}
    if action.startswith("delete"):
        for i in range(n):
            item = await alice.thing(f"Item {i}")
            await alice.thing(f"Inner {i}", parent_id=item["id"])
        return {"action": "delete", "children": action.split(":")[1]}
    for i in range(n):
        item = await alice.thing(f"Item {i}", status="wanted" if i % 2 else "owned")
        if action == "status:inside":
            await alice.thing(f"Inner {i}", parent_id=item["id"])
    return {"action": "status", "status": "gone", "inside": action == "status:inside"}


@pytest.mark.parametrize(
    "action",
    ["status", "status:inside", "class", "move", "delete:move_to_parent", "delete:delete_subtree"],
)
async def test_the_statements_an_action_sends_do_not_grow_with_the_things_it_changes(
    api_database, action
) -> None:
    """The tree lock is held while the action writes: a statement per Thing
    holds it for seconds over thousands. 4 Things or 16, the same statements."""

    sent = {}
    for n in (4, 16):
        alice = await member(api_database, f"statements{n}")
        payload = await _set_up(alice, action, n)
        payload |= {"search": {"q": "item"}, "count": n}
        # Whatever the route reads once per process is read before counting.
        status, _body, _ = await alice.call("POST", ROUTE, {**payload, "count": n + 1})
        assert status == 409
        with statements() as seen:
            body = await alice.ok("POST", ROUTE, payload)
        assert body["count"] == n, body
        sent[n] = len(seen)
    assert sent[4] == sent[16], sent


async def test_every_thing_changed_gets_its_own_history_entry(api_database) -> None:
    alice = await member(api_database, "searchhistory")
    shelf = await alice.thing("Shelf")
    server_class = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "Bay", "type": "item"}]}
    )
    bay = server_class["fields"][0]["id"]
    rack = await alice.ok("POST", "/api/classes", {"name": "Rack"})
    server = await alice.thing("Server", class_ids=[server_class["id"], rack["id"]])
    in_bay = await alice.thing("Disk A", parent_id=server["id"], slot_field_id=bay)
    loose = await alice.thing("Disk B")
    on_shelf = await alice.thing("Disk C", parent_id=shelf["id"])

    # Into the shelf: two move, one is there already; the one in the bay leaves it.
    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "move", "search": {"q": "disk"}, "count": 3, "parent_id": shelf["id"]},
    )
    assert body == {"count": 3, "done": 3, "unchanged": 0}
    moved = (await _history(api_database, in_bay["id"]))[-1]
    assert moved[0] == "moved"
    assert moved[1]["from"]["name"] == "Server" and moved[1]["to"]["name"] == "Shelf"
    assert moved[1]["slot"]["from"]["name"] == "Bay" and moved[1]["slot"]["to"] is None
    assert (await alice.ok("GET", f"/api/things/{in_bay['id']}"))["slot"] is None
    cleared = (await _history(api_database, server["id"]))[-1]
    assert cleared[0] == "slot_cleared" and cleared[1]["child"]["name"] == "Disk A"
    assert (await _history(api_database, loose["id"]))[-1][1]["from"] is None
    assert [kind for kind, _ in await _history(api_database, on_shelf["id"])] == ["created"]

    # Each marked one says from what; one marked already writes nothing.
    await alice.ok("PATCH", f"/api/things/{loose['id']}", {"status": "gone"})
    body = await alice.ok(
        "POST", ROUTE, {"action": "status", "search": {"q": "disk"}, "count": 3, "status": "gone"}
    )
    assert body["count"] == 3
    for thing in (in_bay, on_shelf):
        kind, payload = (await _history(api_database, thing["id"]))[-1]
        assert (kind, payload["from"], payload["to"]) == ("status_changed", "owned", "gone")
    assert [kind for kind, _ in await _history(api_database, loose["id"])].count(
        "status_changed"
    ) == 1

    # A class: each Thing that did not carry it records it, after its other classes.
    tool = await alice.ok("POST", "/api/classes", {"name": "Tool"})
    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "class", "search": {"q": "server"}, "count": 1, "class_id": tool["id"]},
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    got = await alice.ok("GET", f"/api/things/{server['id']}")
    assert [cls["name"] for cls in got["classes"]] == ["Server", "Rack", "Tool"]
    kind, payload = (await _history(api_database, server["id"]))[-1]
    assert (kind, payload["class"]["name"]) == ("class_applied", "Tool")


async def test_a_delete_by_search_records_each_thing_and_moves_what_it_held_to_the_nearest_kept(
    api_database,
) -> None:
    alice = await member(api_database, "searchdeletehistory")
    room = await alice.thing("Room")
    crate = await alice.thing("Old crate", parent_id=room["id"])
    tray = await alice.thing("Old tray", parent_id=crate["id"])
    screws = await alice.thing("Screws", parent_id=tray["id"])
    nails = await alice.thing("Nails", parent_id=crate["id"])

    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "delete", "search": {"q": "old"}, "count": 2, "children": "move_to_parent"},
    )
    assert body == {"count": 2, "done": 2, "unchanged": 0}
    # Both held Things move up past the deleted crate and tray, into the room.
    assert await names(alice, parent_id=room["id"]) == ["Nails", "Screws"]
    for thing, held_by in ((screws, "Old tray"), (nails, "Old crate")):
        kind, payload = (await _history(api_database, thing["id"]))[-1]
        assert kind == "moved" and payload["reason"] == "parent_deleted"
        assert (payload["from"]["name"], payload["to"]["name"]) == (held_by, "Room")
    for thing in (crate, tray):
        kind, payload = (await _history(api_database, thing["id"]))[-1]
        assert kind == "deleted" and payload["children"] == "move_to_parent", payload
    room_history = await _history(api_database, room["id"])
    assert [
        payload["child"]["name"] for kind, payload in room_history if kind == "child_deleted"
    ] == ["Old crate"], "the room lost the crate; the tray was inside the crate"

    # With all it holds: each found Thing says how many went with it.
    box = await alice.thing("Old box")
    bag = await alice.thing("Old bag", parent_id=box["id"])
    await alice.thing("Coin", parent_id=bag["id"])
    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "delete", "search": {"q": "old"}, "count": 2, "children": "delete_subtree"},
    )
    assert body == {"count": 2, "done": 2, "unchanged": 0}
    assert await names(alice, q="coin") == []
    counts = {
        thing["name"]: (await _history(api_database, thing["id"]))[-1][1]["deleted_descendants"]
        for thing in (box, bag)
    }
    assert counts == {"Old box": 2, "Old bag": 1}


async def test_a_failure_after_the_first_write_leaves_nothing_changed(
    api_database, monkeypatch
) -> None:
    """All or nothing: the statuses are written, then the History fails."""

    from app.application import errors
    from app.application.things import set_based

    alice = await member(api_database, "searchmidway")
    lamps = [await alice.thing(f"Lamp {n}") for n in range(3)]

    async def broken(*_args, **_kwargs) -> None:
        raise errors.thing_not_found()

    monkeypatch.setattr(set_based, "add_events", broken)
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "lamp"}, "count": 3, "status": "gone"}
    )
    assert status == 404, body
    for lamp in lamps:
        assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["status"] == "owned"
        assert [kind for kind, _ in await _history(api_database, lamp["id"])] == ["created"]


def _without_ids(value):
    if isinstance(value, dict):
        return {key: _without_ids(item) for key, item in value.items() if key != "id"}
    if isinstance(value, list):
        return [_without_ids(item) for item in value]
    return value


async def _written(api_database, things: dict[str, str], act) -> list[tuple]:
    """The History rows ``act`` writes for ``things`` (name → id), ids left out."""

    names = {UUID(thing_id): name for name, thing_id in things.items()}

    async def rows():
        async with api_database.session_factory() as db:
            return list(
                await db.execute(
                    select(
                        ThingEvent.id,
                        ThingEvent.thing_id,
                        ThingEvent.event_type,
                        ThingEvent.payload,
                    ).where(ThingEvent.thing_id.in_(names))
                )
            )

    before = {row.id for row in await rows()}
    await act()
    return sorted(
        (
            (
                names[row.thing_id],
                row.event_type,
                json.dumps(_without_ids(row.payload), sort_keys=True),
            )
            for row in await rows()
            if row.id not in before
        ),
    )


async def _shape(alice) -> dict[str, str]:
    """A room holding a server with a bay (a slot) the disk fills, a crate
    holding nails, a shelf and a lamp; the disk, the crate and the lamp carry
    a class already."""

    rack = await alice.ok("POST", "/api/classes", {"name": "Rack"})
    server_class = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "Bay", "type": "item"}]}
    )
    await alice.ok("POST", "/api/classes", {"name": "Tool"})
    room = await alice.thing("Room")
    server = await alice.thing("Server", parent_id=room["id"], class_ids=[server_class["id"]])
    disk = await alice.thing(
        "Disk",
        parent_id=server["id"],
        slot_field_id=server_class["fields"][0]["id"],
        class_ids=[rack["id"]],
    )
    crate = await alice.thing("Crate", parent_id=room["id"], class_ids=[rack["id"]])
    nails = await alice.thing("Nails", parent_id=crate["id"])
    shelf = await alice.thing("Shelf")
    lamp = await alice.thing("Lamp", parent_id=room["id"], class_ids=[rack["id"]])
    return {thing["name"]: thing["id"] for thing in (room, server, disk, crate, nails, shelf, lamp)}


SINGLE_AND_BY_SEARCH = {
    "move out of a slot elsewhere": ("Disk", "move", {"parent_id": "Shelf"}),
    "move out of a slot, same parent": ("Disk", "move", {"parent_id": "Server"}),
    "move to the top level": ("Lamp", "move", {"parent_id": None}),
    "status": ("Lamp", "status", {"status": "gone"}),
    "status with what it holds": ("Room", "status", {"status": "gone", "inside": True}),
    "class": ("Lamp", "class", {"class_name": "Tool"}),
    "delete a leaf": ("Lamp", "delete", {}),
    "delete, what it held moves up": ("Crate", "delete", {"children": "move_to_parent"}),
    "delete with all it holds": ("Crate", "delete", {"children": "delete_subtree"}),
}


@pytest.mark.parametrize("case", list(SINGLE_AND_BY_SEARCH))
async def test_a_thing_changed_by_search_gets_the_history_the_single_route_writes(
    api_database, case
) -> None:
    """The set-based change writes the single routes' History a second time:
    the same Thing, changed alone and by search, records the same rows."""

    name, action, args = SINGLE_AND_BY_SEARCH[case]
    written = []
    for by_search in (False, True):
        alice = await member(api_database, f"same{int(by_search)}")
        things = await _shape(alice)
        thing_id = things[name]
        listed = await alice.ok("GET", "/api/classes")
        classes = {cls["name"]: cls["id"] for cls in listed.get("items", listed)}
        if action == "move":
            target = things.get(args["parent_id"])
            single = ("POST", f"/api/things/{thing_id}/move", {"parent_id": target}, {})
            extra = {"parent_id": target}
        elif action == "status":
            inside = args.get("inside", False)
            patch = {"status": args["status"], **({"status_inside": True} if inside else {})}
            single = ("PATCH", f"/api/things/{thing_id}", patch, {})
            extra = {"status": args["status"], **({"inside": True} if inside else {})}
        elif action == "class":
            class_id = classes[args["class_name"]]
            single = ("POST", f"/api/things/{thing_id}/classes", {"class_id": class_id}, {})
            extra = {"class_id": class_id}
        else:
            single = ("DELETE", f"/api/things/{thing_id}", None, dict(args))
            extra = dict(args)
        by_search_payload = {
            "action": action,
            "search": {"q": f'name="{name}"'},
            "count": 1,
            **extra,
        }

        async def act(alice=alice, single=single, payload=by_search_payload, by=by_search):
            if by:
                await alice.ok("POST", ROUTE, payload)
            else:
                method, path, body, query = single
                await alice.ok(method, path, body, **query)

        written.append(await _written(api_database, things, act))
    assert written[0], "the single route wrote History"
    assert written[1] == written[0]


async def test_a_status_by_search_marks_what_they_hold_too_each_naming_its_nearest_found_holder(
    api_database,
) -> None:
    alice = await member(api_database, "searchinside")
    room = await alice.thing("Old room")
    crate = await alice.thing("Old crate", parent_id=room["id"])
    nails = await alice.thing("Nails", parent_id=crate["id"])
    lamp = await alice.thing("Lamp", parent_id=room["id"], status="gone")
    rug = await alice.thing("Rug", parent_id=room["id"])
    search = {"q": "old"}

    # What it changes besides them, counted by the same search as the page asks it.
    counted = await alice.ok("POST", "/api/things:inside", {"search": search, "status": "gone"})
    assert counted == {"count": 2}, "the nails and the rug; the lamp is gone already"
    left_out = await alice.ok(
        "POST",
        "/api/things:inside",
        {"search": search, "exclude_ids": [crate["id"]], "status": "gone"},
    )
    assert left_out == {"count": 1}, "the rug: the crate let go stays as it is, with its nails"

    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "status", "search": search, "count": 2, "status": "gone", "inside": True},
    )
    assert body == {"count": 2, "done": 2, "unchanged": 0}
    for thing, holder in ((nails, "Old crate"), (rug, "Old room")):
        assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"] == "gone"
        kind, payload = (await _history(api_database, thing["id"]))[-1]
        assert kind == "status_changed" and payload["container"]["name"] == holder, payload
    assert [kind for kind, _ in await _history(api_database, lamp["id"])] == ["created"]
    kind, payload = (await _history(api_database, crate["id"]))[-1]
    assert kind == "status_changed" and "container" not in payload, "found itself, not held"


async def test_a_thing_let_go_keeps_its_status_and_so_does_what_it_holds(api_database) -> None:
    alice = await member(api_database, "searchinsideletgo")
    room = await alice.thing("Old room")
    crate = await alice.thing("Old crate", parent_id=room["id"])
    nails = await alice.thing("Nails", parent_id=crate["id"])
    rug = await alice.thing("Rug", parent_id=room["id"])
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "status",
            "search": {"q": "old"},
            "exclude_ids": [crate["id"]],
            "count": 1,
            "status": "gone",
            "inside": True,
        },
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    got = {
        thing["name"]: (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"]
        for thing in (room, crate, nails, rug)
    }
    assert got == {"Old room": "gone", "Old crate": "owned", "Nails": "owned", "Rug": "gone"}
    assert [kind for kind, _ in await _history(api_database, nails["id"])] == ["created"]


async def test_counting_what_a_search_holds_waits_for_no_lock(
    api_database, api_database_url
) -> None:
    """The count only asks "Also mark the N things inside": a Thing held
    locked by another change (a save in progress) does not hold it up."""

    if not api_database_url.startswith("postgresql"):
        pytest.skip("row locks are PostgreSQL's")
    alice = await member(api_database, "searchinsidelock")
    room = await alice.thing("Old room")
    nails = await alice.thing("Nails", parent_id=room["id"])
    async with api_database.session_factory() as other:
        await other.execute(select(Thing.id).where(Thing.id == UUID(nails["id"])).with_for_update())
        counted = await asyncio.wait_for(
            alice.ok("POST", "/api/things:inside", {"search": {"q": "old"}, "status": "gone"}),
            timeout=10,
        )
        await other.rollback()
    assert counted == {"count": 1}
