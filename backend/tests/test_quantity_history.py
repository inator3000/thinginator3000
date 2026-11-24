"""History of a Thing's quantity stepped with − and +: one entry per burst.

Each press is its own PATCH, so a run of presses would otherwise leave one
entry per press. A press within a couple of minutes of the same person's last
quantity entry, with nothing else recorded for the Thing since, carries that
entry on to the new count instead.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import ThingEvent, WorkspaceMembership
from tests.app_http import app_request
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _events(who, thing_id: str) -> list[dict]:
    return (await who.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def _step(who, thing_id: str, quantity: int) -> dict:
    return await who.ok("PATCH", f"/api/things/{thing_id}", {"quantity": quantity})


def _quantities(events: list[dict]) -> list[dict]:
    return [
        event["payload"]["changes"]["quantity"]
        for event in events
        if event["event_type"] == "updated" and "quantity" in event["payload"]["changes"]
    ]


async def _age_history(database, thing_id: str, minutes: int) -> None:
    """Make every entry of the Thing ``minutes`` older, as if written then."""

    async with database.session_factory() as db:
        await db.execute(
            update(ThingEvent)
            .where(ThingEvent.thing_id == UUID(thing_id))
            .values(created_at=datetime.now(UTC) - timedelta(minutes=minutes))
        )
        await db.commit()


async def test_five_presses_leave_one_entry_from_the_first_count_to_the_last(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    for quantity in range(2, 7):
        await _step(alice, lamp["id"], quantity)

    events = await _events(alice, lamp["id"])
    assert [event["event_type"] for event in events] == ["updated", "created"]
    assert events[0]["payload"]["fields"] == ["quantity"]
    assert _quantities(events) == [{"from": 1, "to": 6}]
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["quantity"] == 6


async def test_presses_minutes_apart_are_separate_entries(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await _step(alice, lamp["id"], 2)
    await _step(alice, lamp["id"], 3)
    await _age_history(api_database, lamp["id"], minutes=3)
    await _step(alice, lamp["id"], 4)
    await _step(alice, lamp["id"], 5)

    assert _quantities(await _events(alice, lamp["id"])) == [
        {"from": 3, "to": 5},
        {"from": 1, "to": 3},
    ]


async def test_a_press_and_its_undo_leave_no_entry(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp", quantity=3)
    await _step(alice, lamp["id"], 4)
    await _step(alice, lamp["id"], 3)

    assert [event["event_type"] for event in await _events(alice, lamp["id"])] == ["created"]

    # The burst goes on after it: a new entry from the count the Thing has.
    await _step(alice, lamp["id"], 2)
    assert _quantities(await _events(alice, lamp["id"])) == [{"from": 3, "to": 2}]


async def test_another_persons_press_starts_its_own_entry(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(bob_id), role="editor")
        )
        await db.commit()
    headers = {"authorization": f"Bearer {bob.token}", "x-workspace-id": workspace}

    lamp = await alice.thing("Lamp")
    await _step(alice, lamp["id"], 2)
    status, body, _ = await app_request(
        "PATCH",
        f"/api/things/{lamp['id']}",
        payload={"quantity": 3},
        headers=headers,
        client_host=bob.host,
    )
    assert status == 200, body
    await _step(alice, lamp["id"], 4)

    events = await _events(alice, lamp["id"])
    assert _quantities(events) == [
        {"from": 3, "to": 4},
        {"from": 2, "to": 3},
        {"from": 1, "to": 2},
    ]
    assert events[1]["created_by_id"] == bob_id
    assert events[0]["created_by_id"] == events[2]["created_by_id"] != bob_id


async def test_another_entry_in_between_ends_the_burst(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await _step(alice, lamp["id"], 2)
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"status": "wanted"})
    await _step(alice, lamp["id"], 3)

    events = await _events(alice, lamp["id"])
    assert [event["event_type"] for event in events] == [
        "updated",
        "status_changed",
        "updated",
        "created",
    ]
    assert _quantities(events) == [{"from": 2, "to": 3}, {"from": 1, "to": 2}]


async def test_only_a_quantity_alone_joins_a_burst(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await _step(alice, lamp["id"], 2)
    # Saved with another field: its own entry, and the next press starts anew.
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"quantity": 3, "model": "L1"})
    await _step(alice, lamp["id"], 4)
    # Saved with the notes (named in ``fields``, without a value): the same.
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"quantity": 5, "notes": "spare"})
    await _step(alice, lamp["id"], 6)
    # Other fields edited one by one stay one entry each.
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"model": "L2"})
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"model": "L3"})

    events = await _events(alice, lamp["id"])
    assert [sorted(event["payload"]["fields"]) for event in events[:-1]] == [
        ["model"],
        ["model"],
        ["quantity"],
        ["notes", "quantity"],
        ["quantity"],
        ["model", "quantity"],
        ["quantity"],
    ]
    assert _quantities(events) == [
        {"from": 5, "to": 6},
        {"from": 4, "to": 5},
        {"from": 3, "to": 4},
        {"from": 2, "to": 3},
        {"from": 1, "to": 2},
    ]
