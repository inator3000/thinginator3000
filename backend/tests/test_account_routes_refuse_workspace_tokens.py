"""An API token is minted for one workspace, so it cannot reach what belongs to
the whole account: the notification inbox and its choices (which hold the
account's ntfy topic URL) and the account's picture. A signed-in session can.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio

from db.base import Base
from db.session import get_engine, get_session
from tests.app_http import app_request
from tests.invites_support import admins_invite

ACCOUNT_ROUTES = [
    ("GET", "/api/notifications", None),
    ("GET", "/api/notifications/unread-count", None),
    ("POST", "/api/notifications/read-all", None),
    ("GET", "/api/notifications/preferences", None),
    (
        "PUT",
        "/api/notifications/preferences",
        {"ntfy": {"url": "https://ntfy.sh/someone-elses-topic"}},
    ),
    ("POST", "/api/notifications/ntfy/test", None),
    ("DELETE", "/api/auth/avatar", None),
    ("PATCH", "/api/auth/preferences", {"date_format": "iso"}),
]


@pytest_asyncio.fixture
async def signed_in() -> AsyncIterator[tuple[str, str]]:
    """A registered account's access token and an API token it minted."""
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    async with get_session()() as db:
        invite = await admins_invite(db)
    # Its own peer: the kit limits registrations per client, and other tests
    # register from the default one.
    host = f"account-{uuid4().hex[:6]}"
    status, registered, _cookies = await app_request(
        "POST",
        "/api/auth/register",
        payload={
            "username": f"account-{uuid4().hex[:12]}",
            "password": "account-routes-password",
            "invite_code": invite,
        },
        client_host=host,
    )
    assert status == 200, registered
    access = registered["access_token"]
    status, minted, _cookies = await app_request(
        "POST",
        "/api/tokens",
        payload={"name": "a script", "expiresIn": "90d"},
        headers={"authorization": f"Bearer {access}"},
        client_host=host,
    )
    assert status == 200, minted
    yield access, minted["plaintext"]

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path", "payload"), ACCOUNT_ROUTES)
async def test_a_workspace_token_is_refused_on_the_account_s_own_routes(
    signed_in: tuple[str, str], method: str, path: str, payload: dict | None
) -> None:
    _access, token = signed_in
    status, body, _cookies = await app_request(
        method, path, payload=payload, headers={"X-API-Token": token}
    )
    assert status == 401, (status, body)


@pytest.mark.asyncio
async def test_the_signed_in_account_still_reads_its_inbox_and_saves_its_topic(
    signed_in: tuple[str, str],
) -> None:
    access, _token = signed_in
    bearer = {"authorization": f"Bearer {access}"}
    status, inbox, _cookies = await app_request("GET", "/api/notifications", headers=bearer)
    assert status == 200, inbox
    status, saved, _cookies = await app_request(
        "PUT",
        "/api/notifications/preferences",
        payload={"ntfy": {"url": "https://ntfy.sh/my-own-topic-0123"}},
        headers=bearer,
    )
    assert status == 200, saved
