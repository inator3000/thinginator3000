"""The digest and the Things the maintenance rules match now.

Each day's digest says how many Things the rules match, the same number as
the Rules badge of the Maintenance view switch (``/maintenance/summary``'s
``rule_things``): a Thing a rule found on an earlier day is still told each
day it matches, and "new" says how many a rule found since the last digest.
A muted rule's Things, and snoozed or ignored ones, are not counted; with
nothing to tell there is no digest; a workspace still gets one a day. Inbox
and push say the same.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest
from inator_backend_kit.notifications import Channel, DeliveryWorker, Notifier

from app.application.maintenance import digest
from app.application.maintenance.notices import EVENTS
from app.infrastructure.notifications import TABLES
from db.models import UserPreferences
from tests.test_maintenance_rule_notices import INBOX, RULES, TODAY, FakeSender, _look, _sims
from tests.test_workspaces_api import personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio

SUMMARY = "/api/maintenance/summary"


def _digests(sender: FakeSender) -> list[dict]:
    return [one for one in sender.sent if one["tag"].startswith("maintenance:")]


async def _inbox_digests(person) -> list[dict]:
    items = (await person.ok("GET", INBOX))["items"]
    return [item for item in items if item["event"] == "maintenance.digest"]


async def _on(person) -> None:
    await person.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "09:00"})


async def test_a_thing_a_rule_still_matches_is_in_each_days_digest(api_database) -> None:
    alice = await member(api_database, "digest-matches-standing")
    await _on(alice)
    sims = await _sims(alice)
    await sims.add("Soon", 20)
    await sims.add("Later", 30)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    workspace = await personal_id(alice)
    sender = FakeSender()

    await _look(api_database, sender)
    [first] = _digests(sender)
    assert first["body"] == "2 matching rules (2 new)"
    # Only rule matches: the link opens the Rules view.
    url = urlsplit(first["url"])
    assert (url.path, parse_qs(url.query)) == (
        "/maintenance",
        {"view": ["rules"], "workspace": [workspace]},
    )

    # The next day nothing is new, and the digest still tells what matches.
    await _look(api_database, sender, days=1)
    last = _digests(sender)[-1]
    assert last["body"] == "2 matching rules"
    # The inbox says what the push says.
    assert sorted((one["title"], one["body"]) for one in await _inbox_digests(alice)) == sorted(
        (one["title"], one["body"]) for one in _digests(sender)
    )

    # One matching Thing left: said in the singular.
    await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"q": "sim.expiry<+25d"})
    await _look(api_database, sender, days=2)
    assert _digests(sender)[-1]["body"] == "1 matching a rule"


async def test_one_digest_a_day_however_often_it_looks(api_database) -> None:
    alice = await member(api_database, "digest-matches-once")
    await _on(alice)
    sims = await _sims(alice)
    await sims.add("Soon", 20)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()

    for days in (0, 0, 1, 1):
        await _look(api_database, sender, days=days)
    assert [one["body"] for one in _digests(sender)] == [
        "1 matching a rule (1 new)",
        "1 matching a rule",
    ]


async def test_muted_rules_snoozed_and_ignored_things_alone_send_no_digest(api_database) -> None:
    alice = await member(api_database, "digest-matches-quiet")
    await _on(alice)
    sims = await _sims(alice)
    snoozed = await sims.add("Snoozed", 10)
    ignored = await sims.add("Ignored", 20)
    await sims.add("Far", 300)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    await alice.ok("POST", RULES, {"name": "Muted", "q": "sim.expiry<+400d", "muted": True})
    until = (TODAY + timedelta(days=30)).isoformat()
    await alice.ok(
        "PUT",
        f"{RULES}/{rule['id']}/things/{snoozed['id']}",
        {"snoozed_until": until, "ignored": False},
    )
    await alice.ok(
        "PUT",
        f"{RULES}/{rule['id']}/things/{ignored['id']}",
        {"snoozed_until": None, "ignored": True},
    )
    sender = FakeSender()

    await _look(api_database, sender)
    await _look(api_database, sender, days=1)
    assert sender.sent == []
    assert await _inbox_digests(alice) == []


async def test_the_digest_counts_what_the_rules_badge_counts(api_database) -> None:
    """On today's real clock, so the badge and the digest read the same day."""

    alice = await member(api_database, "digest-matches-badge")
    # Sent whenever it looks today: the digest's day is the account's (Kyiv) one.
    await alice.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "00:00"})
    instant = datetime.now(UTC)
    day: date = instant.astimezone(ZoneInfo("Europe/Kyiv")).date()
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "SIM", "fields": [{"name": "Expiry", "type": "date"}]}
    )

    async def sim(name: str, days: int) -> dict:
        value = (day + timedelta(days=days)).isoformat()
        return await alice.thing(
            name,
            class_ids=[cls["id"]],
            field_values=[{"field_id": cls["fields"][0]["id"], "value": value}],
        )

    await sim("Both rules", 20)
    await sim("Far only", 40)
    hidden = await sim("Snoozed and ignored", 10)
    late = await sim("Overdue entry", 15)
    await sim("Muted only", 300)
    near = await alice.ok("POST", RULES, {"name": "Near", "q": "sim.expiry<+30d"})
    far = await alice.ok("POST", RULES, {"name": "Far", "q": "sim.expiry<+60d"})
    await alice.ok("POST", RULES, {"name": "Muted", "q": "sim.expiry<+400d", "muted": True})
    await alice.ok(
        "PUT",
        f"{RULES}/{near['id']}/things/{hidden['id']}",
        {"snoozed_until": (day + timedelta(days=5)).isoformat(), "ignored": False},
    )
    await alice.ok(
        "PUT",
        f"{RULES}/{far['id']}/things/{hidden['id']}",
        {"snoozed_until": None, "ignored": True},
    )
    await alice.ok(
        "POST",
        f"/api/things/{late['id']}/maintenance",
        {"title": "Renew", "scheduled_on": (day - timedelta(days=1)).isoformat()},
    )

    summary = await alice.ok("GET", SUMMARY, today=day.isoformat())
    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.PUSH), preferences_model=UserPreferences
    )
    sender = FakeSender()
    await digest.run_digest(api_database.session_factory, notifier, now=lambda: instant)
    await DeliveryWorker(notifier, api_database.session_factory, sender).run_once(instant)

    # Both rules' Thing once, the Far one; not the snoozed-and-ignored, the
    # overdue one (in "overdue" already) or the muted rule's.
    assert (summary["overdue"], summary["rule_things"]) == (1, 2)
    [sent] = _digests(sender)
    assert sent["body"] == f"1 overdue, {summary['rule_things']} matching rules (2 new)"
    [inbox] = await _inbox_digests(alice)
    assert inbox["body"] == sent["body"]
