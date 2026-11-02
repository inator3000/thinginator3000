"""Homebox's maintenance entries become a Thing's maintenance entries, made
to fit an entry's bounds with a warning, and a second run adds none.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database, with its own file store and archive directory.
"""

from __future__ import annotations

import pytest

from tests.export_support import warning_counts
from tests.homebox_support import entity, homebox_zip, run_queued_import, upload_export
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _import(api_database, alice: Member, data: bytes) -> dict:
    status, preview = await upload_export(alice.token, alice.host, data, "export.zip")
    assert status == 201, preview
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)
    return await alice.ok("GET", f"/api/imports/{preview['id']}")


async def _entries(alice: Member, name: str) -> list[dict]:
    things = (await alice.ok("GET", "/api/things", limit=50))["items"]
    thing = next(item for item in things if item["name"] == name)
    return (await alice.ok("GET", f"/api/things/{thing['id']}/maintenance"))["items"]


async def test_entries_are_made_to_fit_and_a_second_run_adds_none(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    boiler = entity("Boiler")
    data = homebox_zip(
        [boiler],
        maintenance=[
            {
                "entity_id": boiler["id"],
                "name": "Чистка\nпальника " + "я" * 300,
                "description": "н" * 20_010,
                "date": "2025-05-04T00:00:00Z",
                "cost": 10**12,
            },
            {
                "entity_id": boiler["id"],
                "name": "Service",
                "scheduled_date": "2026-12-01T00:00:00Z",
                "cost": 999999999999.99,
            },
        ],
    )

    done = await _import(api_database, alice, data)

    assert done["result"]["maintenance"] == 2
    warnings = warning_counts(done["preview"]["warnings"])
    assert warnings["price_dropped"] == 1
    assert warnings["text_shortened"] == 2 and warnings["text_joined"] == 1
    entries = {entry["title"]: entry for entry in await _entries(alice, "Boiler")}
    long = entries["Чистка пальника " + "я" * 184]
    assert (long["cost"], long["currency"], long["done_on"]) == (None, None, "2025-05-04")
    assert len(long["notes"]) == 20_000
    service = entries["Service"]
    assert (service["cost"], service["currency"], service["scheduled_on"]) == (
        "999999999999.99",
        "EUR",
        "2026-12-01",
    )

    again = await _import(api_database, alice, data)
    assert again["result"]["maintenance"] == 0
    assert len(await _entries(alice, "Boiler")) == 2


async def test_a_thing_keeps_its_first_entries_up_to_the_limit(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bike, van, car = entity("Bike"), entity("Van"), entity("Car")
    data = homebox_zip(
        [bike, van, car],
        maintenance=[
            *({"entity_id": bike["id"], "name": f"Check {n}"} for n in range(502)),
            # Exactly as many as a Thing holds: all of them, no warning.
            *({"entity_id": van["id"], "name": f"Wash {n}"} for n in range(500)),
            {"entity_id": car["id"], "name": "Oil"},
        ],
    )

    done = await _import(api_database, alice, data)

    assert warning_counts(done["preview"]["warnings"])["maintenance_capped"] == 1
    assert done["preview"]["counts"]["maintenance"] == 1001
    titles = {entry["title"] for entry in await _entries(alice, "Bike")}
    assert len(titles) == 500 and "Check 499" in titles and "Check 500" not in titles
    assert len(await _entries(alice, "Van")) == 500
    assert [entry["title"] for entry in await _entries(alice, "Car")] == ["Oil"]
