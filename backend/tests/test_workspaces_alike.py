"""Two workspaces that hold the same-looking things stay apart.

What one workspace holds never counts towards another's limits, never comes
with its export, and an archive imported into both lands whole in each. Every
test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own
PostgreSQL database.
"""

from __future__ import annotations

import json

import pytest

from app.application.lists.commands import MAX_LISTS
from app.contracts.dashboard import DASHBOARDS_MAX as MAX_DASHBOARDS
from tests.app_http import app_request
from tests.export_support import fetch_export, import_own, own_zip, things_by_name
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _in(who: Member, workspace_id: str, method: str, path: str, payload: dict | None = None):
    """A call as ``who`` in one of their workspaces, as the app's client names it."""

    return await app_request(
        method,
        path,
        payload=payload,
        headers={"authorization": f"Bearer {who.token}", "x-workspace-id": workspace_id},
        client_host=who.host,
    )


async def test_a_members_own_pages_in_one_workspace_leave_room_in_another(api_database) -> None:
    alice = await member(api_database, "alice")
    (home,) = (await alice.ok("GET", "/api/workspaces"))["workspaces"]
    other = await alice.ok("POST", "/api/workspaces", {"name": "Garage club"})
    for number in range(MAX_DASHBOARDS):
        status, body, _ = await _in(
            alice, other["id"], "POST", "/api/dashboards", {"name": f"Mine {number}"}
        )
        assert status == 201, body
    status, body, _ = await _in(alice, other["id"], "POST", "/api/dashboards", {"name": "One more"})
    assert (status, body["detail"]["code"]) == (422, "dashboard.limit"), body

    status, body, _ = await _in(alice, home["id"], "POST", "/api/dashboards", {"name": "Mine"})

    assert status == 201, body


async def test_shared_pages_of_another_workspace_leave_room_here(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    held = len((await bob.ok("GET", "/api/dashboards"))["dashboards"])
    for number in range(MAX_DASHBOARDS - held):
        await bob.ok("POST", "/api/dashboards", {"name": f"Team {number}", "scope": "shared"})

    status, body, _ = await alice.call(
        "POST", "/api/dashboards", {"name": "Team", "scope": "shared"}
    )

    assert status == 201, body


async def test_another_workspaces_lists_leave_room_for_lists_here(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    for number in range(MAX_LISTS):
        await bob.ok(
            "POST", "/api/lists", {"kind": "dynamic", "name": f"List {number}", "q": "box"}
        )

    status, body, _ = await alice.call(
        "POST", "/api/lists", {"kind": "dynamic", "name": "List 0", "q": "box"}
    )

    assert status == 201, body


async def test_the_workspace_export_carries_only_its_own_lists(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.ok("POST", "/api/lists", {"kind": "dynamic", "name": "Wish list", "q": "box"})
    await bob.ok("POST", "/api/lists", {"kind": "dynamic", "name": "Wish list", "q": "lamp"})
    await bob.ok("POST", "/api/lists", {"kind": "static", "name": "Bob's secret list"})

    export = await fetch_export(alice)

    lists = json.loads(export.file("lists.json"))["lists"]
    assert [(entry["name"], entry.get("q")) for entry in lists] == [("Wish list", "box")]


async def test_one_archive_imported_into_two_workspaces_lands_whole_in_each(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    archive = own_zip(
        [
            {"id": "t1", "name": "Shelf", "is_place": True},
            {"id": "t2", "name": "Box", "parent": "t1"},
        ]
    )

    for owner in (alice, bob):
        done = await import_own(api_database, owner, archive)
        assert done["status"] == "done", done

    for owner in (alice, bob):
        things = await things_by_name(owner)
        assert sorted(things) == ["Box", "Shelf"]
        assert things["Box"]["parent_id"] == things["Shelf"]["id"]
