"""A public demo (``THING_DEMO=1``): the shared account works, what it must
not do is refused with a message, and with the switch off nothing changes."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
import pytest_asyncio

from app import config
from app.transport.http.demo import next_reset_at
from db.base import Base
from db.session import get_engine, get_session
from tests.app_http import app_request, app_request_raw
from tests.invites_support import admins_invite

PASSWORD = "demo-visitor-password"
BACKEND = Path(__file__).resolve().parents[1]

# One request for each rule the demo refuses with: (method, path, payload).
# The guard answers before routing, so a made-up id is enough. The password
# change and revoke-all end the session they are sent with: they go last.
ID = "019f0000-0000-7000-8000-000000000001"
REFUSED = [
    ("POST", f"/api/things/{ID}/documents", {}),
    ("POST", "/api/imports/homebox", {}),
    ("POST", "/api/imports/thinginator", {}),
    ("PUT", "/api/auth/avatar", {}),
    ("PUT", f"/api/workspaces/{ID}/avatar", {}),
    ("DELETE", f"/api/workspaces/{ID}/avatar", None),
    ("DELETE", "/api/auth/avatar", None),
    ("POST", "/api/auth/register", {"username": "someone", "password": "secret-123"}),
    ("POST", "/api/auth/password/remove", {}),
    ("POST", "/api/auth/password-reset", {"code": "x", "new_password": "other-pass-1"}),
    ("PATCH", "/api/auth/me", {"email": "someone@example.com"}),
    ("POST", f"/api/auth/identities/{ID}/unlink", {}),
    ("POST", "/api/auth/oidc/authentik/link", {}),
    ("GET", "/api/auth/sessions", None),
    ("POST", "/api/auth/sessions/revoke-others", {}),
    ("DELETE", f"/api/auth/sessions/{ID}", None),
    ("POST", "/api/invites", {}),
    ("DELETE", f"/api/invites/by-id/{ID}", None),
    ("POST", f"/api/workspaces/{ID}/invites", {}),
    ("DELETE", f"/api/workspaces/{ID}/invites/{ID}", None),
    ("POST", "/api/workspace-invites/THING-AAAA-BBBB-CCCC/accept", {}),
    ("PATCH", f"/api/workspaces/{ID}/members/{ID}", {"role": "viewer"}),
    ("DELETE", f"/api/workspaces/{ID}/members/{ID}", None),
    ("PUT", f"/api/lists/{ID}/share", None),
    ("DELETE", f"/api/lists/{ID}/share", None),
    ("POST", f"/api/lists/{ID}/share/regenerate", None),
    ("POST", "/api/tokens", {"name": "script", "expiresIn": "90d"}),
    ("DELETE", f"/api/workspaces/{ID}", None),
    ("GET", "/api/admin/users", None),
    ("PATCH", "/api/admin/settings", {}),
    ("POST", "/api/push/subscribe", {}),
    ("POST", "/api/push/test", {}),
    ("POST", f"/api/push/devices/{ID}/test", {}),
    ("POST", "/api/notifications/ntfy/test", {}),
    ("POST", "/api/auth/password", {"current_password": PASSWORD, "new_password": "other-pass-1"}),
    ("POST", "/api/auth/revoke-all", {}),
]


@pytest_asyncio.fixture
async def account() -> AsyncIterator[dict]:
    """A registered account with its workspace, made while the demo is off."""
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
            "username": f"demo-{uuid4().hex[:12]}",
            "password": PASSWORD,
            "invite_code": invite,
        },
        # A client of its own: the kit limits registrations per client.
        client_host=f"demo-{uuid4().hex[:8]}",
    )
    assert status == 200, registered
    token = registered["access_token"]
    auth = {"authorization": f"Bearer {token}"}
    status, me, _cookies = await app_request("GET", "/api/auth/me", headers=auth)
    assert status == 200, me
    yield {"headers": auth, "workspace_id": me["workspaces"][0]["id"], "username": me["username"]}
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


@pytest.fixture
def demo_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)


async def _thing(headers: dict) -> str:
    status, thing, _cookies = await app_request(
        "POST", "/api/things", payload={"name": "Aqara door sensor"}, headers=headers
    )
    assert status in (200, 201), thing
    return thing["id"]


async def _photo(thing_id: str, headers: dict) -> tuple[int, dict]:
    import json

    boundary = "demo-boundary"
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.png"\r\n'
        f"Content-Type: image/png\r\n\r\nnot really a png\r\n--{boundary}--\r\n"
    ).encode()
    status, _headers, raw = await app_request_raw(
        "POST",
        f"/api/things/{thing_id}/photos",
        body=body,
        content_type=f"multipart/form-data; boundary={boundary}",
        headers=headers,
    )
    return status, json.loads(raw) if raw else {}


def _refused(status: int, body: dict) -> bool:
    detail = body.get("detail") if isinstance(body, dict) else None
    return status == 403 and isinstance(detail, dict) and detail.get("code") == "demo.disabled"


@pytest.mark.asyncio
async def test_with_the_demo_off_nothing_is_refused_and_it_says_so(account: dict) -> None:
    status, demo, _cookies = await app_request("GET", "/api/demo")
    assert (status, demo["enabled"]) == (200, False)
    assert demo["username"] is None and demo["next_reset_at"] is None

    headers = account["headers"]
    status, token, _cookies = await app_request(
        "POST", "/api/tokens", payload={"name": "script", "expiresIn": "90d"}, headers=headers
    )
    assert status == 200, token
    status, body = await _photo(await _thing(headers), headers)
    assert not _refused(status, body), body
    # The password change and revoke-all end this session: they go last.
    for method, path, payload in REFUSED:
        status, body, _cookies = await app_request(method, path, payload=payload, headers=headers)
        assert not _refused(status, body), (method, path, body)


@pytest.mark.asyncio
async def test_the_demo_refuses_uploads_with_a_message(account: dict, demo_on: None) -> None:
    headers = account["headers"]
    thing_id = await _thing(headers)
    status, body = await _photo(thing_id, headers)
    assert _refused(status, body), body
    assert body["detail"]["params"]["feature"] == "uploads"
    assert "Uploads are off" in body["detail"]["message"]
    status, photos, _cookies = await app_request(
        "GET", f"/api/things/{thing_id}/photos", headers=headers
    )
    assert status == 200 and photos["items"] == [], photos


@pytest.mark.asyncio
@pytest.mark.parametrize(("method", "path", "payload"), REFUSED)
async def test_the_demo_refuses_what_the_shared_account_must_not_do(
    account: dict, demo_on: None, method: str, path: str, payload: dict | None
) -> None:
    status, body, _cookies = await app_request(
        method, path, payload=payload, headers=account["headers"]
    )
    assert _refused(status, body), body
    assert body["detail"]["message"]


@pytest.mark.asyncio
async def test_the_demo_keeps_the_workspace_and_the_password(account: dict, demo_on: None) -> None:
    headers = account["headers"]
    status, body, _cookies = await app_request(
        "DELETE", f"/api/workspaces/{account['workspace_id']}", headers=headers
    )
    assert _refused(status, body), body
    status, signed_in, _cookies = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": account["username"], "password": PASSWORD},
    )
    assert status == 200, signed_in
    status, me, _cookies = await app_request("GET", "/api/auth/me", headers=headers)
    assert [one["id"] for one in me["workspaces"]] == [account["workspace_id"]]


@pytest.mark.asyncio
async def test_everything_else_works_in_the_demo(account: dict, demo_on: None) -> None:
    headers = account["headers"]
    thing_id = await _thing(headers)
    status, patched, _cookies = await app_request(
        "PATCH", f"/api/things/{thing_id}", payload={"name": "Kitchen sensor"}, headers=headers
    )
    assert status == 200 and patched["name"] == "Kitchen sensor", patched
    status, listed, _cookies = await app_request("GET", "/api/things", headers=headers)
    assert status == 200 and [one["name"] for one in listed["items"]] == ["Kitchen sensor"]
    status, _body, _cookies = await app_request("POST", "/api/auth/logout", headers=headers)
    assert status != 403


@pytest.mark.asyncio
async def test_the_demo_says_when_it_resets_and_whom_to_sign_in_as(demo_on: None) -> None:
    status, demo, _cookies = await app_request("GET", "/api/demo")
    assert status == 200 and demo["enabled"] is True
    assert (demo["username"], demo["password"]) == ("demo", "thinginator3000")
    reset = datetime.fromisoformat(demo["next_reset_at"])
    now = datetime.now(UTC)
    assert now < reset <= now + timedelta(minutes=demo["reset_minutes"])


def test_resets_are_counted_from_midnight_utc() -> None:
    at = datetime(2026, 12, 12, 13, 59, 59, tzinfo=UTC)
    assert next_reset_at(at, 60) == datetime(2026, 12, 12, 14, 0, tzinfo=UTC)
    on_the_hour = datetime(2026, 12, 12, 14, 0, tzinfo=UTC)
    assert next_reset_at(on_the_hour, 60) == datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    assert next_reset_at(on_the_hour, 180) == datetime(2026, 12, 12, 15, 0, tzinfo=UTC)
    late = datetime(2026, 12, 12, 23, 30, tzinfo=UTC)
    assert next_reset_at(late, 60) == datetime(2026, 12, 13, 0, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("variable", "value", "words"),
    [
        ("THING_DEMO", "yes", "THING_DEMO must be 1"),
        ("THING_DEMO_RESET_MINUTES", "50", "must divide a day"),
        ("THING_DEMO_RESET_MINUTES", "0", "must divide a day"),
    ],
)
def test_a_demo_setting_that_cannot_be_used_stops_the_app(
    variable: str, value: str, words: str
) -> None:
    result = subprocess.run(
        [sys.executable, "-c", "import app.config"],
        cwd=BACKEND,
        env={**os.environ, variable: value},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert result.returncode != 0
    assert words in result.stderr
