"""Saved views: a workspace's named searches, filters, view and sort of its
Things. Every member lists them; owners and editors create, change and
delete them; a viewer only uses them."""

from __future__ import annotations

from uuid import UUID

import pytest

from db.models import WorkspaceMembership
from tests.app_http import app_request
from tests.things_support import member

pytestmark = pytest.mark.asyncio

SERVERS = {
    "name": "Servers by RAM",
    "q": "class:server gpu.vram>=12",
    "status": "owned",
    "tag": "homelab",
    "view": "table",
    "columns": ["name", "server.ram", "status", "server.motherboard", "place"],
    "sort": "field",
    "sort_field": "server.ram",
    "direction": "desc",
}


async def _joined(api_database, owner, label: str, role: str):
    """A member of ``owner``'s workspace in ``role``, and how it calls into it."""

    other = await member(api_database, label)
    workspace = (await owner.ok("GET", "/api/workspaces"))["default_workspace_id"]
    me = await other.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(me["id"]), role=role))
        await db.commit()
    headers = {"authorization": f"Bearer {other.token}", "x-workspace-id": workspace}

    async def call(method: str, path: str, payload: dict | None = None):
        status, body, _ = await app_request(
            method, path, payload=payload, headers=headers, client_host=other.host
        )
        return status, body

    return call


async def test_a_view_keeps_its_query_filters_view_columns_and_sort(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    created = await alice.ok("POST", "/api/saved-views", {**SERVERS, "place_id": garage["id"]})
    listed = (await alice.ok("GET", "/api/saved-views"))["items"]
    assert [view["id"] for view in listed] == [created["id"]]
    (view,) = listed
    assert {key: view[key] for key in SERVERS} == SERVERS
    assert view["place_id"] == garage["id"]

    # Another order of columns, saved into the same view, comes back in that order.
    columns = ["server.motherboard", "name", "maker"]
    await alice.ok("PATCH", f"/api/saved-views/{created['id']}", {"columns": columns})
    (view,) = (await alice.ok("GET", "/api/saved-views"))["items"]
    assert view["columns"] == columns
    assert view["sort_field"] == "server.ram", "what was not sent stays"

    # A rename keeps the rest; a new sort without a field clears the old field.
    renamed = await alice.ok(
        "PATCH", f"/api/saved-views/{created['id']}", {"name": "Big servers", "sort": "price"}
    )
    assert renamed["name"] == "Big servers" and renamed["columns"] == columns
    assert renamed["sort"] == "price" and renamed["sort_field"] is None

    gone = await alice.ok("DELETE", f"/api/saved-views/{created['id']}")
    assert gone == {"id": created["id"]}
    assert (await alice.ok("GET", "/api/saved-views"))["items"] == []


async def test_views_are_listed_by_name_and_a_name_is_taken_in_any_case(api_database) -> None:
    alice = await member(api_database, "names")
    for name in ("wanted", "Attic", "Servers"):
        await alice.ok("POST", "/api/saved-views", {"name": name})
    names = [view["name"] for view in (await alice.ok("GET", "/api/saved-views"))["items"]]
    assert names == ["Attic", "Servers", "wanted"]

    status, body, _ = await alice.call("POST", "/api/saved-views", {"name": "SERVERS"})
    assert status == 409 and body["detail"]["code"] == "view.name_taken"
    attic = next(
        view
        for view in (await alice.ok("GET", "/api/saved-views"))["items"]
        if view["name"] == "Attic"
    )
    status, body, _ = await alice.call(
        "PATCH", f"/api/saved-views/{attic['id']}", {"name": "servers"}
    )
    assert status == 409 and body["detail"]["code"] == "view.name_taken"
    # Its own name in another case is no clash.
    assert (await alice.ok("PATCH", f"/api/saved-views/{attic['id']}", {"name": "ATTIC"}))[
        "name"
    ] == "ATTIC"


async def test_a_view_refuses_a_state_the_list_could_not_show(api_database) -> None:
    alice = await member(api_database, "bad")
    for body in (
        {"name": "x", "sort": "field"},
        {"name": "x", "sort": "name", "sort_field": "server.ram"},
        # ``GET /things`` refuses this pair (thing.sort_conflict), so no view keeps it.
        {"name": "x", "sort": "created_desc", "direction": "asc"},
        {"name": "x", "columns": ["name", "name"]},
        {"name": "x", "columns": ["server ram"]},
        {"name": "x", "view": "grid"},
        {"name": "x", "columns": [f"c.f{i}" for i in range(41)]},
        {"name": " "},
    ):
        status, _body, _ = await alice.call("POST", "/api/saved-views", body)
        assert status == 422, body
    view = await alice.ok("POST", "/api/saved-views", {"name": "ok"})
    for patch in (
        {"sort_field": "server.ram"},
        {"direction": "asc"},
        {"sort": "updated_desc", "direction": "asc"},
        {"columns": None},
        {"name": None},
    ):
        status, _body, _ = await alice.call("PATCH", f"/api/saved-views/{view['id']}", patch)
        assert status == 422, patch
    kept = await alice.ok(
        "PATCH",
        f"/api/saved-views/{view['id']}",
        {"sort": "created_desc", "direction": "desc"},
    )
    assert (kept["sort"], kept["direction"]) == ("created_desc", "desc")
    # A sort sent alone drops the direction kept for the sort before it.
    await alice.ok("PATCH", f"/api/saved-views/{view['id']}", {"sort": "name", "direction": "asc"})
    alone = await alice.ok("PATCH", f"/api/saved-views/{view['id']}", {"sort": "created_desc"})
    assert (alone["sort"], alone["direction"]) == ("created_desc", None)


async def test_a_viewer_uses_the_views_and_cannot_change_them(api_database) -> None:
    alice = await member(api_database, "owner")
    view = await alice.ok("POST", "/api/saved-views", SERVERS)
    viewer = await _joined(api_database, alice, "viewer", "viewer")

    status, body = await viewer("GET", "/api/saved-views")
    assert status == 200 and [item["name"] for item in body["items"]] == [SERVERS["name"]]
    for method, path, payload in (
        ("POST", "/api/saved-views", {"name": "Mine"}),
        ("PATCH", f"/api/saved-views/{view['id']}", {"name": "Renamed"}),
        ("DELETE", f"/api/saved-views/{view['id']}", None),
    ):
        status, _body = await viewer(method, path, payload)
        assert status == 403, (method, path, status)
    (kept,) = (await alice.ok("GET", "/api/saved-views"))["items"]
    assert kept["name"] == SERVERS["name"]


async def test_an_editor_creates_renames_and_deletes_views_the_owner_sees(api_database) -> None:
    alice = await member(api_database, "owner2")
    editor = await _joined(api_database, alice, "editor", "editor")

    status, made = await editor("POST", "/api/saved-views", {"name": "Wanted", "status": "wanted"})
    assert status == 201, made
    status, renamed = await editor("PATCH", f"/api/saved-views/{made['id']}", {"name": "Wishlist"})
    assert status == 200 and renamed["name"] == "Wishlist"
    (seen,) = (await alice.ok("GET", "/api/saved-views"))["items"]
    assert seen["name"] == "Wishlist" and seen["status"] == "wanted"
    status, _body = await editor("DELETE", f"/api/saved-views/{made['id']}")
    assert status == 200
    assert (await alice.ok("GET", "/api/saved-views"))["items"] == []


async def test_another_members_personal_workspace_keeps_its_views_to_itself(api_database) -> None:
    alice = await member(api_database, "mine")
    bob = await member(api_database, "theirs")
    view = await bob.ok("POST", "/api/saved-views", {"name": "Bob's"})
    assert (await alice.ok("GET", "/api/saved-views"))["items"] == []
    status, _body, _ = await alice.call("PATCH", f"/api/saved-views/{view['id']}", {"name": "x"})
    assert status == 404
    status, _body, _ = await alice.call("DELETE", f"/api/saved-views/{view['id']}")
    assert status == 404
