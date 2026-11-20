"""Lists: a workspace's named lists of its Things. A dynamic one is a saved
search (its search, filters, view and sort); a static one holds the Things
put in it, in its own order, each with a note. Every member reads them;
owners and editors create, change and delete them; a viewer only uses them."""

from __future__ import annotations

from uuid import UUID

import pytest

from db.models import WorkspaceMembership
from tests.app_http import app_request
from tests.things_support import member, read_definition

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

    async def read(path: str):
        return await read_definition(path, headers=headers, client_host=other.host)

    # A dashboard definition as their editor reads it (``Read``).
    call.read = read  # type: ignore[attr-defined]
    return call


async def test_a_dynamic_list_keeps_its_query_filters_view_columns_and_sort(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    created = await alice.ok("POST", "/api/lists", {**SERVERS, "place_id": garage["id"]})
    listed = (await alice.ok("GET", "/api/lists"))["items"]
    assert [view["id"] for view in listed] == [created["id"]]
    (view,) = listed
    assert {key: view[key] for key in SERVERS} == SERVERS
    assert view["place_id"] == garage["id"]
    assert (view["kind"], view["item_count"]) == ("dynamic", None), "a list is dynamic unnamed"

    # Another order of columns, saved into the same view, comes back in that order.
    columns = ["server.motherboard", "name", "maker"]
    await alice.ok("PATCH", f"/api/lists/{created['id']}", {"columns": columns})
    (view,) = (await alice.ok("GET", "/api/lists"))["items"]
    assert view["columns"] == columns
    assert view["sort_field"] == "server.ram", "what was not sent stays"

    # A rename keeps the rest; a new sort without a field clears the old field.
    renamed = await alice.ok(
        "PATCH", f"/api/lists/{created['id']}", {"name": "Big servers", "sort": "price"}
    )
    assert renamed["name"] == "Big servers" and renamed["columns"] == columns
    assert renamed["sort"] == "price" and renamed["sort_field"] is None

    gone = await alice.ok("DELETE", f"/api/lists/{created['id']}")
    assert gone == {"id": created["id"]}
    assert (await alice.ok("GET", "/api/lists"))["items"] == []


async def test_lists_are_listed_by_name_and_a_name_is_taken_in_any_case(api_database) -> None:
    alice = await member(api_database, "names")
    for name in ("wanted", "Attic", "Servers"):
        await alice.ok("POST", "/api/lists", {"name": name})
    names = [view["name"] for view in (await alice.ok("GET", "/api/lists"))["items"]]
    assert names == ["Attic", "Servers", "wanted"]

    status, body, _ = await alice.call("POST", "/api/lists", {"name": "SERVERS"})
    assert status == 409 and body["detail"]["code"] == "list.name_taken"
    attic = next(
        view for view in (await alice.ok("GET", "/api/lists"))["items"] if view["name"] == "Attic"
    )
    status, body, _ = await alice.call("PATCH", f"/api/lists/{attic['id']}", {"name": "servers"})
    assert status == 409 and body["detail"]["code"] == "list.name_taken"
    # Its own name in another case is no clash.
    assert (await alice.ok("PATCH", f"/api/lists/{attic['id']}", {"name": "ATTIC"}))[
        "name"
    ] == "ATTIC"


async def test_a_list_refuses_a_state_the_things_list_could_not_show(api_database) -> None:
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
        status, _body, _ = await alice.call("POST", "/api/lists", body)
        assert status == 422, body
    view = await alice.ok("POST", "/api/lists", {"name": "ok"})
    for patch in (
        {"sort_field": "server.ram"},
        {"direction": "asc"},
        {"sort": "updated_desc", "direction": "asc"},
        {"columns": None},
        {"name": None},
    ):
        status, _body, _ = await alice.call("PATCH", f"/api/lists/{view['id']}", patch)
        assert status == 422, patch
    kept = await alice.ok(
        "PATCH",
        f"/api/lists/{view['id']}",
        {"sort": "created_desc", "direction": "desc"},
    )
    assert (kept["sort"], kept["direction"]) == ("created_desc", "desc")
    # A sort sent alone drops the direction kept for the sort before it.
    await alice.ok("PATCH", f"/api/lists/{view['id']}", {"sort": "name", "direction": "asc"})
    alone = await alice.ok("PATCH", f"/api/lists/{view['id']}", {"sort": "created_desc"})
    assert (alone["sort"], alone["direction"]) == ("created_desc", None)


async def test_a_list_is_not_saved_with_a_search_that_cannot_read(api_database) -> None:
    from sqlalchemy import update

    from db.models import ThingList

    alice = await member(api_database, "unreadable")
    for q in ("(((", "nokey:1", "lamp sort:nowhere"):
        status, body, _ = await alice.call("POST", "/api/lists", {"name": "Broken", "q": q})
        assert status == 422 and body["detail"]["code"] == "thing.query_invalid", q
        # Where in the search, for the field to point at.
        assert 0 <= body["detail"]["params"]["start"] < len(q), q
    assert (await alice.ok("GET", "/api/lists"))["items"] == []

    # A class or field the workspace has none of yet is no reason to refuse it.
    later = await alice.ok("POST", "/api/lists", {"name": "Later", "q": "class:server gpu.vram>8"})
    status, body, _ = await alice.call("PATCH", f"/api/lists/{later['id']}", {"q": "name:("})
    assert status == 422 and body["detail"]["code"] == "thing.query_invalid"
    assert (await alice.ok("GET", f"/api/lists/{later['id']}"))["q"] == "class:server gpu.vram>8"

    # One that stopped reading some other way stays editable while its search is kept.
    async with api_database.session_factory() as db:
        await db.execute(update(ThingList).where(ThingList.name == "Later").values(q="((("))
        await db.commit()
    renamed = await alice.ok(
        "PATCH", f"/api/lists/{later['id']}", {"name": "Renamed", "q": "(((", "view": "cards"}
    )
    assert (renamed["name"], renamed["q"]) == ("Renamed", "(((")


async def test_a_viewer_uses_the_lists_and_cannot_change_them(api_database) -> None:
    alice = await member(api_database, "owner")
    view = await alice.ok("POST", "/api/lists", SERVERS)
    viewer = await _joined(api_database, alice, "viewer", "viewer")

    status, body = await viewer("GET", "/api/lists")
    assert status == 200 and [item["name"] for item in body["items"]] == [SERVERS["name"]]
    for method, path, payload in (
        ("POST", "/api/lists", {"name": "Mine"}),
        ("PATCH", f"/api/lists/{view['id']}", {"name": "Renamed"}),
        ("DELETE", f"/api/lists/{view['id']}", None),
    ):
        status, _body = await viewer(method, path, payload)
        assert status == 403, (method, path, status)
    (kept,) = (await alice.ok("GET", "/api/lists"))["items"]
    assert kept["name"] == SERVERS["name"]


async def test_an_editor_creates_renames_and_deletes_lists_the_owner_sees(api_database) -> None:
    alice = await member(api_database, "owner2")
    editor = await _joined(api_database, alice, "editor", "editor")

    status, made = await editor("POST", "/api/lists", {"name": "Wanted", "status": "wanted"})
    assert status == 201, made
    status, renamed = await editor("PATCH", f"/api/lists/{made['id']}", {"name": "Wishlist"})
    assert status == 200 and renamed["name"] == "Wishlist"
    (seen,) = (await alice.ok("GET", "/api/lists"))["items"]
    assert seen["name"] == "Wishlist" and seen["status"] == "wanted"
    status, _body = await editor("DELETE", f"/api/lists/{made['id']}")
    assert status == 200
    assert (await alice.ok("GET", "/api/lists"))["items"] == []


async def test_another_members_personal_workspace_keeps_its_lists_to_itself(api_database) -> None:
    alice = await member(api_database, "mine")
    bob = await member(api_database, "theirs")
    view = await bob.ok("POST", "/api/lists", {"name": "Bob's"})
    assert (await alice.ok("GET", "/api/lists"))["items"] == []
    status, _body, _ = await alice.call("PATCH", f"/api/lists/{view['id']}", {"name": "x"})
    assert status == 404
    status, _body, _ = await alice.call("DELETE", f"/api/lists/{view['id']}")
    assert status == 404
