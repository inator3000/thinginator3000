"""A saved search keeps its pinned columns (``pins``) beside its columns:
the ones Columns holds at the table's left edge after Name, two at most.
A list saved before has none; a list saved without them takes none; they
come back as saved, change alone, and go through the workspace's export.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.export_support import fetch_export, import_own, own_zip
from tests.test_lists_api import SERVERS
from tests.test_lists_export import _lists, _with_lists
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_a_saved_search_keeps_its_pins_beside_its_columns(api_database) -> None:
    alice = await member(api_database, "alice")
    plain = await alice.ok("POST", "/api/lists", {"name": "Plain", "columns": ["name", "status"]})
    assert plain["pins"] == [], "saved without pins: none pinned"

    created = await alice.ok("POST", "/api/lists", {**SERVERS, "pins": ["server.ram", "place"]})
    assert created["pins"] == ["server.ram", "place"]
    saved = next(
        item
        for item in (await alice.ok("GET", "/api/lists"))["items"]
        if item["id"] == created["id"]
    )
    assert (saved["columns"], saved["pins"]) == (SERVERS["columns"], ["server.ram", "place"])

    # Pins change alone; columns sent alone keep them.
    changed = await alice.ok("PATCH", f"/api/lists/{created['id']}", {"pins": ["status"]})
    assert (changed["pins"], changed["columns"]) == (["status"], SERVERS["columns"])
    columns = ["name", "status", "maker"]
    kept = await alice.ok("PATCH", f"/api/lists/{created['id']}", {"columns": columns})
    assert (kept["columns"], kept["pins"]) == (columns, ["status"])
    cleared = await alice.ok("PATCH", f"/api/lists/{created['id']}", {"pins": []})
    assert cleared["pins"] == []
    assert (await alice.ok("GET", f"/api/lists/{created['id']}"))["pins"] == []


async def test_pins_are_two_distinct_columns_at_most_and_never_name(api_database) -> None:
    alice = await member(api_database, "pins")
    for pins in (
        ["name"],
        ["status", "place", "maker"],
        ["status", "status"],
        ["server ram"],
        "status",
    ):
        status, _body, _ = await alice.call("POST", "/api/lists", {"name": "x", "pins": pins})
        assert status == 422, pins
    created = await alice.ok("POST", "/api/lists", {"name": "ok", "pins": ["status"]})
    for patch in ({"pins": None}, {"pins": ["name", "status"]}, {"pins": ["a.b", "c.d", "e.f"]}):
        status, _body, _ = await alice.call("PATCH", f"/api/lists/{created['id']}", patch)
        assert status == 422, patch
    assert (await alice.ok("GET", f"/api/lists/{created['id']}"))["pins"] == ["status"]


async def test_the_export_carries_the_pins_and_one_from_before_brings_none(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("POST", "/api/lists", {**SERVERS, "pins": ["status", "server.ram"]})
    await alice.ok("POST", "/api/lists", {"name": "Unpinned", "q": "is:place"})
    bob = await member(api_database, "bob")
    await import_own(api_database, bob, (await fetch_export(alice)).raw)
    lists = await _lists(bob)
    assert lists["Servers by RAM"]["pins"] == ["status", "server.ram"]
    assert lists["Unpinned"]["pins"] == []

    # An archive from before pins, and one with pins no list could keep.
    carol = await member(api_database, "carol")
    archive = _with_lists(
        own_zip([{"id": "t1", "name": "Thing 1"}]),
        {
            "lists": [
                {
                    "name": "Old",
                    "kind": "dynamic",
                    "view": "table",
                    "columns": ["name"],
                    "sort": "name",
                },
                {
                    "name": "Odd",
                    "kind": "dynamic",
                    "view": "table",
                    "columns": ["name", "status"],
                    "sort": "name",
                    "pins": ["name", "bad column!", 5, "status", "status", "place", "maker"],
                },
            ]
        },
    )
    await import_own(api_database, carol, archive)
    lists = await _lists(carol)
    assert lists["Old"]["pins"] == []
    assert lists["Odd"]["pins"] == ["status", "place"], "the first two it can keep"
