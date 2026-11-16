"""A workspace's default search: the query its Things page lays the search box
over. It is ``status:owned -is:place`` until someone sets another; owners and
editors change it (``PUT /api/workspaces/{id}/default-search``), every
member reads it (the workspace's detail and ``GET /api/settings``). A query the workspace could not search by is
refused as a search is; '' searches everything.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _default(who, space: str) -> str:
    status, body, _ = await call_in(who, space, "GET", "/api/settings")
    assert status == 200, body
    detail = await who.ok("GET", f"/api/workspaces/{space}")
    assert detail["default_search"] == body["default_search"]
    return body["default_search"]


async def _set(who, space: str, text: str):
    return await who.call(
        "PUT", f"/api/workspaces/{space}/default-search", {"default_search": text}
    )


async def test_a_workspace_starts_with_what_one_owns_without_places(api_database) -> None:
    alice = await member(api_database, "alice")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})

    assert await _default(alice, await personal_id(alice)) == "status:owned -is:place"
    assert await _default(alice, workshop["id"]) == "status:owned -is:place"


async def test_the_default_search_is_the_workspaces_own_and_saved(api_database) -> None:
    alice = await member(api_database, "alice")
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    home = await personal_id(alice)

    status, body, _ = await _set(alice, workshop, " tag:lab ")
    assert (status, body["default_search"]) == (200, "tag:lab")
    assert await _default(alice, workshop) == "tag:lab"
    assert await _default(alice, home) == "status:owned -is:place"
    # Changing the other settings keeps it.
    await call_in(alice, workshop, "PUT", "/api/settings", {"default_currency": "UAH"})
    assert await _default(alice, workshop) == "tag:lab"

    # Everything: an empty default.
    status, body, _ = await _set(alice, workshop, "")
    assert (status, body["default_search"]) == (200, "")
    assert await _default(alice, workshop) == ""


@pytest.mark.parametrize(
    ("query", "pointed"),
    [
        ("status:owned (tag:lab", "("),
        ("colour:red", "colour"),
        ("class:router", "router"),
        ("-status:any", "-status:any"),
        ("x" * 501, "x"),
    ],
)
async def test_a_default_it_could_not_search_by_is_refused(api_database, query, pointed) -> None:
    alice = await member(api_database, "alice")
    space = await personal_id(alice)

    status, body, _ = await _set(alice, space, query)
    assert status == 422, body
    detail = body["detail"]
    assert detail["code"] == "thing.query_invalid"
    assert query[detail["params"]["start"] : detail["params"]["end"]].startswith(pointed)
    assert await _default(alice, space) == "status:owned -is:place"


async def test_owners_and_editors_change_it_and_every_member_reads_it(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    await joined(alice, carol, space, "viewer")

    status, _body, _ = await _set(bob, space, "status:any")
    assert status == 200
    status, body, _ = await _set(carol, space, "")
    assert (status, body["detail"]["code"]) == (403, "workspace.editor_required")
    dave = await member(api_database, "dave")
    status, _body, _ = await _set(dave, space, "")
    assert status == 404
    for who in (alice, bob, carol):
        assert await _default(who, space) == "status:any"
