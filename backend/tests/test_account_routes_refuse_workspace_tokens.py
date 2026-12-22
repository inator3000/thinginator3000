"""An API token is minted for one workspace, so it cannot reach what belongs to
the whole account: the notification inbox and its choices (which hold the
account's ntfy topic URL), its push devices, its daily digest, its picture,
its sessions and its workspaces. A signed-in session can.
"""

from __future__ import annotations

import base64
import os
import re
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
import pytest_asyncio
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.routing import iter_route_contexts

from app.main import app
from app.transport.dependencies import (
    get_api_token_user,
    get_current_user,
    get_current_workspace,
    get_jwt_user,
)
from db.base import Base
from db.session import get_engine, get_session
from tests.app_http import app_request
from tests.invites_support import admins_invite

# What an API token may ask outside its workspace: which token it is.
TOKEN_S_OWN_ROUTES = {("GET", "/api/tokens/whoami")}
SIGNED_IN = {get_jwt_user, get_current_user, get_api_token_user}


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _dependencies(dependant) -> set:
    found = {dependant.call}
    for dependency in dependant.dependencies:
        found |= _dependencies(dependency)
    return found


def _account_routes() -> list[tuple[str, str]]:
    """Every route that needs a signed-in account and acts in no workspace of
    a token's: read from the app, so that a new one is asked as well."""

    found = []
    for route in iter_route_contexts(app.routes):
        if getattr(route, "dependant", None) is None:
            continue
        needs = _dependencies(route.dependant)
        if needs & SIGNED_IN and get_current_workspace not in needs:
            found += [(method, route.path) for method in sorted(route.methods)]
    return found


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


def test_the_walk_finds_the_account_s_own_routes() -> None:
    # The walk reads the app's routes; were it to find none, the test below
    # would ask nothing.
    assert {
        ("GET", "/api/notifications"),
        ("POST", "/api/push/subscribe"),
        ("PUT", "/api/account/maintenance-digest"),
        ("GET", "/api/auth/me"),
        ("GET", "/api/admin/users"),
        ("POST", "/api/tokens"),
        ("GET", "/api/workspaces"),
    } <= set(_account_routes())


@pytest.mark.asyncio
async def test_a_workspace_token_is_refused_on_every_route_of_the_account(
    signed_in: tuple[str, str],
) -> None:
    _access, token = signed_in
    answered = {}
    for number, (method, path) in enumerate(_account_routes()):
        status, _body, _cookies = await app_request(
            method,
            re.sub(r"\{[^}]*\}", str(uuid4()), path),
            payload={} if method in {"POST", "PUT", "PATCH"} else None,
            headers={"X-API-Token": token},
            # A peer of its own each: some of the routes are rate limited.
            client_host=f"walk-{number}",
        )
        if status != 401:
            answered[(method, path)] = status
    assert set(answered) == TOKEN_S_OWN_ROUTES, answered


@pytest.mark.asyncio
async def test_a_workspace_token_adds_no_device_and_no_digest(
    signed_in: tuple[str, str],
) -> None:
    access, token = signed_in
    bearer = {"authorization": f"Bearer {access}"}
    point = (
        ec.generate_private_key(ec.SECP256R1())
        .public_key()
        .public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    )
    for method, path, payload in (
        (
            "POST",
            "/api/push/subscribe",
            {
                "endpoint": "https://fcm.googleapis.com/fcm/send/not-the-owners",
                "keys": {"p256dh": _b64(point), "auth": _b64(os.urandom(16))},
            },
        ),
        ("PUT", "/api/account/maintenance-digest", {"enabled": True}),
    ):
        status, body, _cookies = await app_request(
            method, path, payload=payload, headers={"X-API-Token": token}
        )
        assert status == 401, (path, status, body)
    status, devices, _cookies = await app_request("GET", "/api/push/devices", headers=bearer)
    assert (status, devices) == (200, [])
    status, digest, _cookies = await app_request(
        "GET", "/api/account/maintenance-digest", headers=bearer
    )
    assert status == 200 and digest["enabled"] is False, digest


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
