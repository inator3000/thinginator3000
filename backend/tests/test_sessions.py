"""Settings → Security → Sessions through Thinginator's own app: each sign-in
is listed with the browser and address it came from, and signing one out ends
it at once."""

from __future__ import annotations

from uuid import uuid4

import pytest
from inator_backend_kit import hash_password

from db.base import Base
from db.models import User
from db.session import get_engine, get_session
from tests.app_http import app_request

FIREFOX = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
IPHONE = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 "
    "(KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1"
)


async def _login(username: str, password: str, *, agent: str, host: str) -> str:
    status, payload, _cookies = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": username, "password": password},
        headers={"user-agent": agent},
        client_host=host,
    )
    assert status == 200
    return payload["access_token"]


@pytest.mark.asyncio
async def test_each_sign_in_is_listed_with_its_browser_and_address() -> None:
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    username = f"sessions-{uuid4().hex[:12]}"
    password = "a-browser-password"
    async with get_session()() as db:
        db.add(User(username=username, password_hash=hash_password(password)))
        await db.commit()

    laptop = await _login(username, password, agent=FIREFOX, host="203.0.113.7")
    phone = await _login(username, password, agent=IPHONE, host="198.51.100.4")

    status, sessions, _cookies = await app_request(
        "GET", "/api/auth/sessions", headers={"authorization": f"Bearer {laptop}"}
    )
    assert status == 200
    described = [
        (one["current"], one["browser"], one["os"], one["device"], one["ip_address"])
        for one in sessions
    ]
    assert described == [
        (True, "Firefox", "Linux", "desktop", "203.0.113.7"),
        (False, "Safari", "iOS", "mobile", "198.51.100.4"),
    ]

    status, _ok, _cookies = await app_request(
        "DELETE",
        f"/api/auth/sessions/{sessions[1]['id']}",
        headers={"authorization": f"Bearer {laptop}"},
    )
    assert status == 200
    status, _me, _cookies = await app_request(
        "GET", "/api/auth/me", headers={"authorization": f"Bearer {phone}"}
    )
    assert status == 401
    status, _me, _cookies = await app_request(
        "GET", "/api/auth/me", headers={"authorization": f"Bearer {laptop}"}
    )
    assert status == 200


@pytest.mark.asyncio
async def test_each_sign_in_says_how_it_signed_in() -> None:
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    username = f"method-{uuid4().hex[:12]}"
    password = "a-browser-password"
    async with get_session()() as db:
        db.add(User(username=username, password_hash=hash_password(password)))
        await db.commit()

    laptop = await _login(username, password, agent=FIREFOX, host="203.0.113.7")

    status, sessions, _cookies = await app_request(
        "GET", "/api/auth/sessions", headers={"authorization": f"Bearer {laptop}"}
    )
    assert status == 200
    assert [(one["auth_method"], one["auth_provider"]) for one in sessions] == [("password", None)]


@pytest.mark.asyncio
async def test_one_account_cannot_sign_out_anothers_session() -> None:
    """Sessions are the account's, not a workspace's: another account's
    session id is 404 and stays signed in, and "Sign out all other sessions"
    ends only the caller's own."""
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    alice, bob = f"alice-{uuid4().hex[:12]}", f"bob-{uuid4().hex[:12]}"
    password = "a-browser-password"
    async with get_session()() as db:
        db.add(User(username=alice, password_hash=hash_password(password)))
        db.add(User(username=bob, password_hash=hash_password(password)))
        await db.commit()

    alice_laptop = await _login(alice, password, agent=FIREFOX, host="203.0.113.7")
    bob_laptop = await _login(bob, password, agent=FIREFOX, host="203.0.113.9")
    bob_phone = await _login(bob, password, agent=IPHONE, host="198.51.100.4")

    status, alices, _cookies = await app_request(
        "GET", "/api/auth/sessions", headers={"authorization": f"Bearer {alice_laptop}"}
    )
    assert status == 200
    assert len(alices) == 1

    status, error, _cookies = await app_request(
        "DELETE",
        f"/api/auth/sessions/{alices[0]['id']}",
        headers={"authorization": f"Bearer {bob_laptop}"},
    )
    assert status == 404
    assert "session_not_found" in str(error)

    status, _ok, _cookies = await app_request(
        "POST",
        "/api/auth/sessions/revoke-others",
        headers={"authorization": f"Bearer {bob_laptop}"},
    )
    assert status == 200
    for token, expected in ((alice_laptop, 200), (bob_laptop, 200), (bob_phone, 401)):
        status, _me, _cookies = await app_request(
            "GET", "/api/auth/me", headers={"authorization": f"Bearer {token}"}
        )
        assert status == expected
