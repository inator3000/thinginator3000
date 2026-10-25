"""Requests through Thinginator's real ASGI app, as a browser on the public origin sends them."""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

import anyio

from app.main import app

# The kit binds its Origin check to this variable at import; talk to the app
# through the same origin rather than a literal the environment may disagree
# with.
PUBLIC_ORIGIN = os.environ["BROWSER_SESSION_PUBLIC_ORIGIN"]
_PUBLIC_URL = urlsplit(PUBLIC_ORIGIN)


async def app_request(
    method: str,
    path: str,
    *,
    payload: dict | None = None,
    headers: dict[str, str] | None = None,
    client_host: str = "test",
) -> tuple[int, dict, dict[str, str]]:
    """``client_host`` is the peer the rate limiters count (the kit allows 30
    sign-ins a minute per client)."""
    body = json.dumps(payload).encode() if payload is not None else None
    status, response_headers, response_body = await app_request_raw(
        method,
        path,
        body=body,
        content_type="application/json" if payload is not None else None,
        headers=headers,
        client_host=client_host,
    )
    cookies: dict[str, str] = {}
    for name, value in response_headers:
        if name.lower() == "set-cookie":
            cookie = SimpleCookie()
            cookie.load(value)
            cookies.update({key: morsel.value for key, morsel in cookie.items()})
    payload_out = json.loads(response_body) if response_body else {}
    return status, payload_out, cookies


async def app_request_raw(
    method: str,
    path: str,
    *,
    body: bytes | None = None,
    chunks: Sequence[bytes] | None = None,
    then_disconnect: bool = False,
    content_type: str | None = None,
    headers: dict[str, str] | None = None,
    client_host: str = "test",
) -> tuple[int, list[tuple[str, str]], bytes]:
    """One request with a raw body; the status, the response headers and bytes.

    ``chunks`` sends the body in pieces with no ``Content-Length`` (chunked,
    unless ``headers`` declares one); ``then_disconnect`` has the client go
    away after the last piece instead of ending the body.
    """
    pieces = [body or b""] if chunks is None else list(chunks)
    request_headers = {"host": _PUBLIC_URL.netloc, "origin": PUBLIC_ORIGIN}
    if content_type is not None:
        request_headers["content-type"] = content_type
        if chunks is None:
            request_headers["content-length"] = str(len(pieces[0]))
    request_headers.update(headers or {})

    path, _, query = path.partition("?")
    messages: list[dict] = []
    sent = 0

    async def receive() -> dict:
        nonlocal sent
        if sent == len(pieces):
            if not then_disconnect:
                # A client that is still there: a streamed response listens
                # for the disconnect and must not hear one before it is done.
                await anyio.sleep_forever()
            return {"type": "http.disconnect"}
        sent += 1
        more = sent < len(pieces) or then_disconnect
        return {"type": "http.request", "body": pieces[sent - 1], "more_body": more}

    async def send(message: dict) -> None:
        messages.append(message)

    await app(
        {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": _PUBLIC_URL.scheme,
            "path": path,
            "raw_path": path.encode(),
            "query_string": query.encode("latin-1"),
            "headers": [
                (name.lower().encode("latin-1"), value.encode("latin-1"))
                for name, value in request_headers.items()
            ],
            "client": (client_host, 1234),
            "server": (
                _PUBLIC_URL.hostname,
                _PUBLIC_URL.port or (443 if _PUBLIC_URL.scheme == "https" else 80),
            ),
            "root_path": "",
        },
        receive,
        send,
    )

    start = next(message for message in messages if message["type"] == "http.response.start")
    response_body = b"".join(
        message.get("body", b"") for message in messages if message["type"] == "http.response.body"
    )
    response_headers = [
        (name.decode("latin-1"), value.decode("latin-1")) for name, value in start["headers"]
    ]
    return start["status"], response_headers, response_body
