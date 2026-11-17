"""The search keys a dashboard card's query needs: ``list:"Name"`` (a list's
Things), ``changed:`` with ``sort:changed``, relative dates (``added>-7d``)
and ``!place`` (the top level).

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import update

from app.application.thing_query.compiler import relative_date
from db.models import Thing, ThingList
from tests.test_things_query_api import _invalid, _names
from tests.test_things_table import _walk
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _set(api_database, thing: dict, **values) -> None:
    async with api_database.session_factory() as db:
        await db.execute(update(Thing).where(Thing.id == UUID(thing["id"])).values(**values))
        await db.commit()


async def test_list_finds_a_static_lists_things_by_its_name(api_database) -> None:
    alice = await member(api_database, "keys-list-static")
    amp = await alice.thing("Amp")
    dac = await alice.thing("DAC")
    await alice.thing("Lamp")
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wish list"})
    for thing in (amp, dac):
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": thing["id"]})

    for query in ['list:"Wish list"', 'list:"WISH LIST"', 'list="wish list"']:
        assert await _names(alice, query) == ["Amp", "DAC"], query
    assert await _names(alice, '-list:"Wish list"') == ["Lamp"]
    assert await _names(alice, 'list:"Wish list" OR name:lamp') == ["Amp", "DAC", "Lamp"]
    # The whole name, not a part of it.
    message, at = await _invalid(alice, "list:wish")
    assert message == 'There is no list "wish"' and at == "wish"

    # A card keeps the name: once the list is renamed, it names no list.
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"name": "Gifts"})
    message, at = await _invalid(alice, 'list:"Wish list"')
    assert message == 'There is no list "Wish list"' and at == '"Wish list"'
    assert await _names(alice, "list:gifts") == ["Amp", "DAC"]


async def test_list_finds_what_a_dynamic_lists_search_and_filters_find(api_database) -> None:
    alice = await member(api_database, "keys-list-dynamic")
    garage = await alice.thing("Garage", is_place=True)
    rack = await alice.thing("Rack", is_place=True, parent_id=garage["id"])
    await alice.thing("Drill", parent_id=rack["id"], status="owned", tags=["tools"])
    await alice.thing("Driver", parent_id=rack["id"], status="owned")
    await alice.thing("Dremel", parent_id=rack["id"], status="wanted", tags=["tools"])
    await alice.thing("Dowel", status="owned", tags=["tools"])
    await alice.thing("Saw", parent_id=garage["id"], status="owned", tags=["tools"])
    await alice.ok(
        "POST",
        "/api/lists",
        {
            "name": "Garage tools",
            "q": "name:d",
            "place_id": garage["id"],
            "status": "owned",
            "tag": "tools",
        },
    )
    # What the list's own view finds: its search within its place, of its status and tag.
    view = await alice.ok(
        "GET",
        "/api/things",
        q="name:d",
        within=garage["id"],
        status="owned",
        tag="tools",
        limit=200,
    )
    assert sorted(item["name"] for item in view["items"]) == ["Drill"]
    assert await _names(alice, 'list:"Garage tools"') == ["Drill"]
    assert await _names(alice, 'list:"garage tools" OR name:saw') == ["Drill", "Saw"]

    await alice.ok("POST", "/api/lists", {"name": "Everything", "q": ""})
    assert await _names(alice, "list:everything is:place") == ["Garage", "Rack"]


async def test_a_lists_search_names_no_list(api_database) -> None:
    alice = await member(api_database, "keys-list-cycle")
    await alice.thing("Amp")
    status, body, _ = await alice.call(
        "POST", "/api/lists", {"name": "Loop", "q": 'name:amp list:"Loop"'}
    )
    assert status == 422 and body["detail"]["code"] == "thing.query_invalid", body
    assert body["detail"]["params"] == {"start": 9, "end": 20}
    plain = await alice.ok("POST", "/api/lists", {"name": "Plain", "q": "name:amp"})
    status, body, _ = await alice.call("PATCH", f"/api/lists/{plain['id']}", {"q": "list:plain"})
    assert status == 422 and body["detail"]["code"] == "thing.query_invalid", body

    # One saved some other way (an import) is refused where it is named, not followed.
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingList).where(ThingList.id == UUID(plain["id"])).values(q="list:plain")
        )
        await db.commit()
    message, at = await _invalid(alice, "list:plain")
    assert message == 'The list "Plain" searches with list:, which a list cannot'
    assert at == "plain"
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingList).where(ThingList.id == UUID(plain["id"])).values(q="class:nope")
        )
        await db.commit()
    message, at = await _invalid(alice, "list:plain")
    assert message == 'The search of the list "Plain": There is no class "nope"' and at == "plain"
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingList).where(ThingList.id == UUID(plain["id"])).values(q="(name:amp")
        )
        await db.commit()
    message, at = await _invalid(alice, "list:plain")
    assert message.startswith('The search of the list "Plain": ') and at == "plain"
    # A sort its own view refuses is refused here too.
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingList)
            .where(ThingList.id == UUID(plain["id"]))
            .values(q="name:amp sort:nope.ram")
        )
        await db.commit()
    status, body, _ = await alice.call("GET", "/api/things", q="name:amp sort:nope.ram")
    assert status == 422 and body["detail"]["message"] == 'There is no class "nope"', body
    message, at = await _invalid(alice, "list:plain")
    assert message == 'The search of the list "Plain": There is no class "nope"' and at == "plain"


async def test_changed_is_when_a_thing_was_last_changed(api_database) -> None:
    alice = await member(api_database, "keys-changed")
    now = datetime.now(UTC)
    when = {"Fresh": now - timedelta(hours=1), "Week": now - timedelta(days=8)}
    when["Old"] = datetime(2025, 3, 1, 12, 0, tzinfo=UTC)
    for name, at in when.items():
        await _set(api_database, await alice.thing(name), updated_at=at)

    assert await _names(alice, "changed>-7d") == ["Fresh"]
    assert await _names(alice, "changed:2025-03") == ["Old"]
    assert await _names(alice, "changed<2026 OR changed>-1d") == ["Fresh", "Old"]
    names = [item["name"] for item in await _walk(alice, 1, q="sort:changed:desc")]
    assert names == ["Fresh", "Week", "Old"]
    names = [item["name"] for item in await _walk(alice, 1, q="sort:changed")]
    assert names == ["Old", "Week", "Fresh"]
    message, _ = await _invalid(alice, "!changed")
    assert "every Thing has one" in message


async def test_a_relative_date_counts_back_from_now(api_database) -> None:
    alice = await member(api_database, "keys-relative")
    now = datetime.now(UTC)
    for name, days in {"3d": 3, "10d": 10, "40d": 40, "400d": 400}.items():
        await _set(api_database, await alice.thing(name), created_at=now - timedelta(days=days))

    assert await _names(alice, "added>-7d") == ["3d"]
    # ``:`` is since then.
    assert await _names(alice, "added:-7d") == ["3d"]
    assert await _names(alice, "added>=-2w") == ["10d", "3d"]
    assert await _names(alice, "added<-1m") == ["400d", "40d"]
    assert await _names(alice, "added>-12m") == ["10d", "3d", "40d"]
    assert await _names(alice, "added:-1y..-1m") == ["40d"]
    assert await _names(alice, "-added>-7d") == ["10d", "400d", "40d"]
    for query in ["added=-7d", "added!=-7d"]:
        message, _ = await _invalid(alice, query)
        assert message.startswith("A relative date (-7d, +30d) is compared with"), query
    message, at = await _invalid(alice, "added>-9999y")
    assert message == "That is too far off" and at == "-9999y"
    message, at = await _invalid(alice, "added>-7x")
    assert "-7d" in message and at == "-7x"


async def test_a_relative_date_is_a_day_for_a_date(api_database) -> None:
    alice = await member(api_database, "keys-relative-day")
    today = datetime.now(UTC).date()
    for name, days in {"Today": 0, "Week": 7, "Month": 31}.items():
        await alice.thing(name, purchased_at=(today - timedelta(days=days)).isoformat())
    await alice.thing("Never")

    # ``-7d`` is that day: ``>`` is after it, ``>=`` from it.
    assert await _names(alice, "bought>-7d") == ["Today"]
    assert await _names(alice, "bought>=-7d") == ["Today", "Week"]
    assert await _names(alice, "bought:-7d") == ["Today", "Week"]
    assert await _names(alice, "bought<=-7d") == ["Month", "Week"]
    assert await _names(alice, "bought<-7d") == ["Month"]


async def test_a_relative_date_ahead_counts_forward_from_today(api_database) -> None:
    """``+30d`` is thirty days ahead: what the "Warranties ending" preset
    (``warranty:-30d..+30d``) needs."""

    alice = await member(api_database, "keys-relative-ahead")
    today = datetime.now(UTC).date()
    for name, days in {"Ended": -5, "Soon": 3, "Month": 20, "Later": 40}.items():
        await alice.thing(name, warranty_until=(today + timedelta(days=days)).isoformat())
    await alice.thing("None")

    assert await _names(alice, "warranty<+30d") == ["Ended", "Month", "Soon"]
    assert await _names(alice, "warranty>+30d") == ["Later"]
    assert await _names(alice, "warranty:+3d") == ["Later", "Month", "Soon"]
    assert await _names(alice, "warranty:-7d..+30d") == ["Ended", "Month", "Soon"]
    for query in ["warranty=+7d", "warranty!=+7d"]:
        message, _ = await _invalid(alice, query)
        assert message.startswith("A relative date (-7d, +30d) is compared with"), query
    message, at = await _invalid(alice, "warranty<+9999y")
    assert message == "That is too far off" and at == "+9999y"


async def test_not_place_is_the_top_level(api_database) -> None:
    alice = await member(api_database, "keys-top-level")
    garage = await alice.thing("Garage", is_place=True)
    rack = await alice.thing("Rack", is_place=True, parent_id=garage["id"])
    await alice.thing("Drill", parent_id=rack["id"])
    await alice.thing("Lamp")

    assert await _names(alice, "!place") == ["Garage", "Lamp"]
    assert await _names(alice, "is:place !place") == ["Garage"]
    assert await _names(alice, "place:*") == ["Drill", "Rack"]
    assert await _names(alice, "-place:*") == ["Garage", "Lamp"]
    # ``place:any`` lets go of it.
    assert await _names(alice, "!place place:any") == ["Drill", "Garage", "Lamp", "Rack"]


@pytest.mark.parametrize(
    ("now", "text", "then"),
    [
        (datetime(2026, 3, 31, 9, 30, tzinfo=UTC), "-1m", datetime(2026, 2, 28, 9, 30, tzinfo=UTC)),
        (datetime(2024, 3, 31, 9, 30, tzinfo=UTC), "-1m", datetime(2024, 2, 29, 9, 30, tzinfo=UTC)),
        (
            datetime(2026, 1, 31, 9, 30, tzinfo=UTC),
            "-2m",
            datetime(2025, 11, 30, 9, 30, tzinfo=UTC),
        ),
        (datetime(2024, 2, 29, 9, 30, tzinfo=UTC), "-1y", datetime(2023, 2, 28, 9, 30, tzinfo=UTC)),
        (
            datetime(2026, 1, 15, 9, 30, tzinfo=UTC),
            "-1m",
            datetime(2025, 12, 15, 9, 30, tzinfo=UTC),
        ),
        (
            datetime(2026, 11, 17, 9, 30, tzinfo=UTC),
            "-2w",
            datetime(2026, 11, 3, 9, 30, tzinfo=UTC),
        ),
        (datetime(2026, 1, 31, 9, 30, tzinfo=UTC), "+1m", datetime(2026, 2, 28, 9, 30, tzinfo=UTC)),
        (
            datetime(2026, 11, 30, 9, 30, tzinfo=UTC),
            "+3m",
            datetime(2027, 2, 28, 9, 30, tzinfo=UTC),
        ),
        (datetime(2024, 2, 29, 9, 30, tzinfo=UTC), "+1y", datetime(2025, 2, 28, 9, 30, tzinfo=UTC)),
        (
            datetime(2026, 11, 17, 9, 30, tzinfo=UTC),
            "+2w",
            datetime(2026, 12, 1, 9, 30, tzinfo=UTC),
        ),
        (
            datetime(2026, 11, 17, 9, 30, tzinfo=UTC),
            "-7D",
            datetime(2026, 11, 10, 9, 30, tzinfo=UTC),
        ),
    ],
)
async def test_a_month_away_from_its_end_is_the_shorter_months_last_day(now, text, then) -> None:
    """``relative_date`` with its clock given: a month or a year back or ahead
    from the 29th to 31st lands on the last day of a shorter month, never fails."""

    assert relative_date(text, now) == then
