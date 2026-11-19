"""Text a client puts in a query string or a default search, with a character
no database column can hold (NUL), is refused with 422 as in request bodies.

PostgreSQL refuses a NUL in a bound parameter, so before the check these were
500s there while SQLite answered them; every test runs on both. A tab is
not refused: pasted into a search it reads as a space.
"""

from __future__ import annotations

import pytest

from tests.app_http import app_request
from tests.test_workspaces_api import personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _get(who, raw: str) -> tuple[int, dict]:
    status, body, _ = await app_request(
        "GET", raw, headers={"authorization": f"Bearer {who.token}"}, client_host=who.host
    )
    return status, body


def _refused_as_unstorable(body: dict) -> bool:
    return any(item.get("type") == "text_unstorable" for item in body.get("detail", []))


@pytest.mark.parametrize(
    "raw",
    [
        "/api/things?q=%00",
        "/api/things?q=name%3A%22a%00b%22",
        "/api/things?tag=%00",
        "/api/maintenance?q=%00",
        "/api/maintenance?view=history&q=a%00b",
        "/api/maintenance?tag=%00",
    ],
)
async def test_a_nul_in_a_search_or_tag_of_the_query_string_is_refused(
    api_database, raw: str
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Box", tags=["a"])

    status, body = await _get(alice, raw)

    assert status == 422, (raw, status, body)
    assert _refused_as_unstorable(body), body


async def test_a_nul_in_the_slot_pickers_search_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "Bay", "type": "item"}]}
    )
    box = await alice.thing("eva-01", class_ids=[server["id"]])
    bay = server["fields"][0]["id"]

    status, body = await _get(alice, f"/api/things/{box['id']}/slots/{bay}/candidates?q=a%00")

    assert status == 422, body
    assert _refused_as_unstorable(body), body


@pytest.mark.parametrize("text", ["a\u0000b", 'name:"a\u0000b"'])
async def test_a_default_search_with_a_nul_is_refused_and_the_old_one_kept(
    api_database, text: str
) -> None:
    alice = await member(api_database, "alice")
    space = await personal_id(alice)
    before = await alice.ok("GET", f"/api/workspaces/{space}")

    status, body, _ = await alice.call(
        "PUT", f"/api/workspaces/{space}/default-search", {"default_search": text}
    )

    assert status == 422, body
    assert _refused_as_unstorable(body), body
    after = await alice.ok("GET", f"/api/workspaces/{space}")
    assert after["default_search"] == before["default_search"]


async def test_a_tab_in_a_search_or_default_search_reads_as_a_space(api_database) -> None:
    alice = await member(api_database, "alice")
    space = await personal_id(alice)
    await alice.thing("box card")

    status, body = await _get(alice, "/api/things?q=box%09card")
    assert status == 200, body
    assert [t["name"] for t in body["items"]] == ["box card"]
    status, body = await _get(alice, "/api/maintenance?q=box%09card")
    assert status == 200, body
    saved = await alice.ok(
        "PUT", f"/api/workspaces/{space}/default-search", {"default_search": "box\tcard"}
    )
    assert saved["default_search"] == "box\tcard"


async def test_searches_without_such_characters_still_answer(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Box", tags=["a"])

    found = await alice.ok("GET", "/api/things", q="box", tag="a")
    assert [t["name"] for t in found["items"]] == ["Box"]
    assert (await alice.ok("GET", "/api/maintenance", q="box", tag="a"))["items"] == []
