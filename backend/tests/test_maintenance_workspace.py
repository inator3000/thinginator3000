"""The workspace's maintenance across its Things: Upcoming (owned Things'
open entries, the soonest first), History (done and skipped, the latest
first, with what it cost), their filters and pages, and the nav badge's
summary.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio

TODAY = datetime.now(UTC).date()


def _day(offset: int) -> str:
    return (TODAY + timedelta(days=offset)).isoformat()


def _titles(page: dict) -> list[str]:
    return [item["title"] for item in page["items"]]


async def _add(person, thing: dict, **fields) -> dict:
    return await person.ok("POST", f"/api/things/{thing['id']}/maintenance", fields)


async def test_upcoming_lists_owned_things_open_entries_overdue_first(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    boiler = await alice.thing("Boiler")
    sold = await alice.thing("Old bike")
    await _add(alice, car, title="Tyres", scheduled_on=_day(20))
    await _add(alice, boiler, title="Service", scheduled_on=_day(-3))
    await _add(alice, car, title="Someday")
    await _add(alice, boiler, title="Done", done_on=_day(-1))
    await _add(alice, sold, title="Chain", scheduled_on=_day(-10))
    await alice.ok("PATCH", f"/api/things/{sold['id']}", {"status": "gone"})

    page = await alice.ok("GET", "/api/maintenance", today=TODAY.isoformat())

    assert _titles(page) == ["Service", "Tyres", "Someday"]
    first = page["items"][0]
    assert (first["thing"]["name"], first["days_left"], first["state"]) == ("Boiler", -3, "planned")
    assert page["items"][2]["days_left"] is None
    assert page["spent"] is None


async def test_upcoming_windows_and_the_badge_count_from_the_readers_day(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    for title, offset in (("Late", -2), ("Today", 0), ("Week", 7), ("Month", 30), ("Later", 91)):
        await _add(alice, car, title=title, scheduled_on=_day(offset))
    await _add(alice, car, title="Undated")
    today = TODAY.isoformat()

    async def titles(due: str) -> list[str]:
        return _titles(await alice.ok("GET", "/api/maintenance", due=due, today=today))

    assert await titles("overdue") == ["Late"]
    assert await titles("7") == ["Late", "Today", "Week"]
    assert await titles("30") == ["Late", "Today", "Week", "Month"]
    assert await titles("all") == ["Late", "Today", "Week", "Month", "Later", "Undated"]
    summary = await alice.ok("GET", "/api/maintenance/summary", today=today)
    assert (summary["overdue"], summary["due_soon"], summary["today"]) == (1, 2, today)
    # A reader a day ahead sees "Today" overdue too.
    ahead = await alice.ok("GET", "/api/maintenance/summary", today=_day(1))
    assert ahead["overdue"] == 2


async def test_skipped_and_done_entries_are_history_not_upcoming(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    # Skipped keeps its planned cost: History's spent must still leave it out.
    oil = await _add(
        alice,
        car,
        title="Oil",
        scheduled_on=_day(-5),
        cost="7",
        currency="EUR",
        repeat={"every": 1, "unit": "year"},
    )
    await alice.ok(
        "POST", f"/api/things/{car['id']}/maintenance/{oil['id']}/skip", {"on": _day(-4)}
    )
    await _add(alice, car, title="Wash", done_on=_day(-2), cost="10", currency="EUR")
    await _add(alice, car, title="Polish", done_on=_day(-30), cost="5", currency="EUR")
    await _add(alice, car, title="Fee", done_on=_day(-1), cost="100", currency="UAH")

    upcoming = await alice.ok("GET", "/api/maintenance", today=TODAY.isoformat())
    history = await alice.ok("GET", "/api/maintenance", view="history")

    # The skipped one is history; only the next one it planned is upcoming.
    assert _titles(upcoming) == ["Oil"] and upcoming["items"][0]["days_left"] > 300
    summary = await alice.ok("GET", "/api/maintenance/summary", today=TODAY.isoformat())
    assert summary["overdue"] == 0
    assert _titles(history) == ["Fee", "Wash", "Oil", "Polish"]
    assert [item["state"] for item in history["items"]][2] == "skipped"
    # A series' rows carry its rule and its open entry (Mark done's "Next:"); a one-off none.
    nxt = upcoming["items"][0]
    rule = nxt["series"]
    assert (rule["every"], rule["unit"], rule["open_id"]) == (1, "year", nxt["id"])
    assert history["items"][2]["series"]["open_id"] == nxt["id"]
    assert history["items"][1]["series"] is None
    assert {line["currency"]: line["total"] for line in history["spent"]} == {
        "EUR": "15.00",
        "UAH": "100.00",
    }
    ranged = await alice.ok(
        "GET", "/api/maintenance", view="history", **{"from": _day(-5), "to": _day(-2)}
    )
    assert _titles(ranged) == ["Wash", "Oil"]
    assert ranged["spent"] == [{"currency": "EUR", "total": "10.00", "entries": 1}]

    # Its open entry deleted, the series waits: no open entry, whatever its history holds.
    await alice.ok("DELETE", f"/api/things/{car['id']}/maintenance/{nxt['id']}")
    waiting = await alice.ok("GET", "/api/maintenance", view="history")
    skipped = next(item for item in waiting["items"] if item["title"] == "Oil")
    assert skipped["series"]["id"] == rule["id"] and skipped["series"]["open_id"] is None


async def test_filters_by_search_place_tag_and_repeating(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)
    car = await alice.thing("Машина", parent_id=garage["id"], tags=["vehicle"])
    boiler = await alice.thing("Boiler", tags=["heating"])
    await _add(alice, car, title="Oil", repeat={"every": 6, "unit": "month"})
    await _add(alice, car, title="Wipers")
    await _add(alice, boiler, title="Descale")

    async def titles(**query) -> list[str]:
        return sorted(_titles(await alice.ok("GET", "/api/maintenance", **query)))

    assert await titles(q="МАШ") == ["Oil", "Wipers"]
    assert await titles(q="desc") == ["Descale"]
    assert await titles(place_id=garage["id"]) == ["Oil", "Wipers"]
    assert await titles(tag="Heating") == ["Descale"]
    assert await titles(repeating="true") == ["Oil"]
    assert await titles(repeating="false") == ["Descale", "Wipers"]
    status, body, _ = await alice.call(
        "GET", "/api/maintenance", place_id="019f0000-0000-7000-8000-000000000999"
    )
    assert (status, body["detail"]["code"]) == (404, "thing.not_found")


async def test_pages_follow_one_another_without_repeats(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    for number in range(5):
        await _add(alice, car, title=f"Up {number}", scheduled_on=_day(number))
        await _add(alice, car, title=f"Done {number}", done_on=_day(-number))
    # Two undated ones: a page ends on one, and the next page starts after it.
    await _add(alice, car, title="Up undated")
    await _add(alice, car, title="Up undated too")

    for view, expected in (
        ("upcoming", [f"Up {n}" for n in range(5)] + ["Up undated", "Up undated too"]),
        ("history", [f"Done {n}" for n in range(5)]),
    ):
        seen, cursor = [], None
        # A cursor that leads back would page forever: ten pages are more than enough.
        for _page in range(10):
            page = await alice.ok(
                "GET",
                "/api/maintenance",
                view=view,
                limit=2,
                cursor=cursor,
                today=TODAY.isoformat(),
            )
            seen += _titles(page)
            if cursor is not None:
                assert page["spent"] is None
            if not page["has_more"]:
                break
            cursor = page["next_cursor"]
        assert seen == expected, view
    # A cursor names its own filters: another view's is refused.
    first = await alice.ok("GET", "/api/maintenance", limit=2, today=TODAY.isoformat())
    status, _body, _ = await alice.call(
        "GET", "/api/maintenance", view="history", cursor=first["next_cursor"]
    )
    assert status == 400


async def test_upcoming_first_page_counts_the_whole_list_and_what_the_filters_keep(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car", tags=["vehicle"])
    boiler = await alice.thing("Boiler")
    sold = await alice.thing("Old bike")
    for offset in (-3, -1, 0, 5):
        await _add(alice, car, title=f"Car {offset}", scheduled_on=_day(offset))
    await _add(alice, boiler, title="Descale", scheduled_on=_day(-2))
    await _add(alice, boiler, title="Someday")
    await _add(alice, boiler, title="Done", done_on=_day(-1))
    await _add(alice, sold, title="Chain", scheduled_on=_day(-10))
    await alice.ok("PATCH", f"/api/things/{sold['id']}", {"status": "gone"})
    await _add(bob, await bob.thing("Van"), title="Not hers", scheduled_on=_day(-1))
    today = TODAY.isoformat()

    async def counts(**query) -> dict | None:
        page = await alice.ok("GET", "/api/maintenance", today=today, **query)
        return page["scheduled"]

    # Counted in the database, past the first page's two rows.
    assert await counts(limit=2) == {"matching": 6, "overdue": 3, "total": 6}
    assert await counts(tag="vehicle") == {"matching": 4, "overdue": 2, "total": 6}
    assert await counts(q="desc") == {"matching": 1, "overdue": 1, "total": 6}
    assert await counts(due="7", q="car") == {"matching": 4, "overdue": 2, "total": 6}
    assert await counts(q="nothing like it") == {"matching": 0, "overdue": 0, "total": 6}
    # A reader a day ahead sees today's one overdue too.
    ahead = await alice.ok("GET", "/api/maintenance", today=_day(1))
    assert ahead["scheduled"]["overdue"] == 4
    # Only the first page carries them, and History never does.
    first = await alice.ok("GET", "/api/maintenance", limit=2, today=today)
    later = await alice.ok(
        "GET", "/api/maintenance", limit=2, cursor=first["next_cursor"], today=today
    )
    assert later["scheduled"] is None
    assert (await alice.ok("GET", "/api/maintenance", view="history"))["scheduled"] is None
    empty = await member(api_database, "carol")
    assert (await empty.ok("GET", "/api/maintenance"))["scheduled"] == {
        "matching": 0,
        "overdue": 0,
        "total": 0,
    }


async def test_another_workspace_sees_none_of_it(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car")
    await _add(alice, car, title="Secret", scheduled_on=_day(-1))
    await _add(alice, car, title="Done secret", done_on=_day(-1))

    assert (await bob.ok("GET", "/api/maintenance"))["items"] == []
    assert (await bob.ok("GET", "/api/maintenance", view="history"))["items"] == []
    assert (await bob.ok("GET", "/api/maintenance/summary"))["overdue"] == 0
    status, _body, _ = await bob.call("GET", "/api/maintenance", place_id=car["id"])
    assert status == 404
