"""ntfy on a self-hosted server, with each account's token encrypted at rest.

- The token an account saves is stored as a keyring envelope, never in clear,
  and the delivery worker still sends it to the account's server.
- ``NTFY_ALLOWED_NETWORKS`` opens a LAN for the sender the app builds; a
  network it does not list, and cloud metadata inside one it does, stay
  refused. A bad entry stops the start.

Every database test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Self

import pytest
import sqlalchemy as sa
from inator_backend_kit.notifications import (
    Channel,
    DeliveryWorker,
    Notifier,
    NtfySender,
    ntfy_policy_from_env,
)

from app.application.maintenance import digest
from app.application.maintenance.notices import EVENTS
from app.infrastructure import notifications
from app.infrastructure.notifications import TABLES
from app.secret_storage import ENVELOPE_PREFIX, get_keyring
from db.models import UserPreferences
from tests.things_support import member

NOW = datetime(2026, 11, 17, 7, 30, tzinfo=UTC)
INBOX = "/api/notifications"
TOKEN = "tk_alice_0123456789"
PURPOSE = "notification_settings.ntfy_token"


class _NtfyServer:
    """A self-hosted ntfy on loopback: records what each publish carried."""

    def __init__(self) -> None:
        self.published: list[dict] = []
        received = self.published

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                received.append(
                    {
                        "path": self.path,
                        "authorization": self.headers.get("Authorization"),
                        "body": json.loads(self.rfile.read(length) or b"{}"),
                    }
                )
                self.send_response(200)
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *args: object) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)

    def __enter__(self) -> Self:
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def ntfy_server() -> Iterator[_NtfyServer]:
    with _NtfyServer() as server:
        yield server


@pytest.fixture
def app_sender(monkeypatch: pytest.MonkeyPatch) -> Iterator[object]:
    """``app.infrastructure.notifications.ntfy_sender`` rebuilt from the environment a test sets."""

    for name in ("NTFY_ALLOWED_NETWORKS", "NTFY_BLOCKED_NETWORKS", "NTFY_NAT64_NETWORKS"):
        monkeypatch.delenv(name, raising=False)
    notifications.ntfy_sender.cache_clear()

    def build(**environ: str) -> NtfySender:
        for name, value in environ.items():
            monkeypatch.setenv(name, value)
        notifications.ntfy_sender.cache_clear()
        return notifications.ntfy_sender()

    yield build
    notifications.ntfy_sender.cache_clear()


async def _stored_token(database) -> str | None:
    async with database.session_factory() as session:
        return (
            await session.execute(sa.text("SELECT ntfy_token FROM notification_settings"))
        ).scalar_one()


@pytest.mark.asyncio
async def test_a_saved_token_is_stored_encrypted_and_never_in_clear(api_database) -> None:
    alice = await member(api_database, "alice")

    saved = await alice.ok(
        "PUT",
        f"{INBOX}/preferences",
        {"ntfy": {"url": "https://ntfy.sh/alice-0123456789abcdefghij", "token": TOKEN}},
    )

    assert saved["ntfy"]["token_set"] is True
    stored = await _stored_token(api_database)
    assert stored is not None and stored.startswith(ENVELOPE_PREFIX)
    assert TOKEN not in stored
    assert get_keyring().decrypt(stored, PURPOSE) == TOKEN
    assert TOKEN not in json.dumps(await alice.ok("GET", f"{INBOX}/preferences"))


@pytest.mark.asyncio
async def test_the_encrypted_token_still_reaches_a_self_hosted_server(
    api_database, ntfy_server: _NtfyServer
) -> None:
    # The route takes public topics only (this process sets no NTFY_*), so
    # the account saves one and the operator's LAN server is named in place.
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await alice.ok(
        "POST",
        f"/api/things/{car['id']}/maintenance",
        {"title": "Oil", "scheduled_on": "2026-11-17"},
    )
    await alice.ok(
        "PUT",
        f"{INBOX}/preferences",
        {
            "events": {"maintenance.due": {"ntfy": True}},
            "ntfy": {"url": "https://ntfy.sh/alice-0123456789abcdefghij", "token": TOKEN},
        },
    )
    topic = f"http://127.0.0.1:{ntfy_server.port}/alice-things"
    async with api_database.session_factory() as session, session.begin():
        await session.execute(
            sa.text("UPDATE notification_settings SET ntfy_url = :url"), {"url": topic}
        )
    sender = NtfySender(ntfy_policy_from_env({"NTFY_ALLOWED_NETWORKS": "127.0.0.0/8"}))
    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.NTFY), preferences_model=UserPreferences
    )
    try:
        await digest.DAILY.run(notifier, api_database.session_factory, now=NOW)
        await DeliveryWorker(notifier, api_database.session_factory, ntfy=sender).run_once(NOW)
    finally:
        await sender.aclose()

    [published] = ntfy_server.published
    assert published["authorization"] == f"Bearer {TOKEN}"
    assert published["path"] == "/"
    assert published["body"]["topic"] == "alice-things"
    assert published["body"]["title"] == "Oil · Car"


def test_without_settings_the_app_sender_takes_public_servers_only(app_sender) -> None:
    sender = app_sender()

    assert sender.url_problem("https://ntfy.sh/things") is None
    assert sender.url_problem("http://192.168.1.50/things") is not None
    assert sender.url_problem("https://192.168.1.50/things") is not None


def test_an_allowed_lan_is_open_to_the_app_sender_and_another_one_is_not(app_sender) -> None:
    sender = app_sender(NTFY_ALLOWED_NETWORKS="192.168.1.0/24,10.0.0.0/8")

    assert sender.url_problem("http://192.168.1.50/things") is None
    assert sender.url_problem("https://10.1.2.3/things") is None
    assert sender.url_problem("https://ntfy.sh/things") is None
    assert sender.url_problem("http://172.16.0.5/things") is not None
    assert sender.url_problem("http://192.168.2.50/things") is not None
    assert "loopback" in (sender.url_problem("http://127.0.0.1/things") or "")


def test_cloud_metadata_is_refused_inside_an_allowed_network(app_sender) -> None:
    sender = app_sender(NTFY_ALLOWED_NETWORKS="169.254.0.0/16")

    assert sender.url_problem("http://169.254.10.10/things") is None
    assert "metadata" in (sender.url_problem("http://169.254.169.254/things") or "")
    assert "metadata" in (sender.url_problem("http://[::ffff:169.254.169.254]/things") or "")


def test_blocked_networks_carve_out_of_an_allowed_one(app_sender) -> None:
    sender = app_sender(
        NTFY_ALLOWED_NETWORKS="192.168.1.0/24", NTFY_BLOCKED_NETWORKS="192.168.1.1/32"
    )

    assert sender.url_problem("http://192.168.1.50/things") is None
    assert sender.url_problem("http://192.168.1.1/things") is not None


def test_a_bad_network_stops_the_start_naming_the_variable(app_sender) -> None:
    with pytest.raises(RuntimeError, match="NTFY_ALLOWED_NETWORKS"):
        app_sender(NTFY_ALLOWED_NETWORKS="192.168.1.0/24, lan")
