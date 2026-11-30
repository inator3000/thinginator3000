"""A Thing's maintenance entries: planned or done, what they cost, their
history, and that nobody outside the workspace reaches them.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the migration runs on PostgreSQL only.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, make_url, select, text
from sqlalchemy.ext.asyncio import create_async_engine

from db.models import ThingEvent, ThingMaintenance, WorkspaceMembership
from tests.app_http import app_request
from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]


def _path(thing: dict, entry: dict | None = None) -> str:
    base = f"/api/things/{thing['id']}/maintenance"
    return f"{base}/{entry['id']}" if entry else base


async def _events(person, thing: dict) -> list[dict]:
    return (await person.ok("GET", f"/api/things/{thing['id']}/events"))["items"]


async def test_entries_list_planned_soonest_first_then_done_latest_first(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    # Added in an order the list must not keep.
    for title, fields in (
        ("Overdue", {"scheduled_on": "2025-01-05"}),
        ("Brakes", {"scheduled_on": "2026-12-01"}),
        ("Chain", {"done_on": "2026-08-01"}),
        ("Tyres", {"done_on": "2026-06-10", "scheduled_on": "2026-06-01"}),
        ("Undated", {}),
    ):
        await alice.ok("POST", _path(bike), {"title": title, **fields})

    listed = await alice.ok("GET", _path(bike))

    assert [entry["title"] for entry in listed["items"]] == [
        "Overdue",
        "Brakes",
        "Undated",
        "Chain",
        "Tyres",
    ]
    tyres = listed["items"][4]
    assert (tyres["scheduled_on"], tyres["done_on"]) == ("2026-06-01", "2026-06-10")
    assert tyres["thing_id"] == bike["id"]
    assert listed["limit"] == 500


async def test_two_undated_planned_entries_list_the_newest_first(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    for title in ("First", "Second"):
        await alice.ok("POST", _path(bike), {"title": title})
    for title in ("Done first", "Done second"):
        await alice.ok("POST", _path(bike), {"title": title, "done_on": "2026-01-01"})

    listed = await alice.ok("GET", _path(bike))

    assert [entry["title"] for entry in listed["items"]] == [
        "Second",
        "First",
        "Done second",
        "Done first",
    ]


async def test_a_cost_takes_the_workspace_currency_and_only_done_entries_count_as_spent(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})
    car = await alice.thing("Car", price="100")

    # Added in an order the totals must not keep.
    await alice.ok(
        "POST",
        _path(car),
        {"title": "Mats", "cost": "30", "currency": "USD", "done_on": "2026-01-05"},
    )
    for title, cost in (("Wipers", "15.5"), ("Filters", "20"), ("Bulb", "4")):
        await alice.ok(
            "POST",
            _path(car),
            {"title": title, "cost": cost, "currency": "eur", "done_on": "2026-02-01"},
        )
    oil = await alice.ok(
        "POST", _path(car), {"title": "Oil", "cost": "1200", "done_on": "2026-01-02"}
    )
    assert (oil["cost"], oil["currency"]) == ("1200.00", "UAH")
    await alice.ok(
        "POST", _path(car), {"title": "Service", "cost": "300.25", "done_on": "2026-03-01"}
    )
    # Planned: what it will cost is not spent yet.
    await alice.ok(
        "POST", _path(car), {"title": "Tyres", "cost": "9000", "scheduled_on": "2026-11-20"}
    )
    # A currency without a cost is no money.
    free = await alice.ok(
        "POST", _path(car), {"title": "Check", "currency": "USD", "done_on": "2026-01-01"}
    )
    assert (free["cost"], free["currency"]) == (None, None)

    spent = (await alice.ok("GET", _path(car)))["spent"]

    # The workspace's currency leads even though fewer entries are in it,
    # then the currency most entries are in.
    assert spent == [
        {"currency": "UAH", "total": "1500.25", "entries": 2},
        {"currency": "EUR", "total": "39.50", "entries": 3},
        {"currency": "USD", "total": "30.00", "entries": 1},
    ]
    # Maintenance is not what the Thing cost.
    car_total = [{"currency": "UAH", "total": "100.00", "things": 1}]
    dashboard = await alice.ok("GET", "/api/dashboard")
    assert dashboard["paid_by_currency"] == car_total
    value = (await alice.ok("GET", f"/api/things/{car['id']}"))["contents_value"]
    assert value["with_self"] == car_total


async def test_a_new_thing_without_entries_lists_none(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")

    assert await alice.ok("GET", _path(lamp)) == {
        "items": [],
        "series": [],
        "spent": [],
        "limit": 500,
        "series_limit": 50,
    }


async def test_marking_done_editing_and_deleting_write_history(api_database) -> None:
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Boiler")
    entry = await alice.ok(
        "POST",
        _path(boiler),
        {"title": "Descale", "scheduled_on": "2026-11-05", "cost": "40", "notes": "Every year"},
    )

    done = await alice.ok("PATCH", _path(boiler, entry), {"done_on": "2026-11-04", "cost": "45"})
    assert done["done_on"] == "2026-11-04"
    assert done["updated_at"] > entry["updated_at"]
    assert (done["cost"], done["currency"], done["notes"]) == ("45.00", "EUR", "Every year")
    # Back to planned, renamed, notes changed.
    again = await alice.ok(
        "PATCH", _path(boiler, entry), {"done_on": None, "title": "Descale tank", "notes": "Twice"}
    )
    assert (again["done_on"], again["title"], again["notes"]) == (None, "Descale tank", "Twice")
    # Nothing changes: nothing is written.
    await alice.ok("PATCH", _path(boiler, entry), {"title": "Descale tank", "cost": "45.00"})
    deleted = await alice.ok("DELETE", _path(boiler, entry))
    assert deleted == {"ok": True}

    events = await _events(alice, boiler)
    assert [event["event_type"] for event in events] == [
        "maintenance_removed",
        "maintenance_updated",
        "maintenance_done",
        "maintenance_added",
        "created",
    ]
    removed, updated, completed, added = (event["payload"] for event in events[:4])
    ref = {"id": entry["id"], "title": "Descale"}
    assert added == {
        "maintenance": ref,
        "cost": "40.00",
        "currency": "EUR",
        "scheduled_on": "2026-11-05",
        "done_on": None,
    }
    assert completed == {
        "maintenance": ref,
        "fields": ["cost", "done_on"],
        "changes": {
            "cost": {"from": "40.00", "to": "45.00"},
            "done_on": {"from": None, "to": "2026-11-04"},
        },
    }
    assert updated == {
        "maintenance": {"id": entry["id"], "title": "Descale tank"},
        "fields": ["title", "done_on", "notes"],
        "changes": {
            "title": {"from": "Descale", "to": "Descale tank"},
            "done_on": {"from": "2026-11-04", "to": None},
        },
    }
    assert removed == {"maintenance": {"id": entry["id"], "title": "Descale tank"}, "done_on": None}
    assert (await alice.ok("GET", _path(boiler)))["items"] == []
    status, body, _ = await alice.call("DELETE", _path(boiler, entry))
    assert (status, body["detail"]["code"]) == (404, "maintenance.not_found")


async def test_only_a_planned_entry_given_a_done_day_is_done(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    planned = await alice.ok("POST", _path(bike), {"title": "Chain", "notes": "Oil it"})
    done = await alice.ok("POST", _path(bike), {"title": "Tyres", "done_on": "2026-05-01"})

    # A planned one renamed, one done moved to another day, notes alone,
    # notes sent as they are: none of these completes anything.
    await alice.ok("PATCH", _path(bike, planned), {"title": "Chain and gears"})
    await alice.ok("PATCH", _path(bike, done), {"done_on": "2026-05-02"})
    await alice.ok("PATCH", _path(bike, planned), {"notes": "Oil it well"})
    await alice.ok("PATCH", _path(bike, planned), {"notes": "Oil it well", "done_on": None})

    # Every history entry written, those History shows a done entry in place of too.
    async with api_database.session_factory() as db:
        events = (
            (
                await db.execute(
                    select(ThingEvent)
                    .where(
                        ThingEvent.thing_id == UUID(bike["id"]), ThingEvent.event_type != "created"
                    )
                    .order_by(ThingEvent.created_at.desc(), ThingEvent.id.desc())
                )
            )
            .scalars()
            .all()
        )
    assert [(event.event_type, event.payload.get("fields")) for event in events] == [
        ("maintenance_updated", ["notes"]),
        ("maintenance_updated", ["done_on"]),
        ("maintenance_updated", ["title"]),
        ("maintenance_added", None),
        ("maintenance_added", None),
    ]
    assert events[0].payload["changes"] == {}


async def test_two_adds_at_once_never_pass_the_limit(postgres_schema_database: str) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(3):
            shed = await alice.thing(f"Shed {round_number}")
            first = await alice.ok("POST", _path(shed), {"title": "First"})
            async with database.session_factory() as db:
                workspace_id = await _workspace_of(db, first["id"])
                db.add_all(
                    ThingMaintenance(
                        workspace_id=workspace_id, thing_id=UUID(shed["id"]), title=f"Entry {n}"
                    )
                    for n in range(498)
                )
                await db.commit()
            answers = await asyncio.gather(
                *(alice.call("POST", _path(shed), {"title": f"Racer {n}"}) for n in range(4))
            )
            assert sorted(status for status, _body, _ in answers) == [201, 409, 409, 409]
            listed = await alice.ok("GET", _path(shed))
            assert len(listed["items"]) == 500


async def test_clearing_the_cost_clears_its_currency_and_a_new_cost_keeps_the_old_one(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    van = await alice.thing("Van")
    entry = await alice.ok("POST", _path(van), {"title": "Paint", "cost": "10", "currency": "PLN"})

    priced = await alice.ok("PATCH", _path(van, entry), {"cost": "12"})
    assert (priced["cost"], priced["currency"]) == ("12.00", "PLN")
    cleared = await alice.ok("PATCH", _path(van, entry), {"cost": None})
    assert (cleared["cost"], cleared["currency"]) == (None, None)
    # Priced again without naming a currency: the workspace's.
    again = await alice.ok("PATCH", _path(van, entry), {"cost": "3"})
    assert (again["cost"], again["currency"]) == ("3.00", "EUR")
    moved = await alice.ok("PATCH", _path(van, entry), {"currency": "usd"})
    assert (moved["cost"], moved["currency"]) == ("3.00", "USD")


async def test_what_does_not_fit_answers_422_and_writes_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    saw = await alice.thing("Saw")
    entry = await alice.ok("POST", _path(saw), {"title": "Sharpen"})

    for wrong in (
        {"title": ""},
        {"title": "   "},
        {"title": "Two\nlines"},
        {"title": "x" * 201},
        {"title": "Oil", "cost": "-1"},
        {"title": "Oil", "cost": "1.005"},
        {"title": "Oil", "cost": "10000000000000"},
        {"title": "Oil", "cost": "5", "currency": "EURO"},
        {"title": "Oil", "done_on": "not a day"},
        {"title": "Oil", "notes": "x" * 20_001},
        {"title": "Oil", "colour": "red"},
        {"cost": "5"},
    ):
        status, body, _ = await alice.call("POST", _path(saw), wrong)
        assert status == 422, (wrong, body)
    for wrong in ({"title": None}, {"cost": "-0.01"}, {"currency": "e1r"}):
        status, body, _ = await alice.call("PATCH", _path(saw, entry), wrong)
        assert status == 422, (wrong, body)

    listed = await alice.ok("GET", _path(saw))
    assert [(item["title"], item["cost"]) for item in listed["items"]] == [("Sharpen", None)]
    assert [event["event_type"] for event in await _events(alice, saw)] == [
        "maintenance_added",
        "created",
    ]


async def test_another_workspace_and_another_thing_answer_not_found(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    mine = await alice.thing("Mine")
    other = await alice.thing("Other")
    entry = await alice.ok("POST", _path(mine), {"title": "Secret service"})
    theirs = await bob.thing("Theirs")

    for method, path, payload in (
        ("GET", _path(mine), None),
        ("POST", _path(mine), {"title": "Sneaky"}),
        ("PATCH", _path(mine, entry), {"title": "Sneaky"}),
        ("DELETE", _path(mine, entry), None),
    ):
        status, body, _ = await bob.call(method, path, payload)
        assert status == 404, (method, path, body)
    # An entry named under a Thing it does not belong to.
    for person, thing in ((alice, other), (bob, theirs)):
        for method, payload in (("PATCH", {"title": "Moved"}), ("DELETE", None)):
            status, body, _ = await person.call(method, _path(thing, entry), payload)
            assert (status, body["detail"]["code"]) == (404, "maintenance.not_found"), (
                method,
                body,
            )

    listed = await alice.ok("GET", _path(mine))
    assert [item["title"] for item in listed["items"]] == ["Secret service"]
    assert (await bob.ok("GET", _path(theirs)))["items"] == []


async def test_viewers_read_entries_and_cannot_change_them(api_database) -> None:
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
    entry = await alice.ok("POST", _path(kettle), {"title": "Descale"})

    status, body, _ = await app_request(
        "GET", _path(kettle), headers=headers, client_host=carol.host
    )
    assert status == 200 and [item["title"] for item in body["items"]] == ["Descale"]
    for method, path, payload in (
        ("POST", _path(kettle), {"title": "More"}),
        ("PATCH", _path(kettle, entry), {"title": "Changed"}),
        ("DELETE", _path(kettle, entry), None),
    ):
        status, body, _ = await app_request(
            method, path, payload=payload, headers=headers, client_host=carol.host
        )
        assert status == 403, (method, body)


async def test_deleting_a_thing_deletes_its_entries_and_those_of_its_subtree(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    drill = await alice.thing("Drill", parent_id=garage["id"])
    kept = await alice.thing("Kept")
    for thing in (garage, drill, kept):
        await alice.ok("POST", _path(thing), {"title": f"{thing['name']} check"})

    await alice.ok("DELETE", f"/api/things/{garage['id']}", children="delete_subtree")

    async with api_database.session_factory() as db:
        titles = (await db.execute(select(ThingMaintenance.title))).scalars().all()
    assert titles == ["Kept check"]


async def test_a_thing_holds_at_most_the_limit(api_database) -> None:
    alice = await member(api_database, "alice")
    shed = await alice.thing("Shed")
    first = await alice.ok("POST", _path(shed), {"title": "First"})
    async with api_database.session_factory() as db:
        workspace_id = await _workspace_of(db, first["id"])
        db.add_all(
            ThingMaintenance(
                workspace_id=workspace_id,
                thing_id=UUID(shed["id"]),
                title=f"Entry {number}",
            )
            for number in range(498)
        )
        await db.commit()
    await alice.ok("POST", _path(shed), {"title": "Last one"})

    status, body, _ = await alice.call("POST", _path(shed), {"title": "One too many"})

    assert (status, body["detail"]["code"]) == (409, "maintenance.limit_reached")
    async with api_database.session_factory() as db:
        held = (await db.execute(select(func.count()).select_from(ThingMaintenance))).scalar_one()
    assert held == 500


async def _workspace_of(db, entry_id: str) -> UUID:
    return (
        await db.execute(
            select(ThingMaintenance.workspace_id).where(ThingMaintenance.id == UUID(entry_id))
        )
    ).scalar_one()


def _alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


async def test_migration_adds_the_table_and_the_database_keeps_the_money_rules(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0012_import_destination")
    workspace_id, thing_id = uuid4(), uuid4()
    engine = create_async_engine(database_url)
    insert_entry = text(
        "INSERT INTO thing_maintenance (id, workspace_id, thing_id, title, cost, currency)"
        " VALUES (:id, :workspace, :thing, 'Oil', :cost, :currency)"
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace_id},
            )
            await connection.execute(
                text(
                    "INSERT INTO things (id, workspace_id, name, name_key, created_at, updated_at)"
                    " VALUES (:id, :workspace, 'Car', 'car', now(), now())"
                ),
                {"id": thing_id, "workspace": workspace_id},
            )
        _alembic(database_url, "head")
        async with engine.begin() as connection:
            await connection.execute(
                insert_entry,
                {
                    "id": uuid4(),
                    "workspace": workspace_id,
                    "thing": thing_id,
                    "cost": "5.00",
                    "currency": "EUR",
                },
            )
        for cost, currency, rule in (
            ("-1.00", "EUR", "ck_thing_maintenance_cost"),
            ("5.00", "eur", "ck_thing_maintenance_currency"),
            ("5.00", None, "ck_thing_maintenance_costed_currency"),
        ):
            with pytest.raises(Exception, match=rule):
                async with engine.begin() as connection:
                    await connection.execute(
                        insert_entry,
                        {
                            "id": uuid4(),
                            "workspace": workspace_id,
                            "thing": thing_id,
                            "cost": cost,
                            "currency": currency,
                        },
                    )
        # Its Thing's delete takes the entry with it.
        async with engine.begin() as connection:
            await connection.execute(text("DELETE FROM things WHERE id = :id"), {"id": thing_id})
            left = (
                await connection.execute(text("SELECT count(*) FROM thing_maintenance"))
            ).scalar_one()
        assert left == 0
    finally:
        await engine.dispose()
