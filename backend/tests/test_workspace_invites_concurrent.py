"""An owner's invites end with their ownership, also when an invite is made or
accepted at that very moment: whichever request comes first, no open invite of
theirs is left, and no request fails on the other's locks.
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

ROUNDS = 12


def _asyncpg(database_url: str) -> str:
    url = make_url(database_url).set(drivername="postgresql+asyncpg")
    return url.render_as_string(hide_password=False)


async def _co_owner(owner: Member, guest: Member, space: str, guest_id: str) -> None:
    invite = await owner.ok("POST", f"/api/workspaces/{space}/invites", {"role": "editor"})
    await guest.ok("POST", f"/api/workspace-invites/{invite['code']}/accept")
    await owner.ok("PATCH", f"/api/workspaces/{space}/members/{guest_id}", {"role": "owner"})


@pytest.mark.parametrize("how", ["removed", "demoted"])
async def test_an_accept_racing_the_removal_joins_or_is_refused(
    postgres_schema_database: str, how: str
) -> None:
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice, bob, carol = [await member(database, name) for name in ("alice", "bob", "carol")]
        bob_id, carol_id = [(await one.ok("GET", "/api/auth/me"))["id"] for one in (bob, carol)]
        for number in range(ROUNDS):
            space = (await alice.ok("POST", "/api/workspaces", {"name": f"W{number}"}))["id"]
            await _co_owner(alice, bob, space, bob_id)
            invites = [
                await bob.ok("POST", f"/api/workspaces/{space}/invites", {}) for _ in range(2)
            ]
            row = f"/api/workspaces/{space}/members/{bob_id}"
            ended, accepted = await asyncio.gather(
                alice.call("DELETE", row)
                if how == "removed"
                else alice.call("PATCH", row, {"role": "viewer"}),
                carol.call("POST", f"/api/workspace-invites/{invites[0]['code']}/accept"),
            )
            assert ended[0] < 300, ended
            assert accepted[0] in (200, 404), accepted
            detail = await alice.ok("GET", f"/api/workspaces/{space}")
            assert detail["invites"] == []
            members = {one["user_id"] for one in detail["members"]}
            assert (carol_id in members) == (accepted[0] == 200)


@pytest.mark.parametrize("how", ["removed", "demoted"])
async def test_an_invite_made_during_the_removal_does_not_outlive_it(
    postgres_schema_database: str, how: str
) -> None:
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice, bob = [await member(database, name) for name in ("alice", "bob")]
        bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]
        for number in range(ROUNDS):
            space = (await alice.ok("POST", "/api/workspaces", {"name": f"W{number}"}))["id"]
            await _co_owner(alice, bob, space, bob_id)
            row = f"/api/workspaces/{space}/members/{bob_id}"
            ended, *made = await asyncio.gather(
                alice.call("DELETE", row)
                if how == "removed"
                else alice.call("PATCH", row, {"role": "viewer"}),
                *(bob.call("POST", f"/api/workspaces/{space}/invites", {}) for _ in range(3)),
            )
            assert ended[0] < 300, ended
            assert {status for status, _body, _ in made} <= {201, 403, 404}, made
            assert (await alice.ok("GET", f"/api/workspaces/{space}"))["invites"] == []
