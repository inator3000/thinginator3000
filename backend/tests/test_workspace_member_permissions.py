"""What each row of a workspace's members says the caller may do
(``can_remove``, ``can_change_role``, ``reasons``), and that the server
refuses the same actions, whatever the page offers.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tests.app_http import app_request
from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import PASSWORD, member

pytestmark = pytest.mark.asyncio


def rows(detail: dict) -> dict[str, dict]:
    return {one["user_id"]: one for one in detail["members"]}


def flags(row: dict) -> tuple:
    return (row["can_remove"], row["can_change_role"], row["reasons"])


async def user_id(who) -> str:
    return (await who.ok("GET", "/api/auth/me"))["id"]


async def test_an_owner_may_remove_and_change_others_but_not_remove_themselves(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    alice_id, bob_id = await user_id(alice), await user_id(bob)

    seen = rows(await alice.ok("GET", f"/api/workspaces/{space}"))
    assert flags(seen[bob_id]) == (True, True, {"remove": None, "change_role": None})
    # The only owner: not removable (that is leaving) and stays an owner.
    assert flags(seen[alice_id]) == (
        False,
        False,
        {
            "remove": "That’s you: leave from General",
            "change_role": "The only owner stays an owner: make another member an owner first",
        },
    )
    status, body, _ = await alice.call(
        "PATCH", f"/api/workspaces/{space}/members/{alice_id}", {"role": "editor"}
    )
    assert (status, body["detail"]["code"]) == (409, "workspace.last_owner")

    # With a second owner Alice may step down herself, still not remove her row.
    promoted = await alice.ok(
        "PATCH", f"/api/workspaces/{space}/members/{bob_id}", {"role": "owner"}
    )
    assert flags(promoted) == (True, True, {"remove": None, "change_role": None})
    seen = rows(await alice.ok("GET", f"/api/workspaces/{space}"))
    assert flags(seen[alice_id]) == (
        False,
        True,
        {"remove": "That’s you: leave from General", "change_role": None},
    )

    # Her own row, once she is an editor, answers for an editor.
    stepped_down = await alice.ok(
        "PATCH", f"/api/workspaces/{space}/members/{alice_id}", {"role": "editor"}
    )
    assert stepped_down["role"] == "editor"
    assert flags(stepped_down) == (
        False,
        False,
        {"remove": "That’s you: leave from General", "change_role": "Only an owner changes roles"},
    )
    assert rows(await bob.ok("GET", f"/api/workspaces/{space}"))[alice_id]["role"] == "editor"


async def test_an_editor_or_viewer_may_change_no_member(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    await joined(alice, carol, space, "viewer")
    alice_id, bob_id, carol_id = await user_id(alice), await user_id(bob), await user_id(carol)

    for who, own_id in ((bob, bob_id), (carol, carol_id)):
        seen = rows(await who.ok("GET", f"/api/workspaces/{space}"))
        for one_id, row in seen.items():
            remove = (
                "That’s you: leave from General"
                if one_id == own_id
                else "Only an owner removes members"
            )
            assert flags(row) == (
                False,
                False,
                {"remove": remove, "change_role": "Only an owner changes roles"},
            ), one_id
        # The server refuses what the rows switch off.
        for target in (alice_id, bob_id if who is carol else carol_id):
            for method, payload in (("PATCH", {"role": "viewer"}), ("DELETE", None)):
                status, body, _ = await who.call(
                    method, f"/api/workspaces/{space}/members/{target}", payload
                )
                assert (status, body["detail"]["code"]) == (403, "workspace.owner_required")
    assert {
        row["role"] for row in (await alice.ok("GET", f"/api/workspaces/{space}"))["members"]
    } == {
        "owner",
        "editor",
        "viewer",
    }


async def test_a_personal_workspaces_owner_row_cannot_be_removed_or_demoted(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    personal = await personal_id(alice)
    await joined(alice, bob, personal, "editor")
    alice_id, bob_id = await user_id(alice), await user_id(bob)
    await alice.ok("PATCH", f"/api/workspaces/{personal}/members/{bob_id}", {"role": "owner"})

    their = "It’s their personal workspace: it stays theirs"
    assert flags(rows(await bob.ok("GET", f"/api/workspaces/{personal}"))[alice_id]) == (
        False,
        False,
        {"remove": their, "change_role": their},
    )
    assert flags(rows(await alice.ok("GET", f"/api/workspaces/{personal}"))[alice_id]) == (
        False,
        False,
        {
            "remove": "That’s you: leave from General",
            "change_role": "Your personal workspace stays yours",
        },
    )
    for method, payload in (("PATCH", {"role": "editor"}), ("DELETE", None)):
        status, body, _ = await bob.call(
            method, f"/api/workspaces/{personal}/members/{alice_id}", payload
        )
        assert (status, body["detail"]["code"]) == (409, "workspace.personal")


async def test_a_member_row_says_when_they_were_last_seen(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    bob_id = await user_id(bob)
    status, token, _ = await call_in(
        bob, space, "POST", "/api/tokens", {"name": "script", "currentPassword": PASSWORD}
    )
    assert status in (200, 201), token

    before = datetime.now(UTC).replace(microsecond=0)
    status, _body, _ = await app_request(
        "GET", "/api/things", headers={"x-api-token": token["plaintext"]}, client_host=bob.host
    )
    assert status == 200
    seen = rows(await alice.ok("GET", f"/api/workspaces/{space}"))[bob_id]["last_seen"]
    assert seen is not None
    assert datetime.fromisoformat(seen) >= before
