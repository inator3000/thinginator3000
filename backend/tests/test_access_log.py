"""The access log names what was asked for, never what opens it: a public
list's token, an invite's code, or anything in a query string (a sign-on's
code, a search). Asked of the app served by uvicorn, as it runs."""

from __future__ import annotations

import http.client
import logging
import threading
import time

import pytest
import uvicorn

from app.main import app

SECRET = "s3cret-Token_0123456789"


@pytest.fixture
def served(caplog: pytest.LogCaptureFixture):
    """Asks a running server for a path; the access-log line it writes."""

    server = uvicorn.Server(
        uvicorn.Config(app, host="127.0.0.1", port=0, lifespan="off", log_config=None)
    )
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 20
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]

    def ask(path: str) -> str:
        caplog.clear()
        with caplog.at_level(logging.INFO, logger="uvicorn.access"):
            connection = http.client.HTTPConnection("127.0.0.1", port, timeout=20)
            connection.request("GET", path)
            connection.getresponse().read()
            connection.close()
        (line,) = [one.getMessage() for one in caplog.records if one.name == "uvicorn.access"]
        return line

    yield ask
    server.should_exit = True
    thread.join(timeout=20)


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        (f"/join/{SECRET}", "/join/***"),
        (f"/api/workspace-invites/{SECRET}", "/api/workspace-invites/***"),
        (f"/api/workspace-invites/{SECRET}/accept", "/api/workspace-invites/***/accept"),
        (f"/api/invites/{SECRET}", "/api/invites/***"),
        (f"/api/auth/oidc/sso/callback?code={SECRET}&state=x", "/api/auth/oidc/sso/callback"),
        (f"/api/things?q={SECRET}", "/api/things"),
        ("/api/version", "/api/version"),
        ("/api/invites/settings", "/api/invites/settings"),
    ],
)
def test_no_secret_of_an_address_is_logged(served, path: str, logged: str) -> None:
    line = served(path)
    assert SECRET not in line
    assert f'"GET {logged} HTTP/' in line


@pytest.mark.parametrize(
    ("path", "logged"),
    [
        ("/l/{}", "/l/***"),
        ("/api/public/lists/{}", "/api/public/lists/***"),
        ("/api/public/lists/{}/photos/12/large", "/api/public/lists/***/photos/12/large"),
    ],
)
def test_a_public_list_s_token_is_not_logged(served, path: str, logged: str) -> None:
    line = served(path.format(SECRET))
    assert SECRET not in line
    assert f'"GET {logged} HTTP/' in line
