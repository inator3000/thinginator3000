"""An API token acts in the workspace picked when it was made.

Settings → API tokens asks which of the account's workspaces a new token is
for, and lists the account's tokens of every workspace it is in, each naming
its own (backend-kit 2.22.0, ``token_every_workspace``).
"""

from __future__ import annotations

import pytest

from tests.app_http import app_request
from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_a_token_made_for_another_workspace_acts_only_there(api_database) -> None:
    alice = await member(api_database, "alice")
    home = await personal_id(alice)
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]

    # Made while Home is open, for the Workshop.
    status, token, _ = await call_in(
        alice, home, "POST", "/api/tokens", {"name": "script", "workspaceId": workshop}
    )
    assert status == 200, token
    assert token["workspace_id"] == workshop
    status, _body, _ = await call_in(alice, workshop, "POST", "/api/things", {"name": "Saw"})
    assert status < 300

    as_token = {"x-api-token": token["plaintext"]}
    status, things, _ = await app_request(
        "GET", "/api/things", headers=as_token, client_host=alice.host
    )
    assert status == 200, things
    assert [one["name"] for one in things["items"]] == ["Saw"]
    status, refused, _ = await app_request(
        "GET",
        "/api/things",
        headers={**as_token, "x-workspace-id": home},
        client_host=alice.host,
    )
    assert status == 403, refused
    assert refused["detail"]["code"] == "workspace_mismatch"


async def test_the_list_names_the_tokens_of_every_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    home = await personal_id(alice)
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    for name, workspace_id in (("home sync", home), ("workshop sync", workshop)):
        status, made, _ = await call_in(
            alice, home, "POST", "/api/tokens", {"name": name, "workspaceId": workspace_id}
        )
        assert status == 200, made

    # Two workspaces and no X-Workspace-ID: the list needs none.
    listed = await alice.ok("GET", "/api/tokens")
    assert {one["name"]: one["workspace_id"] for one in listed} == {
        "home sync": home,
        "workshop sync": workshop,
    }
    workshop_token = next(one for one in listed if one["workspace_id"] == workshop)
    status, _body, _ = await call_in(alice, home, "DELETE", f"/api/tokens/{workshop_token['id']}")
    assert status == 200
    assert [one["name"] for one in await alice.ok("GET", "/api/tokens")] == ["home sync"]


async def test_a_workspace_the_account_is_not_in_cannot_be_picked(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]

    status, refused, _ = await bob.call(
        "POST", "/api/tokens", {"name": "probe", "workspaceId": workshop}
    )
    assert status == 404, refused
    assert refused["detail"]["code"] == "workspace_not_found"
    assert await bob.ok("GET", "/api/tokens") == []


async def test_a_viewer_mints_a_token_that_acts_as_a_viewer(api_database) -> None:
    alice = await member(api_database, "alice")
    carol = await member(api_database, "carol")
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, carol, workshop, "viewer")

    status, token, _ = await carol.call(
        "POST", "/api/tokens", {"name": "read only", "workspaceId": workshop}
    )
    assert status == 200, token
    as_token = {"x-api-token": token["plaintext"]}
    status, _body, _ = await app_request(
        "GET", "/api/things", headers=as_token, client_host=carol.host
    )
    assert status == 200
    status, _body, _ = await app_request(
        "POST", "/api/things", payload={"name": "Saw"}, headers=as_token, client_host=carol.host
    )
    assert status == 403
