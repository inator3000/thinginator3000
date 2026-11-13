"""A workspace's warranty windows: a warranty "ends soon" ``warranty_soon_days``
before its end (30 unless changed), and the dashboard's "Warranties ending"
keeps an ended one ``warranty_ended_days`` after it (7 unless changed). Its
owners change them (0..365); every member reads them.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _day(offset: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=offset)).isoformat()


def _windows(body: dict) -> tuple[int, int]:
    return body["warranty_soon_days"], body["warranty_ended_days"]


async def _listed(who, **query) -> list[tuple[str, int]]:
    board = await who.ok("GET", "/api/dashboard", **query)
    return [(item["thing"]["name"], item["days_left"]) for item in board["warranties_ending"]]


async def test_a_workspace_starts_with_30_days_ahead_and_7_behind(api_database) -> None:
    alice = await member(api_database, "alice")
    for name, offset in (("In 30", 30), ("In 31", 31), ("Ended 7", -7), ("Ended 8", -8)):
        await alice.thing(name, warranty_until=_day(offset))

    detail = await alice.ok("GET", f"/api/workspaces/{await personal_id(alice)}")
    assert _windows(detail) == (30, 7)
    assert _windows(await alice.ok("GET", "/api/settings")) == (30, 7)
    assert await _listed(alice) == [("Ended 7", -7), ("In 30", 30)]


async def test_the_dashboard_follows_the_workspaces_own_windows(api_database) -> None:
    alice = await member(api_database, "alice")
    for name, offset in (("In 10", 10), ("In 11", 11), ("Today", 0), ("Yesterday", -1)):
        await alice.thing(name, warranty_until=_day(offset))
    space = await personal_id(alice)

    assert (await alice.ok("GET", "/api/dashboard"))["warranty_soon_days"] == 30

    await alice.ok(
        "PATCH", f"/api/workspaces/{space}", {"warranty_soon_days": 10, "warranty_ended_days": 0}
    )
    assert await _listed(alice) == [("Today", 0), ("In 10", 10)]
    # The window the list was picked with comes with it.
    assert (await alice.ok("GET", "/api/dashboard"))["warranty_soon_days"] == 10

    await alice.ok("PATCH", f"/api/workspaces/{space}", {"warranty_ended_days": 1})
    assert await _listed(alice) == [("Yesterday", -1), ("Today", 0), ("In 10", 10)]
    # Counted from the reader's day, like the rest of the dashboard.
    assert await _listed(alice, today=_day(1)) == [("Today", -1), ("In 10", 9), ("In 11", 10)]


async def test_the_windows_are_the_workspaces_own_and_saved(api_database) -> None:
    alice = await member(api_database, "alice")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})

    await alice.ok(
        "PATCH",
        f"/api/workspaces/{workshop['id']}",
        {"warranty_soon_days": 365, "warranty_ended_days": 0},
    )
    detail = await alice.ok("GET", f"/api/workspaces/{workshop['id']}")
    assert _windows(detail) == (365, 0)
    assert detail["default_currency"] == "EUR", "the other settings stay"
    status, settings, _ = await call_in(alice, workshop["id"], "GET", "/api/settings")
    assert (status, _windows(settings)) == (200, (365, 0))
    status, settings, _ = await call_in(alice, await personal_id(alice), "GET", "/api/settings")
    assert _windows(settings) == (30, 7), "the other workspace keeps its own"

    # PUT /api/settings changes them too, and leaves out what it does not name.
    status, saved, _ = await call_in(
        alice,
        workshop["id"],
        "PUT",
        "/api/settings",
        {"default_currency": "UAH", "warranty_soon_days": 14},
    )
    assert (status, saved["default_currency"], _windows(saved)) == (200, "UAH", (14, 0))


@pytest.mark.parametrize("days", [-1, 366, "soon", 1.5])
async def test_a_window_outside_0_to_365_days_is_refused(api_database, days) -> None:
    alice = await member(api_database, "alice")
    space = await personal_id(alice)

    for field in ("warranty_soon_days", "warranty_ended_days"):
        payload = {field: days}
        status, _body, _ = await alice.call("PATCH", f"/api/workspaces/{space}", payload)
        assert status == 422, (field, days)
        status, _body, _ = await call_in(
            alice, space, "PUT", "/api/settings", {"default_currency": "EUR", **payload}
        )
        assert status == 422, (field, days)

    assert _windows(await alice.ok("GET", f"/api/workspaces/{space}")) == (30, 7)


async def test_only_owners_change_the_windows_and_every_member_reads_them(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    space = workshop["id"]
    await joined(alice, bob, space, "editor")
    await joined(alice, carol, space, "viewer")
    await alice.ok("PATCH", f"/api/workspaces/{space}", {"warranty_soon_days": 45})

    for who in (bob, carol):
        status, _body, _ = await who.call(
            "PATCH", f"/api/workspaces/{space}", {"warranty_soon_days": 5}
        )
        assert status == 403
        status, _body, _ = await call_in(
            who, space, "PUT", "/api/settings", {"default_currency": "EUR", "warranty_soon_days": 5}
        )
        assert status == 403
        status, settings, _ = await call_in(who, space, "GET", "/api/settings")
        assert (status, _windows(settings)) == (200, (45, 7))
        detail = await who.ok("GET", f"/api/workspaces/{space}")
        assert _windows(detail) == (45, 7)
