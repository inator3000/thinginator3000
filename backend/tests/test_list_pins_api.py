"""A saved search keeps its pinned columns (``pins``) beside its columns:
the ones Columns holds at the table's left edge after Name, two at most.
A list saved before has none; a list saved without them takes none; they
come back as saved, change alone, and go through the workspace's export.
A pin is one of the list's columns: one its columns lack is not kept, so a
saved search never holds a column it does not show.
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
    await alice.ok("POST", "/api/lists", {"name": "Unpinned", "q": "has:children"})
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
                    "columns": ["name", "status", "place", "maker"],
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


async def test_a_pin_the_columns_lack_is_not_kept(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    hidden = await alice.ok(
        "POST",
        "/api/lists",
        {"name": "Hidden", "columns": ["name", "status"], "pins": ["server.ram"]},
    )
    assert hidden["pins"] == [], "server.ram is not shown: not pinned"
    shown = await alice.ok(
        "POST",
        "/api/lists",
        {
            "name": "Shown",
            "columns": ["name", "status", "server.ram"],
            "pins": ["server.ram", "status"],
        },
    )
    assert shown["pins"] == ["server.ram", "status"]
    # Columns that leave a pinned one out take its pin with it.
    narrowed = await alice.ok("PATCH", f"/api/lists/{shown['id']}", {"columns": ["name", "status"]})
    assert (narrowed["columns"], narrowed["pins"]) == (["name", "status"], ["status"])
    # Pins sent alone are checked against the columns the list has.
    pinned = await alice.ok("PATCH", f"/api/lists/{shown['id']}", {"pins": ["maker", "status"]})
    assert pinned["pins"] == ["status"]
    # A list with no columns of its own shows the default ones: only pins among them stay.
    bare = await alice.ok("POST", "/api/lists", {"name": "Bare", "pins": ["server.ram", "status"]})
    assert (bare["columns"], bare["pins"]) == ([], ["status"])

    # An archive's list keeps only the pins among its columns.
    bob = await member(api_database, "bob")
    archive = _with_lists(
        own_zip([{"id": "t1", "name": "Thing 1"}]),
        {
            "lists": [
                {
                    "name": "Hidden pin",
                    "kind": "dynamic",
                    "view": "table",
                    "columns": ["name", "status", "place"],
                    "sort": "name",
                    "pins": ["server.ram", "status", "place"],
                },
                {
                    "name": "Default columns",
                    "kind": "dynamic",
                    "view": "table",
                    "columns": [],
                    "sort": "name",
                    "pins": ["server.ram", "status", "place"],
                },
            ]
        },
    )
    await import_own(api_database, bob, archive)
    # The hidden one takes none of the two places: the next two shown are kept.
    lists = await _lists(bob)
    assert lists["Hidden pin"]["pins"] == ["status", "place"]
    # With no columns of its own, the default ones decide which pins it keeps.
    assert lists["Default columns"]["pins"] == ["status", "place"]
