"""A Thing's History lists what was done to it as well as what changed: its
done maintenance entries stand among the history entries, and a filter keeps
either kind.

A done entry takes the place of the history entry that recorded it done (a
``maintenance_done``, or a ``maintenance_added`` with a done day), which is
left out while the entry is done: the entry itself says it, with its notes and
cost. That moment is held within the day the entry was done (UTC): one logged
for a past day stands at the end of that day. An entry with no such history
entry (an import writes none) stands at the moment it was stored, held the
same way.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select, update

from db.models import ThingEvent, ThingMaintenance
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _maintenance(thing: dict, entry: dict | None = None) -> str:
    base = f"/api/things/{thing['id']}/maintenance"
    return base if entry is None else f"{base}/{entry['id']}"


async def _history(who, thing: dict, **query) -> dict:
    return await who.ok("GET", f"/api/things/{thing['id']}/events", **query)


async def _all(who, thing: dict, limit: int, **query) -> list[dict]:
    """Every page of the Thing's history, ``limit`` at a time."""

    items: list[dict] = []
    cursor = None
    for _ in range(200):
        more = {"cursor": cursor} if cursor else {}
        page = await _history(who, thing, limit=limit, **more, **query)
        items += page["items"]
        assert page["has_more"] == (page["next_cursor"] is not None)
        if not page["has_more"]:
            return items
        cursor = page["next_cursor"]
    raise AssertionError("the history never ended")


def _shown(items: list[dict]) -> list[str]:
    """``done:<title>`` for a done entry, else the history entry's type."""

    return [
        f"done:{item['maintenance']['title']}"
        if item["event_type"] == "maintenance_record"
        else item["event_type"]
        for item in items
    ]


def _at(item: dict) -> datetime:
    return datetime.fromisoformat(item["created_at"])


async def _move_events(
    database, thing: dict, at: datetime, event_type: str | None = None, entry: dict | None = None
) -> None:
    """Write the Thing's history entries (of one type, naming one maintenance
    entry) as if at ``at``."""

    async with database.session_factory() as db:
        rows = (
            (await db.execute(select(ThingEvent).where(ThingEvent.thing_id == UUID(thing["id"]))))
            .scalars()
            .all()
        )
        for row in rows:
            if event_type is not None and row.event_type != event_type:
                continue
            named = ((row.payload or {}).get("maintenance") or {}).get("id")
            if entry is not None and named != entry["id"]:
                continue
            row.created_at = at
        await db.commit()


async def _move_entry(database, entry: dict, at: datetime) -> None:
    async with database.session_factory() as db:
        await db.execute(
            update(ThingMaintenance)
            .where(ThingMaintenance.id == UUID(entry["id"]))
            .values(created_at=at, updated_at=at)
        )
        await db.commit()


async def test_a_done_entry_stands_in_history_once_with_its_notes_and_cost(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    today = datetime.now(UTC).date().isoformat()
    logged = await alice.ok(
        "POST",
        _maintenance(boiler),
        {"title": "Broke", "done_on": today, "notes": "Pump hums\nthen stops", "cost": "12"},
    )
    planned = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Descale", "scheduled_on": "2027-01-10"}
    )
    marked = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Filter", "scheduled_on": today}
    )
    await alice.ok("POST", f"{_maintenance(boiler, marked)}/done", {"done_on": today})

    items = (await _history(alice, boiler))["items"]
    # A planned one stays out (the Maintenance card plans); that it was
    # planned is still said, that it was done only by the entry itself.
    assert _shown(items) == [
        "done:Filter",
        "maintenance_added",
        "maintenance_added",
        "done:Broke",
        "created",
    ]
    filter_row, filter_planned, descale_planned, broke, created = items
    assert filter_planned["payload"]["maintenance"]["id"] == marked["id"]
    assert descale_planned["payload"]["maintenance"]["id"] == planned["id"]
    assert broke["id"] == logged["id"]
    assert broke["maintenance"] == logged
    assert broke["maintenance"]["notes"] == "Pump hums\nthen stops"
    assert (broke["maintenance"]["cost"], broke["maintenance"]["currency"]) == ("12.00", "EUR")
    assert (broke["payload"], broke["save_id"], broke["linkable_thing_ids"]) == ({}, None, [])
    assert broke["created_by_id"] == created["created_by_id"] is not None
    assert filter_row["maintenance"]["state"] == "done"
    assert [item["maintenance"] is None for item in items] == [False, True, True, False, True]


async def test_a_done_entry_stored_without_a_history_entry_shows_as_it_is(api_database) -> None:
    """Done entries stored before History listed them, by an import that
    writes no history entry for them, show without any conversion."""

    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    async with api_database.session_factory() as db:
        created = (
            await db.execute(select(ThingEvent).where(ThingEvent.thing_id == UUID(boiler["id"])))
        ).scalar_one()
        db.add(
            ThingMaintenance(
                workspace_id=created.workspace_id,
                thing_id=UUID(boiler["id"]),
                title="Serviced in Homebox",
                done_on=date(2024, 5, 1),
                created_at=datetime(2024, 5, 1, 12, tzinfo=UTC),
            )
        )
        await db.commit()

    items = (await _history(alice, boiler))["items"]
    assert _shown(items) == ["created", "done:Serviced in Homebox"]
    assert _at(items[1]) == datetime(2024, 5, 1, 12, tzinfo=UTC)


async def test_entries_stand_on_the_day_they_were_done_among_the_changes(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    await _move_events(api_database, boiler, datetime(2026, 3, 1, 9, tzinfo=UTC))
    await alice.ok("PATCH", f"/api/things/{boiler['id']}", {"model": "X1"})
    await _move_events(api_database, boiler, datetime(2026, 3, 3, 9, tzinfo=UTC), "updated")
    # Logged today for 2 March: it stands at the end of 2 March.
    backdated = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Broke", "done_on": "2026-03-02"}
    )
    # Logged at 08:00 on the 3 March it was done: before that day's edit.
    same_day = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Repaired", "done_on": "2026-03-03"}
    )
    await _move_events(api_database, boiler, datetime(2026, 3, 3, 8, tzinfo=UTC), entry=same_day)
    # Planned in December, marked done on 1 March at 20:00.
    marked = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Check", "scheduled_on": "2026-01-01"}
    )
    await alice.ok("POST", f"{_maintenance(boiler, marked)}/done", {"done_on": "2026-03-01"})
    await _move_events(
        api_database, boiler, datetime(2025, 12, 1, tzinfo=UTC), "maintenance_added", marked
    )
    await _move_events(
        api_database, boiler, datetime(2026, 3, 1, 20, tzinfo=UTC), "maintenance_done", marked
    )
    # Edited since: an entry does not move with its edits.
    await alice.ok("PATCH", _maintenance(boiler, marked), {"notes": "Fine"})
    await _move_events(
        api_database, boiler, datetime(2026, 3, 5, tzinfo=UTC), "maintenance_updated"
    )

    items = (await _history(alice, boiler))["items"]
    assert _shown(items) == [
        "maintenance_updated",
        "updated",
        "done:Repaired",
        "done:Broke",
        "done:Check",
        "created",
        "maintenance_added",
    ]
    by_title = {item["maintenance"]["title"]: item for item in items if item["maintenance"]}
    assert _at(by_title["Repaired"]) == datetime(2026, 3, 3, 8, tzinfo=UTC)
    assert _at(by_title["Broke"]) == datetime(2026, 3, 3, tzinfo=UTC) - timedelta(microseconds=1)
    assert by_title["Broke"]["id"] == backdated["id"]
    assert _at(by_title["Check"]) == datetime(2026, 3, 1, 20, tzinfo=UTC)


async def _tied_history(database, alice) -> tuple[dict, list[dict]]:
    """A Thing whose history entries and done entries all stand at one moment."""

    boiler = await alice.thing("Boiler")
    for model in ("A", "B", "C"):
        await alice.ok("PATCH", f"/api/things/{boiler['id']}", {"model": model})
    entries = [
        await alice.ok("POST", _maintenance(boiler), {"title": title, "done_on": "2026-06-01"})
        for title in ("One", "Two", "Three")
    ]
    tie = datetime(2026, 6, 1, 10, tzinfo=UTC)
    await _move_events(database, boiler, tie)
    for entry in entries:
        await _move_entry(database, entry, tie)
    return boiler, (await _history(alice, boiler, limit=200))["items"]


async def test_pages_over_tied_moments_list_every_entry_once_in_one_order(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler, items = await _tied_history(api_database, alice)
    # Created, three edits and three done entries (their "added" entries left out).
    assert sorted(_shown(items)) == [
        "created",
        "done:One",
        "done:Three",
        "done:Two",
        "updated",
        "updated",
        "updated",
    ]
    assert {_at(item) for item in items} == {datetime(2026, 6, 1, 10, tzinfo=UTC)}
    whole = [item["id"] for item in items]
    for limit in (1, 2, 3, 4, 6):
        paged = await _all(alice, boiler, limit)
        assert [item["id"] for item in paged] == whole, limit
    # On a tie the larger id first, whichever kind it is.
    ids = [UUID(item) for item in whole]
    assert ids == sorted(ids, reverse=True)


async def test_a_filter_keeps_maintenance_or_changes_and_pages_within_itself(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    await alice.ok("PATCH", f"/api/things/{boiler['id']}", {"quantity": 6})
    today = datetime.now(UTC).date().isoformat()
    await alice.ok("POST", _maintenance(boiler), {"title": "Broke", "done_on": today})
    await alice.ok("POST", _maintenance(boiler), {"title": "Plan", "scheduled_on": "2027-02-02"})
    await alice.ok("PATCH", f"/api/things/{boiler['id']}", {"model": "Z"})
    await alice.ok("POST", _maintenance(boiler), {"title": "Repaired", "done_on": today})

    assert _shown(await _all(alice, boiler, 1, kind="maintenance")) == [
        "done:Repaired",
        "maintenance_added",
        "done:Broke",
    ]
    assert _shown(await _all(alice, boiler, 1, kind="changes")) == ["updated", "updated", "created"]
    assert _shown(await _all(alice, boiler, 2, kind="all")) == _shown(await _all(alice, boiler, 50))
    assert len(await _all(alice, boiler, 50)) == 6
    # A page's cursor carries on its own filter only.
    page = await _history(alice, boiler, limit=1, kind="maintenance")
    path = f"/api/things/{boiler['id']}/events"
    status, body, _ = await alice.call("GET", path, cursor=page["next_cursor"], kind="changes")
    assert status == 400, body
    status, _body, _ = await alice.call("GET", path, kind="plans")
    assert status == 422


async def test_an_entry_no_longer_done_leaves_and_its_done_entry_is_said_again(
    api_database,
) -> None:
    """Back to planned or deleted, the entry no longer stands for itself: the
    history entry that recorded it done shows, with what came after."""

    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    today = datetime.now(UTC).date().isoformat()
    undone = await alice.ok(
        "POST", _maintenance(boiler), {"title": "Undone", "scheduled_on": today}
    )
    await alice.ok("POST", f"{_maintenance(boiler, undone)}/done", {"done_on": today})
    gone = await alice.ok("POST", _maintenance(boiler), {"title": "Gone", "done_on": today})
    await alice.ok("PATCH", _maintenance(boiler, undone), {"done_on": None})
    await alice.ok("DELETE", _maintenance(boiler, gone))

    assert _shown((await _history(alice, boiler))["items"]) == [
        "maintenance_removed",
        "maintenance_updated",
        "maintenance_added",
        "maintenance_done",
        "maintenance_added",
        "created",
    ]


async def test_a_skipped_occurrence_is_said_by_its_skip_entry_only(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    first = await alice.ok(
        "POST",
        _maintenance(boiler),
        {"title": "Bleed", "scheduled_on": "2026-10-01", "repeat": {"every": 1, "unit": "month"}},
    )
    await alice.ok("POST", f"{_maintenance(boiler, first)}/skip", {"on": "2026-10-02"})

    assert _shown((await _history(alice, boiler))["items"]) == [
        "maintenance_skipped",
        "maintenance_series_added",
        "maintenance_added",
        "created",
    ]


async def test_logging_between_quantity_presses_keeps_them_apart(api_database) -> None:
    """Quantity presses join while nothing else is recorded for the Thing; a
    logged entry is something else, and stands between the two."""

    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    today = datetime.now(UTC).date().isoformat()
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"quantity": 2})
    await alice.ok("POST", _maintenance(lamp), {"title": "Fuse", "done_on": today})
    await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"quantity": 3})

    items = (await _history(alice, lamp))["items"]
    assert _shown(items) == ["updated", "done:Fuse", "updated", "created"]
    assert [item["payload"]["changes"]["quantity"] for item in (items[0], items[2])] == [
        {"from": 2, "to": 3},
        {"from": 1, "to": 2},
    ]


async def test_a_done_entry_is_deleted_as_maintenance_not_as_a_history_entry(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    today = datetime.now(UTC).date().isoformat()
    entry = await alice.ok("POST", _maintenance(boiler), {"title": "Broke", "done_on": today})

    path = f"/api/things/{boiler['id']}/events/{entry['id']}"
    status, body, _ = await alice.call("DELETE", path)
    assert (status, body["detail"]["code"]) == (404, "thing.event_not_found")
    assert "done:Broke" in _shown((await _history(alice, boiler))["items"])
