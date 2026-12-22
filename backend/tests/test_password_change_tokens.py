"""A password change ends the account's API tokens only when the user asks for it.

A password change is the user's remedy for a stolen password, but whoever knew
the old one could have minted an API token with it (minting needs only the
password). ``revoke_api_tokens: true`` must end such a token in the same change;
without it, tokens keep working as before.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import UUID, uuid4

import pytest
import pytest_asyncio
from sqlalchemy import update

from db.base import Base
from db.models import User
from db.session import get_engine, get_session
from tests.app_http import app_request
from tests.invites_support import admins_invite
from tests.things_support import member

OLD_PASSWORD = "token-owner-password"
NEW_PASSWORD = "changed-owner-password"
USERNAME = f"rotate-{uuid4().hex[:12]}"


@pytest_asyncio.fixture
async def access_token() -> AsyncIterator[str]:
    """A user registered through the API, so they own a workspace."""
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    async with get_session()() as db:
        invite = await admins_invite(db)

    status, registered, _cookies = await app_request(
        "POST",
        "/api/auth/register",
        payload={
            "username": USERNAME,
            "password": OLD_PASSWORD,
            "invite_code": invite,
        },
    )
    assert status == 200, registered
    yield registered["access_token"]

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


async def _mint_token(access_token: str) -> str:
    status, created, _cookies = await app_request(
        "POST",
        "/api/tokens",
        payload={"name": "script", "expiresIn": "90d"},
        headers={"authorization": f"Bearer {access_token}"},
    )
    assert status == 200, created
    return created["plaintext"]


async def _change_password(access_token: str, **fields: bool) -> None:
    status, body, _cookies = await app_request(
        "POST",
        "/api/auth/password",
        payload={"current_password": OLD_PASSWORD, "new_password": NEW_PASSWORD, **fields},
        headers={"authorization": f"Bearer {access_token}"},
    )
    assert status == 204, body


async def _token_names(password: str) -> list[str]:
    """The account's API tokens, read through a fresh sign-in with ``password``
    (a password change may end the browser session that made it)."""
    status, signed_in, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": USERNAME, "password": password}
    )
    assert status == 200, signed_in
    status, tokens, _cookies = await app_request(
        "GET", "/api/tokens", headers={"authorization": f"Bearer {signed_in['access_token']}"}
    )
    assert status == 200, tokens
    return [token["name"] for token in tokens]


@pytest.mark.asyncio
async def test_a_password_change_that_revokes_tokens_ends_a_token_minted_before_it(
    access_token: str,
) -> None:
    await _mint_token(access_token)
    assert await _token_names(OLD_PASSWORD) == ["script"]

    await _change_password(access_token, revoke_api_tokens=True)

    assert await _token_names(NEW_PASSWORD) == []


@pytest.mark.asyncio
async def test_a_plain_password_change_leaves_api_tokens_working(access_token: str) -> None:
    await _mint_token(access_token)

    await _change_password(access_token)

    assert await _token_names(NEW_PASSWORD) == ["script"]


@pytest.mark.asyncio
@pytest.mark.parametrize("revoke", [False, True])
async def test_an_admins_reset_ends_api_tokens_only_when_asked_to(
    api_database, revoke: bool
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    alice_id = (await alice.ok("GET", "/api/auth/me"))["id"]
    bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]
    async with api_database.session_factory() as db:
        await db.execute(update(User).where(User.id == UUID(alice_id)).values(is_admin=True))
        await db.commit()
    headers = {"x-api-token": await _mint_token(bob.token)}

    reset = await alice.ok(
        "POST",
        f"/api/admin/users/{bob_id}/password-reset",
        {"revoke_api_tokens": True} if revoke else None,
    )
    status, body, _cookies = await app_request("GET", "/api/things", headers=headers)
    assert status == 200, body

    status, body, _cookies = await app_request(
        "POST",
        "/api/auth/password-reset",
        payload={"code": reset["code"], "new_password": NEW_PASSWORD},
    )
    assert status in (200, 204), body
    status, body, _cookies = await app_request("GET", "/api/things", headers=headers)
    assert status == (401 if revoke else 200), body
