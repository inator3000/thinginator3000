"""Maintenance entries travel with their Thing through an export and an import.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its
own PostgreSQL database, with its own file store and archive directory.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.export_support import (
    events_of,
    fetch_export,
    import_own,
    own_zip,
    things_by_name,
    upload_own,
    warning_counts,
)
from tests.homebox_support import run_queued_import
from tests.things_support import member

pytestmark = pytest.mark.asyncio

KEPT = ("title", "notes", "cost", "currency", "scheduled_on", "done_on")


def _entries(listed: dict) -> list[dict]:
    return [{key: item[key] for key in KEPT} for item in listed["items"]]


async def test_a_round_trip_brings_each_things_entries(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})
    boiler = await alice.thing("Котел")
    await alice.thing("Lamp")
    path = f"/api/things/{boiler['id']}/maintenance"
    await alice.ok(
        "POST",
        path,
        {
            "title": "Чистка пальника",
            "notes": "Майстер Петро\nдзвонити",
            "cost": "1500",
            "done_on": "2026-02-03",
        },
    )
    await alice.ok(
        "POST",
        path,
        {"title": "Annual check", "cost": "80", "currency": "USD", "scheduled_on": "2026-12-01"},
    )
    await alice.ok("POST", path, {"title": "Look at the pressure"})
    before = await alice.ok("GET", path)

    export = await fetch_export(alice)
    exported = {thing["name"]: thing for thing in export.document["things"]}
    assert [
        {key: value for key, value in entry.items() if key != "created_at"}
        for entry in exported["Котел"]["maintenance"]
    ] == [
        {
            "title": "Чистка пальника",
            "notes": "Майстер Петро\nдзвонити",
            "cost": "1500.00",
            "currency": "UAH",
            "done_on": "2026-02-03",
        },
        {"title": "Annual check", "cost": "80.00", "currency": "USD", "scheduled_on": "2026-12-01"},
        {"title": "Look at the pressure"},
    ]
    assert all("created_at" in entry for entry in exported["Котел"]["maintenance"])
    # Nothing to carry: no key at all.
    assert "maintenance" not in exported["Lamp"]

    status, preview = await upload_own(bob, export.raw)
    assert status == 201 and preview["preview"]["counts"]["maintenance"] == 3, preview
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    done = await bob.ok("GET", f"/api/imports/{preview['id']}")
    assert done["result"]["maintenance"] == 3

    theirs = (await things_by_name(bob))["Котел"]
    after = await bob.ok("GET", f"/api/things/{theirs['id']}/maintenance")
    assert _entries(after) == _entries(before)
    # Each keeps when it was written down.
    assert sorted(item["created_at"] for item in after["items"]) == sorted(
        item["created_at"] for item in before["items"]
    )
    assert (
        after["spent"] == [{"currency": "UAH", "total": "1500.00", "entries": 1}] == before["spent"]
    )
    # Their history came with them as it was.
    assert sorted(
        event["payload"]["maintenance"]["title"]
        for event in await events_of(bob, theirs)
        if event["event_type"] == "maintenance_added"
    ) == ["Annual check", "Look at the pressure", "Чистка пальника"]

    # The same export again adds no entries.
    again = await import_own(api_database, bob, export.raw)
    assert again["result"]["maintenance"] == 0
    assert _entries(await bob.ok("GET", f"/api/things/{theirs['id']}/maintenance")) == _entries(
        before
    )


async def test_hand_made_entries_are_made_to_fit(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    entries = [
        {"title": "Long " + "x" * 300, "cost": "12.345", "done_on": "2026-01-02"},
        {"title": "Two\nlines", "cost": "-5", "currency": "USD"},
        {"title": "", "cost": "7", "currency": "usd", "scheduled_on": "someday"},
        {"cost": "nonsense", "notes": "bad\x00text"},
        {"title": "Big", "cost": "1000000000000"},
        {"title": 5, "currency": "USD", "done_on": "2026-13-45", "created_at": "yesterday"},
        "not an entry",
    ]
    data = own_zip(
        [
            {"id": "t1", "name": "Boiler", "maintenance": entries},
            {"id": "t2", "name": "Lamp", "maintenance": "not a list"},
        ]
    )

    result = await import_own(api_database, bob, data)

    things = await things_by_name(bob)
    listed = await bob.ok("GET", f"/api/things/{things['Boiler']['id']}/maintenance")
    by_title = {item["title"]: item for item in listed["items"]}
    assert set(by_title) == {"Long " + "x" * 195, "Two lines", "Maintenance", "Big"}
    long = by_title["Long " + "x" * 195]
    assert (long["cost"], long["currency"], long["done_on"]) == ("12.34", "EUR", "2026-01-02")
    assert (by_title["Two lines"]["cost"], by_title["Two lines"]["currency"]) == (None, None)
    assert (by_title["Big"]["cost"], by_title["Big"]["currency"]) == (None, None)
    nameless = [item for item in listed["items"] if item["title"] == "Maintenance"]
    assert {(item["cost"], item["currency"], item["notes"]) for item in nameless} == {
        (None, None, "badtext"),
        ("7.00", "EUR", None),
        # A currency without a cost is no money.
        (None, None, None),
    }
    assert all(item["scheduled_on"] is None and item["done_on"] is None for item in nameless)
    assert (await bob.ok("GET", f"/api/things/{things['Lamp']['id']}/maintenance"))["items"] == []
    warnings = warning_counts(result["preview"]["warnings"])
    # -5, "nonsense" and 10^12 are no cost. Details left out: "usd" (no
    # currency), "someday", the number for a title, the 13th month, "yesterday"
    # and the list that is a string; an empty title is no detail.
    assert warnings["price_dropped"] == 3
    assert warnings["detail_left_out"] == 6
    assert (warnings["text_shortened"], warnings["text_joined"]) == (1, 1)


async def test_entries_past_the_limit_are_left_out_with_a_warning(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    entries = [{"title": f"Entry {number}"} for number in range(502)]
    data = own_zip([{"id": "t1", "name": "Bike", "maintenance": entries}])

    result = await import_own(api_database, bob, data)

    bike = (await things_by_name(bob))["Bike"]
    listed = await bob.ok("GET", f"/api/things/{bike['id']}/maintenance")
    assert len(listed["items"]) == 500
    assert "Entry 501" not in {item["title"] for item in listed["items"]}
    assert warning_counts(result["preview"]["warnings"])["maintenance_left_out"] == 2
    assert result["result"]["maintenance"] == 500


def _old_history(name: str, at: str, **payload) -> dict:
    """A ``maintenance`` history entry as Homebox imports wrote them before 0014."""

    return {
        "type": "maintenance",
        "at": at,
        "payload": {"name": name, "source": "homebox", **payload},
    }


async def test_an_export_made_before_0014_brings_its_old_history_as_entries(
    api_database, storage
) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Boiler",
                "maintenance": [{"title": "Own entry"}],
                "events": [
                    _old_history(
                        "New brushes",
                        "2025-05-04T12:00:00+00:00",
                        description="Both sides",
                        cost="12.50",
                        currency="UAH",
                        date="2025-05-04",
                        scheduled=False,
                    ),
                    _old_history(
                        "Next descale",
                        "2099-01-01T12:00:00+00:00",
                        cost=None,
                        currency=None,
                        date="2099-01-01",
                        scheduled=True,
                    ),
                    _old_history("Some day", "2025-01-01T12:00:00+00:00", cost="7", currency="usd"),
                    # Hand-edited: no name, no time.
                    {"type": "maintenance", "payload": {"name": "", "date": "2025-02-01"}},
                    {
                        "type": "updated",
                        "at": "2025-06-01T10:00:00+00:00",
                        "payload": {"fields": []},
                    },
                ],
            }
        ]
    )

    status, preview = await upload_own(bob, data)
    assert status == 201
    assert (
        preview["preview"]["counts"]["maintenance"],
        preview["preview"]["counts"]["history"],
    ) == (5, 1)
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    boiler = (await things_by_name(bob))["Boiler"]
    listed = await bob.ok("GET", f"/api/things/{boiler['id']}/maintenance")
    entries = {item["title"]: item for item in listed["items"]}
    assert {key: entries["New brushes"][key] for key in KEPT} == {
        "title": "New brushes",
        "notes": "Both sides",
        "cost": "12.50",
        "currency": "UAH",
        "scheduled_on": None,
        "done_on": "2025-05-04",
    }
    assert entries["New brushes"]["created_at"].startswith("2025-05-04T12:00:00")
    planned = entries["Next descale"]
    assert (planned["scheduled_on"], planned["done_on"], planned["cost"]) == (
        "2099-01-01",
        None,
        None,
    )
    # Not written in the future.
    assert planned["created_at"] < "2099"
    # Not scheduled, no day: planned for no day; "usd" is no currency: the export's.
    undated = entries["Some day"]
    assert (undated["scheduled_on"], undated["done_on"], undated["cost"], undated["currency"]) == (
        None,
        None,
        "7.00",
        "EUR",
    )
    assert "Own entry" in entries
    nameless = entries["Maintenance"]
    # No time of its own: written when imported.
    assert nameless["done_on"] == "2025-02-01"
    assert nameless["created_at"][:10] == datetime.now(UTC).date().isoformat()
    history = [event["event_type"] for event in await events_of(bob, boiler)]
    assert sorted(history) == ["imported", "updated"]


async def test_old_history_entries_count_toward_the_limit(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {
                "id": "t1",
                "name": "Bike",
                "maintenance": [{"title": f"Entry {n}"} for n in range(499)],
                "events": [
                    _old_history("Kept", "2025-01-01T12:00:00+00:00"),
                    _old_history("Left out", "2025-01-02T12:00:00+00:00"),
                ],
            }
        ]
    )

    result = await import_own(api_database, bob, data)

    bike = (await things_by_name(bob))["Bike"]
    titles = {
        item["title"]
        for item in (await bob.ok("GET", f"/api/things/{bike['id']}/maintenance"))["items"]
    }
    assert len(titles) == 500 and "Kept" in titles and "Left out" not in titles
    assert warning_counts(result["preview"]["warnings"])["maintenance_left_out"] == 1
