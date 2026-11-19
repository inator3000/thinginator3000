"""An edited page cursor is refused with 400, like any other cursor that is not
one the listing gave, never a 500.

The cursors are not signed, so a client can rewrite the values in one. A value
of the right type that no database column can take (a string with NUL or a
lone surrogate half, a time whose UTC instant is outside years 1 to 9999, a
whole number larger than its column) reached PostgreSQL and failed there.
Every test runs on SQLite and PostgreSQL.
"""

from __future__ import annotations

import base64
import json

import pytest
from inator_backend_kit.pagination import CURSOR_ERROR_CODES

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _decoded(cursor: str) -> dict:
    return json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))


def _encoded(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _forged(cursor: str, at: int, value: list[str]) -> str:
    payload = _decoded(cursor)
    assert payload["k"][at][0] == value[0], payload
    payload["k"][at] = value
    return _encoded(payload)


async def _refused(alice, path: str, **query) -> None:
    try:
        status, body, _ = await alice.call("GET", path, **query)
    except Exception as error:  # the app let it out: a 500 in production
        raise AssertionError(f"unhandled {type(error).__name__}: {error}"[:300]) from None
    assert status == 400, (query, status, body)
    assert body["detail"]["code"] in CURSOR_ERROR_CODES, body


TEXT = [["str", "a\u0000b"], ["str", "a\ud800b"]]
INSTANTS = [["datetime", "0001-01-01T00:00:00+14:00"], ["datetime", "9999-12-31T23:59:59-12:00"]]
BEYOND_INTEGER = [["int", str(2**31)], ["int", str(-(2**31) - 1)], ["int", str(2**63)]]


async def _things(alice) -> None:
    for name, quantity in (("a", 1), ("b", 2), ("c", 3)):
        await alice.thing(name, quantity=quantity)


async def _next(alice, path: str, **query) -> str:
    page = await alice.ok("GET", path, limit=1, **query)
    assert page["next_cursor"], page
    return page["next_cursor"]


@pytest.mark.parametrize("value", TEXT)
async def test_an_edited_text_key_is_refused(api_database, value: list[str]) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)
    for query, at in (({"sort": "name"}, 0), ({"q": "sort:maker"}, 1), ({"sort": "maker"}, 1)):
        cursor = await _next(alice, "/api/things", **query)
        await _refused(alice, "/api/things", **query, cursor=_forged(cursor, at, value))


@pytest.mark.parametrize("value", INSTANTS)
async def test_an_edited_time_key_is_refused(api_database, value: list[str]) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)
    for sort in ("added", "created_desc", "updated_desc"):
        cursor = await _next(alice, "/api/things", sort=sort)
        await _refused(alice, "/api/things", sort=sort, cursor=_forged(cursor, 0, value))

    thing = await alice.thing("logged")
    await alice.ok("PATCH", f"/api/things/{thing['id']}", {"name": "logged again"})
    path = f"/api/things/{thing['id']}/events"
    cursor = await _next(alice, path)
    await _refused(alice, path, cursor=_forged(cursor, 0, value))


@pytest.mark.parametrize("value", BEYOND_INTEGER)
async def test_an_edited_whole_number_key_beyond_its_column_is_refused(
    api_database, value: list[str]
) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)
    for query in ({"sort": "quantity"}, {"sort": "asset"}, {"q": "sort:qty"}):
        cursor = await _next(alice, "/api/things", **query)
        await _refused(alice, "/api/things", **query, cursor=_forged(cursor, 1, value))


async def test_a_cursor_as_given_still_pages(api_database) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)
    for query in ({"sort": "name"}, {"sort": "quantity"}, {"q": "sort:maker"}):
        cursor = await _next(alice, "/api/things", **query)
        page = await alice.ok("GET", "/api/things", limit=1, cursor=cursor, **query)
        assert len(page["items"]) == 1, (query, page)


@pytest.mark.parametrize("day", ["0001-01-01", "9999-12-31"])
async def test_a_maintenance_cursor_edited_to_the_ends_of_the_calendar_still_answers(
    api_database, day: str
) -> None:
    # Its keys are a day and an id, which any database takes at either end of
    # the calendar: the page after that day, not an error.
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    for at, title in enumerate(("Tyres", "Oil", "Belt")):
        await alice.ok(
            "POST",
            f"/api/things/{car['id']}/maintenance",
            {"title": title, "scheduled_on": f"2030-0{at + 1}-01"},
        )
        await alice.ok(
            "POST",
            f"/api/things/{car['id']}/maintenance",
            {"title": f"{title} before", "done_on": f"2025-0{at + 1}-01"},
        )
    for view in ("upcoming", "history"):
        cursor = await _next(alice, "/api/maintenance", view=view)
        status, body, _ = await alice.call(
            "GET", "/api/maintenance", view=view, cursor=_forged(cursor, 0, ["date", day])
        )
        assert status == 200, (view, day, status, body)
