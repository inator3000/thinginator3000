"""A list's public link page (``/l/<token>``) as a link preview reads it: the
SPA's HTML without running it. A link that opens a list names the list in its
``<title>`` and ``og:title`` and in nothing else; any other link is the page
every link gets, byte for byte, so the page tells no one whether it was ever
a link."""

from __future__ import annotations

from uuid import uuid4

import pytest

from app import config
from tests.app_http import app_request_raw
from tests.test_list_shares_api import _token, _wishlist
from tests.things_support import member

pytestmark = pytest.mark.asyncio

INDEX = (
    '<!doctype html>\n<html lang="en">\n  <head>\n    <meta charset="UTF-8">\n'
    '    <meta name="apple-mobile-web-app-title" content="Thinginator">\n'
    "    <title>Thinginator3000</title>\n"
    '    <script type="module" crossorigin src="/assets/index-abc.js"></script>\n'
    '  </head>\n  <body>\n    <div id="app"></div>\n  </body>\n</html>\n'
)
ADDRESS = "Deliver to: 12 Elm St, +380 99 123 45 67"


@pytest.fixture
def spa(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text(INDEX, encoding="utf-8")
    monkeypatch.setattr(config, "STATIC_DIR", str(tmp_path))
    return tmp_path


async def _page(token: str, method: str = "GET") -> tuple[int, dict[str, str], str]:
    status, headers, body = await app_request_raw(
        method, f"/l/{token}", client_host=f"bot-{uuid4().hex[:8]}"
    )
    return status, {k.lower(): v for k, v in headers}, body.decode("utf-8")


async def _shared(alice, **patch) -> tuple[dict, str]:
    wishlist, *_ = await _wishlist(alice)
    if patch:
        wishlist = await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", patch)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    return wishlist, token


async def test_a_link_names_its_list_and_nothing_else(api_database, spa) -> None:
    alice = await member(api_database, "alice")
    wishlist, token = await _shared(alice, description=ADDRESS)

    status, headers, body = await _page(token)
    assert status == 200
    assert headers["content-type"].startswith("text/html")
    assert headers["cache-control"] == "no-store"
    assert headers["x-robots-tag"] == "noindex, nofollow"
    named = '<title>Birthday - Thinginator3000</title><meta property="og:title" content="Birthday">'
    assert body == INDEX.replace("<title>Thinginator3000</title>", named)
    for private in ("Deliver", "Elm", "+380", "Makita", "Desk lamp", "blue one", "alice"):
        assert private not in body, private

    assert (await _page(token, "HEAD"))[0] == 200
    share = await alice.ok("GET", f"/api/lists/{wishlist['id']}/share")
    assert share["last_viewed_at"] is None, "a preview is not someone opening the link"


async def test_a_link_that_opens_nothing_is_the_page_every_link_gets(api_database, spa) -> None:
    alice = await member(api_database, "alice")
    wishlist, first = await _shared(alice)
    url = f"/api/lists/{wishlist['id']}/share"
    second = _token((await alice.ok("POST", f"{url}/regenerate"))["path"])
    deleted = await alice.ok("POST", "/api/lists", {"name": "Gone", "kind": "static"})
    deleted_token = _token((await alice.ok("PUT", f"/api/lists/{deleted['id']}/share"))["path"])
    await alice.ok("DELETE", f"/api/lists/{deleted['id']}")

    pages = [await _page(first)]
    await alice.call("DELETE", url)
    for token in (second, deleted_token, "A" * 43, "short", "A" * 42 + "!"):
        pages.append(await _page(token))
    for status, headers, body in pages:
        assert status == 200
        assert body == INDEX
        assert headers["cache-control"] == "no-store"


async def test_a_list_name_stays_text(api_database, spa) -> None:
    alice = await member(api_database, "alice")
    _wishlist_out, token = await _shared(
        alice, name='</title><script>alert(1)</script> "Mom\'s" & co'
    )

    _status, _headers, body = await _page(token)
    escaped = "&lt;/title&gt;&lt;script&gt;alert(1)&lt;/script&gt; &quot;Mom&#x27;s&quot; &amp; co"
    assert f"<title>{escaped} - Thinginator3000</title>" in body
    assert f'<meta property="og:title" content="{escaped}">' in body
    assert "<script>alert" not in body
    assert body.count("<title>") == 1


async def test_a_busy_client_still_gets_the_page(api_database, spa, monkeypatch) -> None:
    from app.transport.http.public_list_page import public_page_rate_limit

    monkeypatch.setattr(public_page_rate_limit, "_limit", 1, raising=True)
    alice = await member(api_database, "alice")
    _wishlist_out, token = await _shared(alice)
    # Two addresses of one IPv6 network, which is one client.
    network = f"2001:db8:{uuid4().hex[:4]}:1::"
    bodies = []
    for host in (f"{network}1", f"{network}2"):
        status, _headers, body = await app_request_raw("GET", f"/l/{token}", client_host=host)
        assert status == 200
        bodies.append(body.decode("utf-8"))
    assert "Birthday" in bodies[0]
    assert bodies[1] == INDEX, "over its budget a client reads no list, but the page opens"
