"""A maintenance rule whose search can no longer be read (its class was
deleted) finds nothing, so it says so where a reminder is looked for: it
counts in the Rules badge, and each account is told of it once. A muted one
tells no one.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import MaintenanceRule
from tests.test_maintenance_rule_notices import RULES, FakeSender, _look, _rule_notices, _sims
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def _badge(person: Member) -> tuple[int, int]:
    summary = await person.ok("GET", "/api/maintenance/summary")
    return summary["rule_things"], summary["rules_unreadable"]


async def _broken(alice: Member, **rule) -> dict:
    """A rule whose class is gone."""

    sims = await _sims(alice)
    await sims.add("Soon", 20)
    made = await alice.ok("POST", RULES, {"name": "SIM {expiry}", "q": "sim.expiry<+60d", **rule})
    await alice.ok("DELETE", f"/api/classes/{sims.class_id}", detach="true")
    return made


async def test_a_rule_that_cannot_be_read_is_in_the_badge_until_it_is_mended(
    api_database,
) -> None:
    alice = await member(api_database, "unreadable-badge")
    rule = await _broken(alice)
    assert await _badge(alice) == (0, 1)
    await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"muted": True})
    assert await _badge(alice) == (0, 0)
    await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"muted": False, "q": "name:soon"})
    assert await _badge(alice) == (1, 0)


async def test_a_rule_that_cannot_be_read_is_told_of_once(api_database) -> None:
    alice = await member(api_database, "unreadable-told")
    rule = await _broken(alice)
    sender = FakeSender()
    for day in range(3):
        await _look(api_database, sender, days=day)
    (notice,) = await _rule_notices(alice)
    assert notice["title"] == "SIM {expiry}"
    assert notice["body"] == 'This rule no longer works: There is no class "sim"'
    url = urlsplit(notice["url"])
    assert (url.path, parse_qs(url.query)) == (
        "/maintenance",
        {"view": ["rules"], "rule": [rule["id"]], "workspace": [await personal_id(alice)]},
    )
    # Another search that does not read is another thing to tell.
    async with api_database.session_factory() as db:
        await db.execute(
            update(MaintenanceRule)
            .where(MaintenanceRule.id == UUID(rule["id"]))
            .values(q="sim.expiry<+90d")
        )
        await db.commit()
    await _look(api_database, sender, days=3)
    assert len(await _rule_notices(alice)) == 2


async def test_a_muted_rule_that_cannot_be_read_tells_no_one(api_database) -> None:
    alice = await member(api_database, "unreadable-muted")
    await _broken(alice, muted=True)
    await _look(api_database, FakeSender())
    assert await _rule_notices(alice) == []


async def test_a_rule_with_no_search_left_finds_nothing_and_says_so(api_database) -> None:
    # An upgrade that took a word out of the search language left some empty.
    alice = await member(api_database, "unreadable-empty")
    await alice.thing("Lamp")
    rule = await alice.ok("POST", RULES, {"name": "Old", "q": "name:lamp"})
    async with api_database.session_factory() as db:
        await db.execute(
            update(MaintenanceRule).where(MaintenanceRule.id == UUID(rule["id"])).values(q="")
        )
        await db.commit()
    read = await alice.ok("GET", f"{RULES}/{rule['id']}")
    assert (read["matching"], read["problem"]) == (
        0,
        {"message": "This rule has no search", "start": 0, "end": 0},
    )
    assert (await alice.ok("GET", f"{RULES}/{rule['id']}/things"))["items"] == []
    assert await _badge(alice) == (0, 1)
