"""A muted maintenance rule and the nav's badge.

A muted rule still lists what it finds, but tells no one: no notification,
nothing counted in the digest, nothing in the badge. Unmuted again, it tells
only of what it newly finds after that. The badge (``/maintenance/summary``)
is the overdue entries plus the Things the unmuted rules find, each Thing
once: one found by two rules, or one with an overdue entry already, counts
once; a snoozed or ignored one does not count.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from tests.test_maintenance_rule_notices import (
    RULES,
    TODAY,
    FakeSender,
    _look,
    _rule_notices,
    _sims,
)
from tests.things_support import member

pytestmark = pytest.mark.asyncio

SUMMARY = "/api/maintenance/summary"
# The badge's overdue entries count from the reader's day, held within a day
# of the server's; its rules read on the account's day, as the Rules tab does.
REAL = datetime.now(UTC).date()
SHIFT = (REAL - TODAY).days


def _day(offset: int) -> str:
    return (REAL + timedelta(days=offset)).isoformat()


async def _summary(person) -> dict:
    return await person.ok("GET", SUMMARY, today=REAL.isoformat())


async def _badge(person) -> int:
    summary = await _summary(person)
    return summary["overdue"] + summary["rule_things"]


async def test_a_muted_rule_still_lists_its_things(api_database) -> None:
    alice = await member(api_database, "rule-muted-lists")
    sims = await _sims(alice)
    await sims.add("SIM 1", 20)
    rule = await alice.ok("POST", RULES, {"name": "SIM", "q": "sim.expiry<+60d", "muted": True})
    assert rule["muted"] is True

    page = await alice.ok("GET", f"{RULES}/{rule['id']}/things")
    assert [item["thing"]["name"] for item in page["items"]] == ["SIM 1"]
    [listed] = (await alice.ok("GET", RULES))["items"]
    assert (listed["muted"], listed["matching"]) == (True, 1)


async def test_a_muted_rule_tells_no_one_and_unmuted_tells_only_what_comes_after(
    api_database,
) -> None:
    alice = await member(api_database, "rule-muted-quiet")
    await alice.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "09:00"})
    sims = await _sims(alice)
    await sims.add("Expired", -2)
    await sims.add("Soon", 20)
    rule = await alice.ok("POST", RULES, {"name": "SIM", "q": "sim.expiry<+60d"})
    await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"muted": True})
    sender = FakeSender()

    await _look(api_database, sender)
    assert await _rule_notices(alice) == []
    assert sender.sent == []

    # Unmuted: the two it found while muted are not news; a third one is.
    patched = await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"muted": False})
    assert patched["muted"] is False
    await sims.add("New", 30)
    await _look(api_database, sender, days=1)
    [told] = await _rule_notices(alice)
    assert told["title"] == "SIM · New"


async def test_the_badge_counts_what_unmuted_rules_find_each_thing_once(api_database) -> None:
    alice = await member(api_database, "rule-badge")
    sims = await _sims(alice)
    one = await sims.add("SIM 1", SHIFT + 20)
    await sims.add("SIM 2", SHIFT + 40)
    snoozed = await sims.add("SIM 3", SHIFT + 10)
    await sims.add("Later", SHIFT + 300)
    assert await _badge(alice) == 0

    # Two rules find SIM 1: it counts once.
    near = await alice.ok("POST", RULES, {"name": "Near", "q": "sim.expiry<+30d"})
    await alice.ok("POST", RULES, {"name": "Far", "q": "sim.expiry<+60d"})
    assert await _badge(alice) == 3

    # Snoozed under one rule, still found by the other: counts; under both, not.
    await alice.ok(
        "PUT",
        f"{RULES}/{near['id']}/things/{snoozed['id']}",
        {"snoozed_until": _day(5), "ignored": False},
    )
    assert await _badge(alice) == 3
    far = next(r for r in (await alice.ok("GET", RULES))["items"] if r["name"] == "Far")
    await alice.ok(
        "PUT",
        f"{RULES}/{far['id']}/things/{snoozed['id']}",
        {"snoozed_until": None, "ignored": True},
    )
    assert await _badge(alice) == 2

    # An overdue entry of SIM 1 is in the badge already: SIM 1 is not counted twice.
    await alice.ok(
        "POST", f"/api/things/{one['id']}/maintenance", {"title": "Renew", "scheduled_on": _day(-1)}
    )
    summary = await _summary(alice)
    assert (summary["overdue"], summary["rule_things"]) == (1, 1)

    # Both rules muted: only the entry is left.
    for rule in (near, far):
        await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"muted": True})
    assert await _badge(alice) == 1


async def test_the_badge_counts_what_the_rules_tab_lists_on_another_reader_day(
    api_database,
) -> None:
    alice = await member(api_database, "rule-badge-day")
    sims = await _sims(alice)
    await sims.add("Edge", SHIFT + 30)
    rule = await alice.ok("POST", RULES, {"name": "Near", "q": "sim.expiry<+30d"})
    # 30 days out is not less than 30 days out: the tab lists nothing today.
    assert (await alice.ok("GET", f"{RULES}/{rule['id']}/things"))["items"] == []

    # A browser already on tomorrow does not count a Thing the Rules tab does not list.
    tomorrow = await alice.ok("GET", SUMMARY, today=_day(1))
    assert tomorrow["rule_things"] == 0
