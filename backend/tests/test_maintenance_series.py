"""Repeating maintenance: a series plans its next occurrence when one is done
or skipped, never two open at once, inside the Thing's limit and workspace.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import asyncio
import json
from datetime import date
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import func, make_url, select

from app.application.maintenance.recurrence import next_on
from db.models import MaintenanceSeries, ThingEvent, ThingMaintenance, WorkspaceMembership
from tests.app_http import app_request
from tests.databases import database_bundle
from tests.things_support import member

BACKEND = Path(__file__).parents[1]
VECTORS = BACKEND / "tests" / "fixtures" / "maintenance-next-dates.json"


def _path(thing: dict, entry: dict | None = None, action: str | None = None) -> str:
    base = f"/api/things/{thing['id']}/maintenance"
    path = f"{base}/{entry['id']}" if entry else base
    return f"{path}/{action}" if action else path


def _series_path(thing: dict, series_id: str) -> str:
    return f"/api/things/{thing['id']}/maintenance-series/{series_id}"


def _day(text: str | None) -> date | None:
    return None if text is None else date.fromisoformat(text)


async def _events(person, thing: dict) -> list[dict]:
    return (await person.ok("GET", f"/api/things/{thing['id']}/events"))["items"]


async def _done_entries_written(database, thing: dict) -> list[dict]:
    """The ``maintenance_done`` history entries written for the Thing. History
    shows a done entry in their place, so they are read where they are kept."""

    async with database.session_factory() as db:
        rows = await db.execute(
            select(ThingEvent).where(
                ThingEvent.thing_id == UUID(thing["id"]),
                ThingEvent.event_type == "maintenance_done",
            )
        )
        return [{"event_type": row.event_type, "payload": row.payload} for row in rows.scalars()]


def _open(listed: dict) -> list[dict]:
    return [item for item in listed["items"] if item["state"] == "planned"]


@pytest.mark.parametrize(
    "vector",
    json.loads(VECTORS.read_text())["vectors"],
    ids=lambda vector: vector["name"],
)
def test_next_dates_follow_the_shared_vectors(vector: dict) -> None:
    found = next_on(
        every=vector["every"],
        unit=vector["unit"],
        anchor=vector["anchor"],
        starts_on=_day(vector["starts_on"]),
        scheduled_on=_day(vector["scheduled_on"]),
        closed_on=_day(vector["closed_on"]),
    )

    assert found == _day(vector["next"])


@pytest.mark.asyncio
async def test_a_repeating_entry_is_a_series_and_its_first_occurrence(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")

    entry = await alice.ok(
        "POST",
        _path(car),
        {
            "title": "Oil change",
            "notes": "5W-30",
            "cost": "40",
            "currency": "EUR",
            "scheduled_on": "2026-12-01",
            "repeat": {"every": 6, "unit": "month", "anchor": "calendar"},
        },
    )

    listed = await alice.ok("GET", _path(car))
    [series] = listed["series"]
    assert (entry["state"], entry["series_id"], entry["skipped_on"]) == (
        "planned",
        series["id"],
        None,
    )
    assert {
        key: series[key]
        for key in ("title", "notes", "cost", "currency", "every", "unit", "anchor", "starts_on")
    } == {
        "title": "Oil change",
        "notes": "5W-30",
        "cost": "40.00",
        "currency": "EUR",
        "every": 6,
        "unit": "month",
        "anchor": "calendar",
        "starts_on": "2026-12-01",
    }
    assert series["open_id"] == entry["id"]
    assert listed["series_limit"] == 50
    added = {event["event_type"]: event["payload"] for event in await _events(alice, car)}
    assert added["maintenance_series_added"]["every"] == 6
    assert added["maintenance_added"]["next"] is None


@pytest.mark.asyncio
async def test_mark_done_plans_exactly_one_next_and_a_second_mark_done_is_refused(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {
            "title": "Oil change",
            "cost": "40",
            "currency": "EUR",
            "scheduled_on": "2026-11-01",
            "repeat": {"every": 3, "unit": "month"},
        },
    )

    done = await alice.ok(
        "POST", _path(car, entry, "done"), {"done_on": "2026-11-17", "cost": "55.5"}
    )

    assert (done["done"]["state"], done["done"]["done_on"], done["done"]["cost"]) == (
        "done",
        "2026-11-17",
        "55.50",
    )
    following = done["next"]
    # From the day it was done; the template's cost, not this one's.
    assert (following["scheduled_on"], following["state"], following["cost"]) == (
        "2027-02-17",
        "planned",
        "40.00",
    )
    assert following["series_id"] == entry["series_id"] and following["title"] == "Oil change"
    again = await alice.call("POST", _path(car, entry, "done"), {"done_on": "2026-11-18"})
    assert (again[0], again[1]["detail"]["code"]) == (409, "maintenance.not_open")
    listed = await alice.ok("GET", _path(car))
    assert [item["id"] for item in _open(listed)] == [following["id"]]
    assert listed["series"][0]["open_id"] == following["id"]
    # Only the done one counts as spent.
    assert listed["spent"] == [{"currency": "EUR", "total": "55.50", "entries": 1}]
    [done_event] = await _done_entries_written(api_database, car)
    assert done_event["payload"]["next"] == {"id": following["id"], "scheduled_on": "2027-02-17"}


@pytest.mark.asyncio
async def test_mark_done_of_a_one_off_plans_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    entry = await alice.ok("POST", _path(lamp), {"title": "Bulb", "scheduled_on": "2026-11-20"})

    done = await alice.ok("POST", _path(lamp, entry, "done"), {"done_on": "2026-11-21"})

    assert (done["done"]["state"], done["next"]) == ("done", None)
    assert _open(await alice.ok("GET", _path(lamp))) == []


@pytest.mark.asyncio
async def test_a_done_day_sent_by_patch_plans_the_next_as_mark_done_does(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    entry = await alice.ok(
        "POST",
        _path(boiler),
        {"title": "Service", "scheduled_on": "2026-10-01", "repeat": {"every": 1, "unit": "year"}},
    )

    patched = await alice.ok("PATCH", _path(boiler, entry), {"done_on": "2026-10-03"})

    assert patched["state"] == "done"
    [following] = _open(await alice.ok("GET", _path(boiler)))
    assert following["scheduled_on"] == "2027-10-03"
    [done_event] = await _done_entries_written(api_database, boiler)
    assert done_event["payload"]["next"]["id"] == following["id"]


@pytest.mark.asyncio
async def test_two_mark_dones_at_once_plan_one_next(postgres_schema_database: str) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(3):
            car = await alice.thing(f"Car {round_number}")
            entry = await alice.ok(
                "POST",
                _path(car),
                {
                    "title": "Oil",
                    "scheduled_on": "2026-11-01",
                    "repeat": {"every": 1, "unit": "month"},
                },
            )
            answers = await asyncio.gather(
                *(
                    alice.call("POST", _path(car, entry, "done"), {"done_on": "2026-11-0" + str(n)})
                    for n in range(1, 5)
                )
            )
            assert sorted(status for status, _body, _ in answers) == [200, 409, 409, 409]
            listed = await alice.ok("GET", _path(car))
            assert len(_open(listed)) == 1 and len(listed["items"]) == 2


@pytest.mark.asyncio
async def test_skip_closes_the_occurrence_and_plans_the_next(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    entry = await alice.ok(
        "POST",
        _path(bike),
        {
            "title": "Chain",
            "cost": "10",
            "scheduled_on": "2026-11-10",
            "repeat": {"every": 2, "unit": "week", "anchor": "calendar"},
        },
    )

    skipped = await alice.ok("POST", _path(bike, entry, "skip"), {"on": "2026-11-12"})

    assert (skipped["skipped"]["state"], skipped["skipped"]["skipped_on"]) == (
        "skipped",
        "2026-11-12",
    )
    assert skipped["skipped"]["done_on"] is None
    assert skipped["next"]["scheduled_on"] == "2026-11-24"
    listed = await alice.ok("GET", _path(bike))
    # Planned first, then the skipped one in the history; a skip costs nothing.
    assert [item["state"] for item in listed["items"]] == ["planned", "skipped"]
    assert listed["spent"] == []
    again = await alice.call("POST", _path(bike, entry, "skip"), {"on": "2026-11-13"})
    assert (again[0], again[1]["detail"]["code"]) == (409, "maintenance.not_open")
    done_again = await alice.call("PATCH", _path(bike, entry), {"done_on": "2026-11-13"})
    assert (done_again[0], done_again[1]["detail"]["code"]) == (409, "maintenance.not_open")
    skip_event = next(
        event
        for event in await _events(alice, bike)
        if event["event_type"] == "maintenance_skipped"
    )
    assert skip_event["payload"]["next"]["id"] == skipped["next"]["id"]


@pytest.mark.asyncio
async def test_a_one_off_cannot_be_skipped(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    entry = await alice.ok("POST", _path(lamp), {"title": "Bulb"})

    status, body, _ = await alice.call("POST", _path(lamp, entry, "skip"), {"on": "2026-11-12"})

    assert (status, body["detail"]["code"]) == (409, "maintenance.not_repeating")
    assert _open(await alice.ok("GET", _path(lamp)))[0]["skipped_on"] is None


@pytest.mark.asyncio
async def test_postpone_moves_one_occurrence_and_the_calendar_stays(api_database) -> None:
    alice = await member(api_database, "alice")
    pool = await alice.thing("Pool")
    entry = await alice.ok(
        "POST",
        _path(pool),
        {
            "title": "Filter",
            "scheduled_on": "2026-01-31",
            "repeat": {"every": 1, "unit": "month", "anchor": "calendar"},
        },
    )
    february = (await alice.ok("POST", _path(pool, entry, "done"), {"done_on": "2026-01-31"}))[
        "next"
    ]
    assert february["scheduled_on"] == "2026-02-28"

    await alice.ok("PATCH", _path(pool, february), {"scheduled_on": "2026-03-05"})
    done = await alice.ok("POST", _path(pool, february, "done"), {"done_on": "2026-03-05"})

    # Counted from the series' own first day: the month end, not the 5th.
    assert done["next"]["scheduled_on"] == "2026-03-31"
    [series] = (await alice.ok("GET", _path(pool)))["series"]
    assert (series["starts_on"], series["every"]) == ("2026-01-31", 1)


@pytest.mark.asyncio
async def test_undoing_a_done_occurrence_waits_for_its_open_next(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {"title": "Tyres", "scheduled_on": "2026-04-01", "repeat": {"every": 6, "unit": "month"}},
    )
    following = (await alice.ok("POST", _path(car, entry, "done"), {"done_on": "2026-04-02"}))[
        "next"
    ]

    status, body, _ = await alice.call("PATCH", _path(car, entry), {"done_on": None})
    assert (status, body["detail"]["code"]) == (409, "maintenance.series_open_exists")
    assert len(_open(await alice.ok("GET", _path(car)))) == 1

    await alice.ok("DELETE", _path(car, following))
    reopened = await alice.ok("PATCH", _path(car, entry), {"done_on": None})
    assert reopened["state"] == "planned"
    assert [item["id"] for item in _open(await alice.ok("GET", _path(car)))] == [entry["id"]]


@pytest.mark.asyncio
async def test_edit_repeat_changes_the_series_and_its_open_occurrence_only(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {
            "title": "Oil",
            "cost": "40",
            "currency": "EUR",
            "scheduled_on": "2026-01-10",
            "repeat": {"every": 3, "unit": "month"},
        },
    )
    following = (await alice.ok("POST", _path(car, entry, "done"), {"done_on": "2026-01-10"}))[
        "next"
    ]

    series = await alice.ok(
        "PATCH",
        _series_path(car, entry["series_id"]),
        {"title": "Oil and filter", "notes": "Shell", "cost": "60", "every": 1, "unit": "year"},
    )

    assert (series["title"], series["every"], series["unit"], series["cost"]) == (
        "Oil and filter",
        1,
        "year",
        "60.00",
    )
    assert series["open_id"] == following["id"]
    listed = {item["id"]: item for item in (await alice.ok("GET", _path(car)))["items"]}
    # The open one takes the title and notes; its day and cost stay as planned.
    assert (
        listed[following["id"]]["title"],
        listed[following["id"]]["notes"],
        listed[following["id"]]["scheduled_on"],
        listed[following["id"]]["cost"],
    ) == ("Oil and filter", "Shell", "2026-04-10", "40.00")
    # History keeps its own.
    assert (listed[entry["id"]]["title"], listed[entry["id"]]["notes"]) == ("Oil", None)
    # The new rule and template plan from the next Mark done on.
    after = await alice.ok("POST", _path(car, following, "done"), {"done_on": "2026-04-12"})
    assert (after["next"]["scheduled_on"], after["next"]["cost"]) == ("2027-04-12", "60.00")
    assert any(
        event["event_type"] == "maintenance_series_updated" for event in await _events(alice, car)
    )


@pytest.mark.asyncio
async def test_stop_repeating_deletes_the_open_occurrence_and_keeps_history(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {"title": "Oil", "scheduled_on": "2026-01-10", "repeat": {"every": 1, "unit": "month"}},
    )
    skipped = await alice.ok("POST", _path(car, entry, "skip"), {"on": "2026-01-10"})
    done = await alice.ok("POST", _path(car, skipped["next"], "done"), {"done_on": "2026-02-11"})

    await alice.ok("DELETE", _series_path(car, entry["series_id"]))

    listed = await alice.ok("GET", _path(car))
    assert listed["series"] == []
    assert [(item["id"], item["state"], item["series_id"]) for item in listed["items"]] == [
        (done["done"]["id"], "done", None),
        (entry["id"], "skipped", None),
    ]
    async with api_database.session_factory() as db:
        assert (
            await db.execute(select(func.count()).select_from(MaintenanceSeries))
        ).scalar_one() == 0
    removed = next(
        event
        for event in await _events(alice, car)
        if event["event_type"] == "maintenance_series_removed"
    )
    assert removed["payload"]["removed"]["id"] == done["next"]["id"]
    status, body, _ = await alice.call("DELETE", _series_path(car, entry["series_id"]))
    assert (status, body["detail"]["code"]) == (404, "maintenance.series_not_found")


@pytest.mark.asyncio
async def test_deleting_a_series_only_occurrence_deletes_the_series(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST", _path(car), {"title": "Oil", "repeat": {"every": 1, "unit": "month"}}
    )

    await alice.ok("DELETE", _path(car, entry))

    listed = await alice.ok("GET", _path(car))
    assert (listed["items"], listed["series"]) == ([], [])
    assert any(
        event["event_type"] == "maintenance_series_removed" for event in await _events(alice, car)
    )


@pytest.mark.asyncio
async def test_a_series_whose_open_occurrence_was_deleted_plans_again_by_next_on(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {
            "title": "Oil",
            "cost": "40",
            "currency": "EUR",
            "scheduled_on": "2026-01-10",
            "repeat": {"every": 1, "unit": "month"},
        },
    )
    following = (await alice.ok("POST", _path(car, entry, "done"), {"done_on": "2026-01-10"}))[
        "next"
    ]
    series_path = _series_path(car, entry["series_id"])
    status, body, _ = await alice.call("PATCH", series_path, {"next_on": "2026-03-01"})
    assert (status, body["detail"]["code"]) == (409, "maintenance.series_open_exists")

    await alice.ok("DELETE", _path(car, following))

    [series] = (await alice.ok("GET", _path(car)))["series"]
    # The done one keeps it: un-doing that one, or next_on, plans again.
    assert series["open_id"] is None
    planned = await alice.ok("PATCH", series_path, {"next_on": "2026-03-01"})
    listed = await alice.ok("GET", _path(car))
    [current] = _open(listed)
    assert planned["open_id"] == current["id"]
    assert (current["scheduled_on"], current["cost"], current["series_id"]) == (
        "2026-03-01",
        "40.00",
        entry["series_id"],
    )
    done = await alice.ok("POST", _path(car, current, "done"), {"done_on": "2026-03-02"})
    assert done["next"]["scheduled_on"] == "2026-04-02"


@pytest.mark.asyncio
async def test_next_on_needs_room_for_the_occurrence(api_database) -> None:
    alice = await member(api_database, "alice")
    shed = await alice.thing("Shed")
    entry = await alice.ok(
        "POST",
        _path(shed),
        {"title": "Mower", "scheduled_on": "2026-05-01", "repeat": {"every": 1, "unit": "month"}},
    )
    following = (await alice.ok("POST", _path(shed, entry, "done"), {"done_on": "2026-05-01"}))[
        "next"
    ]
    await alice.ok("DELETE", _path(shed, following))
    await _fill(api_database, shed, entry["id"], 499)

    status, body, _ = await alice.call(
        "PATCH", _series_path(shed, entry["series_id"]), {"next_on": "2026-07-01"}
    )

    assert (status, body["detail"]["code"]) == (409, "maintenance.limit_reached")
    assert _open(await alice.ok("GET", _path(shed))) == []


@pytest.mark.asyncio
async def test_a_repeating_entry_added_done_plans_its_next_right_away(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")

    entry = await alice.ok(
        "POST",
        _path(boiler),
        {"title": "Service", "done_on": "2026-11-17", "repeat": {"every": 1, "unit": "year"}},
    )

    listed = await alice.ok("GET", _path(boiler))
    assert entry["state"] == "done"
    assert [(item["state"], item["scheduled_on"]) for item in listed["items"]] == [
        ("planned", "2027-11-17"),
        ("done", None),
    ]
    assert listed["series"][0]["starts_on"] == "2026-11-17"


@pytest.mark.asyncio
async def test_a_calendar_repeat_needs_a_day_and_a_rule_must_be_one(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")

    for repeat in (
        {"every": 1, "unit": "month", "anchor": "calendar"},
        {"every": 0, "unit": "month"},
        {"every": 1000, "unit": "month"},
        {"every": 1, "unit": "fortnight"},
        {"every": 1, "unit": "month", "anchor": "moon"},
    ):
        status, _body, _ = await alice.call(
            "POST", _path(boiler), {"title": "Service", "repeat": repeat}
        )
        assert status == 422, repeat

    assert (await alice.ok("GET", _path(boiler)))["items"] == []


async def _fill(database, thing: dict, entry_id: str, rows: int) -> None:
    async with database.session_factory() as db:
        workspace_id = (
            await db.execute(
                select(ThingMaintenance.workspace_id).where(ThingMaintenance.id == UUID(entry_id))
            )
        ).scalar_one()
        db.add_all(
            ThingMaintenance(
                workspace_id=workspace_id,
                thing_id=UUID(thing["id"]),
                title=f"Entry {number}",
                done_on=date(2020, 1, 1),
            )
            for number in range(rows)
        )
        await db.commit()


@pytest.mark.asyncio
async def test_at_the_limit_mark_done_and_skip_change_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    shed = await alice.thing("Shed")
    entry = await alice.ok(
        "POST",
        _path(shed),
        {"title": "Mower", "scheduled_on": "2026-05-01", "repeat": {"every": 1, "unit": "month"}},
    )
    await _fill(api_database, shed, entry["id"], 499)

    for action, payload in (("done", {"done_on": "2026-05-02"}), ("skip", {"on": "2026-05-02"})):
        status, body, _ = await alice.call("POST", _path(shed, entry, action), payload)
        assert (status, body["detail"]["code"]) == (409, "maintenance.limit_reached"), action
    status, body, _ = await alice.call("PATCH", _path(shed, entry), {"done_on": "2026-05-02"})
    assert (status, body["detail"]["code"]) == (409, "maintenance.limit_reached")

    listed = await alice.ok("GET", _path(shed))
    assert len(listed["items"]) == 500
    [still] = _open(listed)
    assert (still["id"], still["done_on"], still["skipped_on"]) == (entry["id"], None, None)
    # A one-off's Mark done plans nothing, so the limit does not stop it.
    await alice.ok("DELETE", _path(shed, entry))
    one_off = await alice.ok("POST", _path(shed), {"title": "Rake"})
    await alice.ok("POST", _path(shed, one_off, "done"), {"done_on": "2026-05-02"})


@pytest.mark.asyncio
async def test_a_repeating_entry_added_done_needs_room_for_its_next(api_database) -> None:
    alice = await member(api_database, "alice")
    shed = await alice.thing("Shed")
    first = await alice.ok("POST", _path(shed), {"title": "First"})
    await _fill(api_database, shed, first["id"], 498)

    status, body, _ = await alice.call(
        "POST",
        _path(shed),
        {"title": "Mower", "done_on": "2026-05-01", "repeat": {"every": 1, "unit": "month"}},
    )

    assert (status, body["detail"]["code"]) == (409, "maintenance.limit_reached")
    listed = await alice.ok("GET", _path(shed))
    assert (len(listed["items"]), listed["series"]) == (499, [])


@pytest.mark.asyncio
async def test_a_thing_holds_at_most_fifty_series(api_database) -> None:
    alice = await member(api_database, "alice")
    house = await alice.thing("House")
    first = await alice.ok(
        "POST", _path(house), {"title": "Series 0", "repeat": {"every": 1, "unit": "week"}}
    )
    async with api_database.session_factory() as db:
        workspace_id = (
            await db.execute(
                select(ThingMaintenance.workspace_id).where(
                    ThingMaintenance.id == UUID(first["id"])
                )
            )
        ).scalar_one()
        db.add_all(
            MaintenanceSeries(
                workspace_id=workspace_id,
                thing_id=UUID(house["id"]),
                title=f"Series {number}",
                every=1,
                unit="week",
                anchor="done",
                starts_on=date(2026, 1, 1),
            )
            for number in range(1, 50)
        )
        await db.commit()

    status, body, _ = await alice.call(
        "POST", _path(house), {"title": "One too many", "repeat": {"every": 1, "unit": "week"}}
    )

    assert (status, body["detail"]["code"]) == (409, "maintenance.series_limit_reached")
    assert len((await alice.ok("GET", _path(house)))["items"]) == 1
    # A one-off still fits.
    await alice.ok("POST", _path(house), {"title": "One-off"})


@pytest.mark.asyncio
async def test_another_workspace_and_another_thing_do_not_reach_a_series(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car")
    bike = await alice.thing("Bike")
    theirs = await bob.thing("Theirs")
    entry = await alice.ok(
        "POST", _path(car), {"title": "Oil", "repeat": {"every": 1, "unit": "month"}}
    )

    for person, thing in ((bob, car), (alice, bike), (bob, theirs)):
        for method, payload in (("PATCH", {"title": "Sneaky"}), ("DELETE", None)):
            status, body, _ = await person.call(
                method, _series_path(thing, entry["series_id"]), payload
            )
            assert status == 404, (method, body)
        for action, payload in (
            ("done", {"done_on": "2026-01-01"}),
            ("skip", {"on": "2026-01-01"}),
        ):
            status, body, _ = await person.call("POST", _path(thing, entry, action), payload)
            assert status == 404, (action, body)

    listed = await alice.ok("GET", _path(car))
    assert listed["series"][0]["title"] == "Oil" and _open(listed)[0]["id"] == entry["id"]


@pytest.mark.asyncio
async def test_an_occurrence_never_plans_from_another_workspaces_series(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car")
    van = await bob.thing("Van")
    mine = await alice.ok(
        "POST", _path(car), {"title": "Oil", "repeat": {"every": 1, "unit": "month"}}
    )
    await bob.ok("POST", _path(van), {"title": "Wash", "repeat": {"every": 1, "unit": "week"}})
    theirs = (await bob.ok("GET", _path(van)))["series"][0]
    # The series key is the series id alone: only the command keeps workspaces apart.
    async with api_database.session_factory() as db:
        await db.execute(
            ThingMaintenance.__table__.delete().where(
                ThingMaintenance.series_id == UUID(theirs["id"])
            )
        )
        row = await db.get(ThingMaintenance, UUID(mine["id"]))
        row.series_id = UUID(theirs["id"])
        await db.commit()

    status, body, _ = await alice.call("POST", _path(car, mine, "done"), {"done_on": "2026-01-01"})

    assert (status, body["detail"]["code"]) == (404, "maintenance.series_not_found")
    assert _open(await bob.ok("GET", _path(van))) == []
    assert _open(await alice.ok("GET", _path(car)))[0]["id"] == mine["id"]


@pytest.mark.asyncio
async def test_deleting_a_thing_deletes_its_series(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    kept = await alice.thing("Kept")
    for thing in (car, kept):
        await alice.ok(
            "POST", _path(thing), {"title": "Oil", "repeat": {"every": 1, "unit": "month"}}
        )

    await alice.ok("DELETE", f"/api/things/{car['id']}")

    async with api_database.session_factory() as db:
        left = (await db.execute(select(MaintenanceSeries.thing_id))).scalars().all()
    assert left == [UUID(kept["id"])]


@pytest.mark.asyncio
async def test_viewers_cannot_complete_skip_or_change_a_series(api_database) -> None:
    alice = await member(api_database, "alice")
    carol = await member(api_database, "carol")
    workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    me = await carol.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(me["id"]), role="viewer")
        )
        await db.commit()
    headers = {"authorization": f"Bearer {carol.token}", "x-workspace-id": workspace}
    kettle = await alice.thing("Kettle")
    entry = await alice.ok(
        "POST", _path(kettle), {"title": "Descale", "repeat": {"every": 1, "unit": "month"}}
    )

    for method, path, payload in (
        ("POST", _path(kettle, entry, "done"), {"done_on": "2026-01-01"}),
        ("POST", _path(kettle, entry, "skip"), {"on": "2026-01-01"}),
        ("PATCH", _series_path(kettle, entry["series_id"]), {"every": 2}),
        ("DELETE", _series_path(kettle, entry["series_id"]), None),
    ):
        status, body, _ = await app_request(
            method, path, payload=payload, headers=headers, client_host=carol.host
        )
        assert status == 403, (method, path, body)
    listed = await alice.ok("GET", _path(kettle))
    assert len(listed["series"]) == 1 and _open(listed)[0]["id"] == entry["id"]


@pytest.mark.asyncio
async def test_the_dashboard_leaves_skipped_occurrences_out(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    entry = await alice.ok(
        "POST",
        _path(car),
        {"title": "Oil", "scheduled_on": "2026-11-14", "repeat": {"every": 1, "unit": "year"}},
    )
    board = await alice.ok("GET", "/api/dashboard", today="2026-11-17")
    assert (board["maintenance_due_count"], board["maintenance_overdue_count"]) == (1, 1)

    await alice.ok("POST", _path(car, entry, "skip"), {"on": "2026-11-17"})

    board = await alice.ok("GET", "/api/dashboard", today="2026-11-17")
    assert board["maintenance_due_count"] == 0 and board["maintenance_due"] == []
