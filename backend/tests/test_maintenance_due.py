"""The dashboard's "Maintenance due": planned entries of owned Things due
within 30 days or overdue, the soonest first.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _day(offset: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=offset)).isoformat()


async def test_due_and_overdue_entries_of_owned_things_the_soonest_first(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    boiler = await alice.thing("Котел")
    car = await alice.thing("Car")
    sold = await alice.thing("Old bike", status="gone")
    wish = await alice.thing("New bike", status="wanted")
    theirs = await bob.thing("Bob's van")

    async def add(person, thing, title, **fields):
        return await person.ok(
            "POST", f"/api/things/{thing['id']}/maintenance", {"title": title, **fields}
        )

    await add(alice, boiler, "In 30 days", scheduled_on=_day(30), cost="80", currency="USD")
    await add(alice, boiler, "In 31 days", scheduled_on=_day(31))
    await add(alice, car, "Long overdue", scheduled_on=_day(-400))
    await add(alice, car, "Today", scheduled_on=_day(0))
    await add(alice, car, "Some day")
    await add(alice, car, "Done late", scheduled_on=_day(-5), done_on=_day(-1))
    await add(alice, sold, "Of a gone thing", scheduled_on=_day(-2))
    await add(alice, wish, "Of a wanted thing", scheduled_on=_day(2))
    await add(bob, theirs, "Bob's", scheduled_on=_day(1))

    board = await alice.ok("GET", "/api/dashboard")

    due = board["maintenance_due"]
    assert [(item["title"], item["days_left"], item["thing"]["name"]) for item in due] == [
        ("Long overdue", -400, "Car"),
        ("Today", 0, "Car"),
        ("In 30 days", 30, "Котел"),
    ]
    assert board["maintenance_due_count"] == 3
    assert board["maintenance_overdue_count"] == 1
    last = due[2]
    assert (last["scheduled_on"], last["cost"], last["currency"]) == (_day(30), "80.00", "USD")
    assert last["thing"]["id"] == boiler["id"]
    assert (await bob.ok("GET", "/api/dashboard"))["maintenance_due_count"] == 1


async def test_a_long_list_names_the_first_eight_and_counts_them_all(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    for days in range(10, 0, -1):
        await alice.ok(
            "POST",
            f"/api/things/{bike['id']}/maintenance",
            {"title": f"Check {days}", "scheduled_on": _day(days)},
        )

    board = await alice.ok("GET", "/api/dashboard")

    assert [item["days_left"] for item in board["maintenance_due"]] == list(range(1, 9))
    assert (board["maintenance_due_count"], board["maintenance_overdue_count"]) == (10, 0)


async def test_overdue_entries_beyond_the_named_ones_are_counted(api_database) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    for days in (-1, -2, -3, -4, -5, -6, -7, -8, -9, -10, 0, 3):
        await alice.ok(
            "POST",
            f"/api/things/{bike['id']}/maintenance",
            {"title": f"Check {days}", "scheduled_on": _day(days)},
        )

    board = await alice.ok("GET", "/api/dashboard")

    assert [item["days_left"] for item in board["maintenance_due"]] == list(range(-10, -2))
    # Today is due, not overdue.
    assert (board["maintenance_due_count"], board["maintenance_overdue_count"]) == (12, 10)


async def test_nothing_due_is_an_empty_list(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp")

    board = await alice.ok("GET", "/api/dashboard")

    assert (
        board["maintenance_due"],
        board["maintenance_due_count"],
        board["maintenance_overdue_count"],
    ) == ([], 0, 0)


async def test_the_readers_day_counts_overdue_in_the_header_and_the_rows(api_database) -> None:
    # 00:30 in Kyiv (UTC+2) is 22:30 UTC the day before: the reader's today is
    # the server's tomorrow, and an entry planned for the reader's yesterday is
    # overdue in the header's count and in its own row alike.
    alice = await member(api_database, "alice")
    boiler = await alice.thing("Котел", warranty_until=_day(0))
    await alice.ok(
        "POST",
        f"/api/things/{boiler['id']}/maintenance",
        {"title": "Чистка", "scheduled_on": _day(0)},
    )

    board = await alice.ok("GET", "/api/dashboard", today=_day(1))

    assert board["maintenance_overdue_count"] == 1
    assert [item["days_left"] for item in board["maintenance_due"]] == [-1]
    assert [item["days_left"] for item in board["warranties_ending"]] == [-1]
    # Without a day the server's UTC one counts: due today, not overdue.
    plain = await alice.ok("GET", "/api/dashboard")
    assert (plain["maintenance_overdue_count"], plain["maintenance_due"][0]["days_left"]) == (0, 0)


async def test_the_windows_reach_from_the_readers_day(api_database) -> None:
    # Maintenance shows 30 days ahead; warranties (a new workspace's windows)
    # 30 ahead and 7 behind: all from the reader's day, a day off the server's
    # UTC one either way.
    alice = await member(api_database, "alice")
    ahead = await alice.thing("Boiler", warranty_until=_day(31))
    await alice.thing("Router", warranty_until=_day(-8))
    for day in (31, 30):
        await alice.ok(
            "POST",
            f"/api/things/{ahead['id']}/maintenance",
            {"title": f"On day {day}", "scheduled_on": _day(day)},
        )

    east = await alice.ok("GET", "/api/dashboard", today=_day(1))
    west = await alice.ok("GET", "/api/dashboard", today=_day(-1))

    assert [item["title"] for item in east["maintenance_due"]] == ["On day 30", "On day 31"]
    assert [(i["thing"]["name"], i["days_left"]) for i in east["warranties_ending"]] == [
        ("Boiler", 30)
    ]
    assert west["maintenance_due"] == []
    assert [(i["thing"]["name"], i["days_left"]) for i in west["warranties_ending"]] == [
        ("Router", -7)
    ]


@pytest.mark.parametrize(("sent", "read"), [(10, 1), (-10, -1)])
async def test_a_day_further_than_any_clock_reads_as_the_nearest_one(
    api_database, sent: int, read: int
) -> None:
    alice = await member(api_database, "alice")
    bike = await alice.thing("Bike")
    await alice.ok(
        "POST",
        f"/api/things/{bike['id']}/maintenance",
        {"title": "Chain", "scheduled_on": _day(0)},
    )

    board = await alice.ok("GET", "/api/dashboard", today=_day(sent))

    assert [item["days_left"] for item in board["maintenance_due"]] == [-read]


async def test_a_day_that_is_not_a_date_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")

    status, _body, _cookies = await alice.call("GET", "/api/dashboard", None, today="tomorrow")

    assert status == 422
