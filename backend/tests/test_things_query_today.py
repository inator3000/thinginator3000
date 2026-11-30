"""``today`` and relative dates (``+60d``, ``-1y``) in a search count from
the account's own day: the time zone chosen in Preferences, else the one its
browser reported, else UTC. So a SIM card expiring "today" is today where
its owner is, wherever the search runs (Things page, a saved list, the API).

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.application.thing_query.today import search_today
from tests.test_list_shares_api import _public, _token
from tests.test_things_query_api import _invalid, _names
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


def _far_zone() -> str:
    """A zone whose day is not the UTC day right now: fourteen hours ahead
    from 10:00 UTC on, eleven behind before 11:00 UTC."""

    return "Pacific/Kiritimati" if datetime.now(UTC).hour >= 10 else "Pacific/Pago_Pago"


async def _far_away(alice: Member) -> date:
    """Sets the account's zone to ``_far_zone()``; its day now."""

    zone = _far_zone()
    await alice.ok("PATCH", "/api/auth/preferences", {"time_zone": zone})
    day = datetime.now(ZoneInfo(zone)).date()
    assert day != datetime.now(UTC).date()
    return day


async def _sim_class(alice: Member) -> str:
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "SIM", "fields": [{"name": "Expiry", "type": "date"}]}
    )
    return cls["id"], cls["fields"][0]["id"]


async def _sim(alice: Member, name: str, cls: tuple[str, str], expiry: date) -> None:
    class_id, field_id = cls
    await alice.thing(
        name,
        class_ids=[class_id],
        field_values=[{"field_id": field_id, "value": expiry.isoformat()}],
    )


async def test_today_and_relative_days_of_a_date_field_count_from_the_accounts_day(
    api_database,
) -> None:
    alice = await member(api_database, "today-field")
    today = await _far_away(alice)
    cls = await _sim_class(alice)
    for name, days in {"Gone": -1, "Today": 0, "Soon": 30, "Later": 90}.items():
        await _sim(alice, name, cls, today + timedelta(days=days))

    assert await _names(alice, "sim.expiry<today") == ["Gone"]
    assert await _names(alice, "sim.expiry:<today") == ["Gone"]
    assert await _names(alice, "sim.expiry:<=today") == ["Gone", "Today"]
    assert await _names(alice, "sim.expiry:today") == ["Today"]
    assert await _names(alice, "sim.expiry=TODAY") == ["Today"]
    assert await _names(alice, "sim.expiry!=today") == ["Gone", "Later", "Soon"]
    assert await _names(alice, "sim.expiry>today") == ["Later", "Soon"]
    assert await _names(alice, "sim.expiry:<+60d") == ["Gone", "Soon", "Today"]
    assert await _names(alice, "sim.expiry:+0d") == ["Later", "Soon", "Today"]
    assert await _names(alice, "sim.expiry:today..+60d") == ["Soon", "Today"]
    assert await _names(alice, "sim.expiry:-1d..today") == ["Gone", "Today"]


async def test_months_and_years_ahead_and_back_are_calendar_months(api_database) -> None:
    alice = await member(api_database, "today-months")
    today = await _far_away(alice)
    cls = await _sim_class(alice)
    year_on = today.replace(year=today.year + 1, day=min(today.day, 28))
    await _sim(alice, "Year", cls, year_on)
    await _sim(alice, "Month", cls, today + timedelta(days=20))

    assert await _names(alice, "sim.expiry<+1m") == ["Month"]
    assert await _names(alice, "sim.expiry>=+1y") == (["Year"] if today.day <= 28 else [])
    assert await _names(alice, "sim.expiry<+2y") == ["Month", "Year"]


async def test_built_in_dates_read_today_from_the_accounts_day(api_database) -> None:
    alice = await member(api_database, "today-builtin")
    today = await _far_away(alice)
    for name, days in {"Yesterday": -1, "Today": 0, "Tomorrow": 1}.items():
        day = (today + timedelta(days=days)).isoformat()
        await alice.thing(name, purchased_at=day, warranty_until=day)

    assert await _names(alice, "bought:today") == ["Today"]
    assert await _names(alice, "bought>-1d") == ["Today", "Tomorrow"]
    assert await _names(alice, "warranty<today") == ["Yesterday"]
    assert await _names(alice, "warranty<=today") == ["Today", "Yesterday"]
    assert await _names(alice, "warranty>=+1d") == ["Tomorrow"]


async def test_added_today_is_the_accounts_day_as_a_utc_day(api_database) -> None:
    """``added`` is a moment: ``today`` is the account's day as ``added:``
    reads a day written out, so ``added:today`` is ``added:<that day>``."""

    alice = await member(api_database, "today-added")
    today = await _far_away(alice)
    await alice.thing("New")

    found = await _names(alice, "added:today")
    assert found == await _names(alice, f"added:{today.isoformat()}")
    assert await _names(alice, "added<today") == await _names(alice, f"added<{today.isoformat()}")


async def test_without_a_zone_today_is_the_utc_day(api_database) -> None:
    alice = await member(api_database, "today-utc")
    today = datetime.now(UTC).date()
    for name, days in {"Yesterday": -1, "Today": 0}.items():
        await alice.thing(name, purchased_at=(today + timedelta(days=days)).isoformat())

    assert await _names(alice, "bought:today") == ["Today"]
    assert await _names(alice, "bought<today") == ["Yesterday"]


async def test_overdue_maintenance_counts_from_the_accounts_day(api_database) -> None:
    alice = await member(api_database, "today-maintenance")
    today = await _far_away(alice)
    for name, days in {"Late": -1, "Now": 0}.items():
        thing = await alice.thing(name, status="owned")
        await alice.ok(
            "POST",
            f"/api/things/{thing['id']}/maintenance",
            {"title": "Check", "scheduled_on": (today + timedelta(days=days)).isoformat()},
        )

    assert await _names(alice, "maintenance:overdue") == ["Late"]


async def test_a_saved_lists_search_reads_today_as_its_reader_does(api_database) -> None:
    alice = await member(api_database, "today-list")
    today = await _far_away(alice)
    cls = await _sim_class(alice)
    await _sim(alice, "Gone", cls, today - timedelta(days=1))
    await _sim(alice, "Today", cls, today)
    saved = await alice.ok(
        "POST", "/api/lists", {"kind": "dynamic", "name": "Expired", "q": "sim.expiry<today"}
    )

    assert saved["q"] == "sim.expiry<today"
    assert await _names(alice, "list:Expired") == ["Gone"]


async def test_without_a_chosen_zone_today_is_the_day_of_the_zone_the_browser_reported(
    api_database,
) -> None:
    alice = await member(api_database, "today-detected")
    zone = _far_zone()
    await alice.ok("PATCH", "/api/auth/preferences", {"detected_time_zone": zone})
    today = datetime.now(ZoneInfo(zone)).date()
    for name, days in {"Yesterday": -1, "Today": 0}.items():
        await alice.thing(name, purchased_at=(today + timedelta(days=days)).isoformat())

    assert await _names(alice, "bought:today") == ["Today"]


async def test_the_zone_chosen_in_preferences_wins_over_the_one_the_browser_reported(
    api_database,
) -> None:
    alice = await member(api_database, "today-chosen")
    zone = _far_zone()
    await alice.ok(
        "PATCH", "/api/auth/preferences", {"time_zone": zone, "detected_time_zone": "UTC"}
    )
    today = datetime.now(ZoneInfo(zone)).date()
    assert today != datetime.now(UTC).date()
    for name, days in {"Yesterday": -1, "Today": 0, "Tomorrow": 1}.items():
        await alice.thing(name, purchased_at=(today + timedelta(days=days)).isoformat())

    assert await _names(alice, "bought:today") == ["Today"]


async def test_a_shared_link_reads_today_as_the_account_that_shared_it(api_database) -> None:
    """Whoever opens the link has no account; the list finds what its owner's
    page finds, not what the UTC day would."""

    alice = await member(api_database, "today-link")
    today = await _far_away(alice)
    for name, days in {"Yesterday": -1, "Today": 0, "Tomorrow": 1}.items():
        await alice.thing(name, purchased_at=(today + timedelta(days=days)).isoformat())
    bought = await alice.ok(
        "POST", "/api/lists", {"kind": "dynamic", "name": "Bought", "q": "bought:today"}
    )
    assert await _names(alice, "list:Bought") == ["Today"]
    token = _token((await alice.ok("PUT", f"/api/lists/{bought['id']}/share"))["path"])

    status, page, _headers = await _public(token)

    assert status == 200
    assert [thing["name"] for thing in page["things"]] == ["Today"]


async def test_a_request_leaves_no_account_behind_for_what_runs_after_it(api_database) -> None:
    """A search with no account of its own (a public route, a job that did
    not pass its day) reads the UTC day, never the day of the request that
    ran before it in the same task, as a test client runs them all."""

    alice = await member(api_database, "today-scope")
    await _far_away(alice)
    assert await _names(alice, "bought:today") == []

    async with api_database.session_factory() as db:
        assert await search_today(db) == datetime.now(UTC).date()


async def test_today_takes_no_other_word(api_database) -> None:
    alice = await member(api_database, "today-words")
    message, at = await _invalid(alice, "bought<tomorrow")
    assert "today" in message and at == "tomorrow"
