"""A public demo (``THING_DEMO=1``, docs/demo.md).

``GET /api/demo`` says whether this instance is one, and then when its data
is next reset and the shared account the sign-in page offers. ``DemoGuard``
refuses, while the demo is on, what a shared account open to anyone must not
do: uploads (photos, documents, imports, pictures), changes to the account
itself, invites and members, public links, API tokens, deleting a workspace, the instance's
administration and notifications that leave the server. Everything else works
as it does anywhere. The server is the guard; the app's controls only say so
in advance.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app import config
from app.contracts.demo import DemoOut

router = APIRouter()

# The answer's code; ``params.feature`` names which part of the app is off.
DEMO_DISABLED = "demo.disabled"

_MESSAGES = {
    "uploads": "Uploads are off in this demo: no photos, documents, imports or pictures.",
    "account": "The demo's shared account can't be changed: no new accounts, passwords, emails, "
    "pictures or sign-in settings.",
    "sharing": "Invites and members are off in this demo.",
    "links": "Public links can't be made or changed in this demo; its Wishlist has one to try.",
    "tokens": "API tokens are off in this demo.",
    "workspace_delete": "Workspaces can't be deleted in this demo; its data is reset on a schedule.",
    "admin": "The instance's administration is off in this demo.",
    "outgoing": "Push and ntfy notifications are off in this demo; notices stay in the bell.",
}

_ID = r"[^/]+"
# (methods, path pattern, feature). Paths are matched whole, as routed.
_RULES: tuple[tuple[frozenset[str], re.Pattern[str], str], ...] = tuple(
    (frozenset(methods.split()), re.compile(pattern), feature)
    for methods, pattern, feature in (
        ("POST", rf"/api/things/{_ID}/(photos|documents)", "uploads"),
        ("POST", r"/api/imports/(homebox|thinginator)", "uploads"),
        ("PUT", r"/api/auth/avatar", "uploads"),
        ("PUT DELETE", rf"/api/workspaces/{_ID}/avatar", "uploads"),
        ("DELETE", r"/api/auth/avatar", "account"),
        ("POST", r"/api/auth/register", "account"),
        ("POST", r"/api/auth/password(/remove)?", "account"),
        ("POST", r"/api/auth/password-reset", "account"),
        ("PATCH", r"/api/auth/me", "account"),
        ("POST", rf"/api/auth/identities/{_ID}/unlink", "account"),
        ("POST", rf"/api/auth/oidc/{_ID}/link", "account"),
        # The account is everyone's: one visitor neither sees nor ends the
        # others' sign-ins (their own sign-out still works).
        ("GET", r"/api/auth/sessions", "account"),
        ("POST", r"/api/auth/(revoke-all|sessions/revoke-others)", "account"),
        ("DELETE", rf"/api/auth/sessions/{_ID}", "account"),
        ("POST DELETE", r"/api/invites(/.*)?", "sharing"),
        ("POST DELETE", rf"/api/workspaces/{_ID}/invites(/{_ID})?", "sharing"),
        ("POST", rf"/api/workspace-invites/{_ID}/accept", "sharing"),
        ("PATCH DELETE", rf"/api/workspaces/{_ID}/members/{_ID}", "sharing"),
        # A page anyone can open, on the demo's own address.
        ("PUT DELETE", rf"/api/lists/{_ID}/share", "links"),
        ("POST", rf"/api/lists/{_ID}/share/regenerate", "links"),
        ("POST", r"/api/tokens", "tokens"),
        ("DELETE", rf"/api/workspaces/{_ID}", "workspace_delete"),
        ("GET HEAD POST PUT PATCH DELETE", r"/api/admin(/.*)?", "admin"),
        ("POST", r"/api/push/(subscribe|test)", "outgoing"),
        ("POST", rf"/api/push/devices/{_ID}/test", "outgoing"),
        ("POST", r"/api/notifications/ntfy/test", "outgoing"),
    )
)


def refused_feature(method: str, path: str) -> str | None:
    """The demo's off feature a request would use, ``None`` when it may run."""

    for methods, pattern, feature in _RULES:
        if method in methods and pattern.fullmatch(path):
            return feature
    return None


def next_reset_at(now: datetime, minutes: int) -> datetime:
    """The next reset after ``now``: every ``minutes`` from midnight UTC."""

    midnight = now.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    elapsed = (now - midnight) // timedelta(minutes=minutes) + 1
    return midnight + elapsed * timedelta(minutes=minutes)


class DemoGuard:
    """Refuses with 403 ``demo.disabled`` what the demo turns off; passes
    everything through while ``THING_DEMO`` is off."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if config.THING_DEMO and scope["type"] == "http":
            feature = refused_feature(scope["method"], scope["path"].rstrip("/") or "/")
            if feature is not None:
                detail = {
                    "code": DEMO_DISABLED,
                    "message": _MESSAGES[feature],
                    "params": {"feature": feature},
                }
                await JSONResponse({"detail": detail}, status_code=403)(scope, receive, send)
                return
        await self.app(scope, receive, send)


@router.get("/demo", response_model=DemoOut)
async def demo() -> DemoOut:
    """Public: the sign-in page reads it before anyone signs in."""

    if not config.THING_DEMO:
        return DemoOut(enabled=False)
    minutes = config.THING_DEMO_RESET_MINUTES
    return DemoOut(
        enabled=True,
        reset_minutes=minutes,
        next_reset_at=next_reset_at(datetime.now(UTC), minutes),
        username=config.THING_DEMO_USERNAME,
        password=config.THING_DEMO_PASSWORD,
    )
