"""Marking a Thing that holds others: "Also mark the N things inside as gone?".

``PATCH /things/{id}`` with ``status_inside`` and ``POST /things:bulk``'s
status with ``inside`` give everything inside the Thing, at any depth, the
same status in the same transaction, each with a History entry of its own
that says which Thing it went with. ``POST /things:inside`` counts what that
would change, for the question.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.test_bulk_api import outcomes
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _status(alice, thing: dict) -> str:
    return (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"]


async def _status_entries(alice, thing: dict) -> list[dict]:
    events = await alice.ok("GET", f"/api/things/{thing['id']}/events")
    return [item for item in events["items"] if item["event_type"] == "status_changed"]


async def _box(alice, label: str):
    """Box › (Bag › Cable, Lens gone already), Amp wanted; Shelf beside it."""

    box = await alice.thing(f"Box {label}", is_place=True)
    bag = await alice.thing("Bag", parent_id=box["id"])
    cable = await alice.thing("Cable", parent_id=bag["id"])
    lens = await alice.thing("Lens", parent_id=box["id"], status="gone")
    amp = await alice.thing("Amp", parent_id=box["id"], status="wanted")
    shelf = await alice.thing("Shelf")
    return box, bag, cable, lens, amp, shelf


async def test_marking_a_thing_gone_with_what_is_inside_marks_each_one_with_its_own_entry(
    api_database,
) -> None:
    alice = await member(api_database, "insidegone")
    box, bag, cable, lens, amp, shelf = await _box(alice, "1")

    body = await alice.ok(
        "PATCH",
        f"/api/things/{box['id']}",
        {"status": "gone", "status_note": "Sold with the lot", "status_inside": True},
    )
    assert body["status"] == "gone"
    for thing in (box, bag, cable, lens, amp):
        assert await _status(alice, thing) == "gone", thing["name"]
    assert await _status(alice, shelf) == "owned"

    # One entry each, naming the Thing it went with and carrying the note.
    for thing, was in ((bag, "owned"), (cable, "owned"), (amp, "wanted")):
        entries = await _status_entries(alice, thing)
        assert len(entries) == 1, thing["name"]
        payload = entries[0]["payload"]
        assert (payload["from"], payload["to"]) == (was, "gone")
        assert payload["note"] == "Sold with the lot"
        assert payload["container"]["id"] == box["id"]
        assert payload["container"]["name"] == "Box 1"
    # The one gone already has nothing new to say.
    assert await _status_entries(alice, lens) == []
    # The Thing itself has its own entry, as before, and names no container.
    (own,) = await _status_entries(alice, box)
    assert "container" not in own["payload"]


async def test_marking_a_thing_without_status_inside_leaves_what_is_inside_alone(
    api_database,
) -> None:
    alice = await member(api_database, "insidealone")
    box, bag, cable, _lens, amp, _shelf = await _box(alice, "2")

    await alice.ok("PATCH", f"/api/things/{box['id']}", {"status": "gone"})
    assert await _status(alice, box) == "gone"
    assert [await _status(alice, thing) for thing in (bag, cable, amp)] == [
        "owned",
        "owned",
        "wanted",
    ]
    assert await _status_entries(alice, bag) == []


async def test_status_inside_marks_them_owned_or_wanted_back_too(api_database) -> None:
    alice = await member(api_database, "insideback")
    box, bag, cable, lens, amp, _shelf = await _box(alice, "3")

    await alice.ok("PATCH", f"/api/things/{box['id']}", {"status": "wanted", "status_inside": True})
    for thing in (box, bag, cable, lens, amp):
        assert await _status(alice, thing) == "wanted", thing["name"]
    (entry,) = await _status_entries(alice, lens)
    assert (entry["payload"]["from"], entry["payload"]["to"]) == ("gone", "wanted")
    assert await _status_entries(alice, amp) == []


async def test_status_inside_needs_the_status_it_spreads(api_database) -> None:
    alice = await member(api_database, "insidenostatus")
    box, *_ = await _box(alice, "4")
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/{box['id']}", {"name": "Crate", "status_inside": True}
    )
    assert status == 422, body


async def test_a_save_that_fails_after_the_status_marks_nothing_inside(api_database) -> None:
    alice = await member(api_database, "insideatomic")
    box, bag, cable, _lens, _amp, _shelf = await _box(alice, "5")

    # The whole save is one transaction: a value refused after the status was
    # set (a field none of Box's classes has) changes nothing at all.
    status, body, _ = await alice.call(
        "PATCH",
        f"/api/things/{box['id']}",
        {
            "status": "gone",
            "status_inside": True,
            "field_values": [{"field_id": str(uuid4()), "value": "3"}],
        },
    )
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable", body
    for thing in (box, bag, cable):
        assert await _status(alice, thing) == "owned", thing["name"]
        assert await _status_entries(alice, thing) == []


async def test_counting_what_the_question_would_change(api_database) -> None:
    alice = await member(api_database, "insidecount")
    box, bag, cable, lens, amp, shelf = await _box(alice, "6")

    async def count(ids: list[str], status: str) -> int:
        body = await alice.ok("POST", "/api/things:inside", {"ids": ids, "status": status})
        return body["count"]

    # Bag, Cable, Amp: Lens is gone already.
    assert await count([box["id"]], "gone") == 3
    # Bag, Cable, Lens: Amp is wanted already.
    assert await count([box["id"]], "wanted") == 3
    assert await count([box["id"]], "owned") == 2
    # A Thing named itself is not counted as inside another named one.
    assert await count([box["id"], bag["id"]], "gone") == 2
    assert await count([shelf["id"]], "gone") == 0
    assert await count([cable["id"], shelf["id"]], "gone") == 0

    # Another workspace's Things hold nothing for this one.
    bob = await member(api_database, "insidecountbob")
    assert (await bob.ok("POST", "/api/things:inside", {"ids": [box["id"]], "status": "gone"}))[
        "count"
    ] == 0
    for thing in (bag, cable, lens, amp):
        assert await _status_entries(alice, thing) == []


async def test_a_bulk_status_with_inside_marks_what_each_holds(api_database) -> None:
    alice = await member(api_database, "insidebulk")
    box, bag, cable, lens, amp, shelf = await _box(alice, "7")
    drawer = await alice.thing("Drawer", is_place=True)
    pen = await alice.thing("Pen", parent_id=drawer["id"])

    # Bag is named and inside Box: marked once, by whichever comes first.
    body = await alice.ok(
        "POST",
        "/api/things:bulk",
        {
            "action": "status",
            "ids": [box["id"], bag["id"], drawer["id"], shelf["id"]],
            "status": "gone",
            "inside": True,
        },
    )
    assert [outcome for _id, outcome, _code in outcomes(body)] == ["done"] * 4
    for thing in (box, bag, cable, lens, amp, drawer, pen, shelf):
        assert await _status(alice, thing) == "gone", thing["name"]
    assert len(await _status_entries(alice, bag)) == 1
    (entry,) = await _status_entries(alice, pen)
    assert entry["payload"]["container"]["id"] == drawer["id"]

    # Without it, a bulk status marks only those named, as before.
    await alice.ok(
        "POST", "/api/things:bulk", {"action": "status", "ids": [drawer["id"]], "status": "owned"}
    )
    assert await _status(alice, drawer) == "owned"
    assert await _status(alice, pen) == "gone"


async def test_a_viewer_can_neither_count_nor_mark_inside(api_database) -> None:
    alice = await member(api_database, "insideowner")
    box, bag, *_ = await _box(alice, "8")
    viewer = await _joined(api_database, alice, "insideviewer", "viewer")

    status, body = await viewer(
        "POST", "/api/things:inside", {"ids": [box["id"]], "status": "gone"}
    )
    assert status == 403, body
    status, body = await viewer(
        "PATCH", f"/api/things/{box['id']}", {"status": "gone", "status_inside": True}
    )
    assert status == 403, body
    assert await _status(alice, bag) == "owned"
