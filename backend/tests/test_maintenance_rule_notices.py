"""Maintenance rules in the bell and the digest: at the account's digest
time a Thing a rule newly finds is told of once (one notification per rule),
not again each day; a Thing that stops matching (snoozed, ignored, its date
edited) and comes back is told of again. The digest counts the rules'
overdue and due-today Things with the entries, and says how many Things the
rules match and how many of those are new.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from inator_backend_kit.notifications import Channel, DeliveryWorker, Notifier

from app.application.maintenance import digest
from app.application.maintenance.notices import EVENTS
from app.infrastructure.notifications import TABLES
from db.models import UserPreferences
from tests.test_workspaces_api import joined, personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

# 17 Nov 2026, 07:30 UTC: 09:30 in Kyiv, past the default 09:00.
NOW = datetime(2026, 11, 17, 7, 30, tzinfo=UTC)
TODAY = date(2026, 11, 17)
INBOX = "/api/notifications"
RULES = "/api/maintenance/rules"


class Shown:
    delivered, failed = 1, 0


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, user_id, title, body="", **options):
        self.sent.append({"title": title, "body": body, **options})
        return Shown()


async def _look(database, sender: FakeSender, days: int = 0) -> None:
    at = NOW + timedelta(days=days)
    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.PUSH), preferences_model=UserPreferences
    )
    await digest.DAILY.run(notifier, database.session_factory, now=at)
    await DeliveryWorker(notifier, database.session_factory, sender).run_once(at)


async def _rule_notices(person: Member) -> list[dict]:
    items = (await person.ok("GET", INBOX))["items"]
    return [item for item in items if item["event"] == "maintenance.rule"]


class Sims:
    def __init__(self, alice: Member, class_id: str, field_id: str) -> None:
        self.alice, self.class_id, self.field_id = alice, class_id, field_id

    async def add(self, name: str, days: int) -> dict:
        day = (TODAY + timedelta(days=days)).isoformat()
        return await self.alice.thing(
            name,
            class_ids=[self.class_id],
            field_values=[{"field_id": self.field_id, "value": day}],
        )

    async def expire(self, thing: dict, days: int) -> None:
        day = (TODAY + timedelta(days=days)).isoformat()
        await self.alice.ok(
            "PUT",
            f"/api/things/{thing['id']}/fields",
            {"values": [{"field_id": self.field_id, "value": day}]},
        )


async def _sims(alice: Member) -> Sims:
    cls = await alice.ok(
        "POST", "/api/classes", {"name": "SIM", "fields": [{"name": "Expiry", "type": "date"}]}
    )
    return Sims(alice, cls["id"], cls["fields"][0]["id"])


async def test_a_thing_a_rule_newly_finds_is_told_of_once(api_database) -> None:
    alice = await member(api_database, "rule-notice-once")
    sims = await _sims(alice)
    soon = await sims.add("SIM 1", 20)
    await sims.add("Later", 300)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()

    await _look(api_database, sender)
    [told] = await _rule_notices(alice)
    assert told["title"] == "SIM expiry · SIM 1"
    assert told["body"] == "Due 7 Dec 2026"
    workspace = await personal_id(alice)
    url = urlsplit(told["url"])
    assert (url.path, parse_qs(url.query)) == (f"/things/{soon['id']}", {"workspace": [workspace]})

    # The next days it still matches: nothing new.
    await _look(api_database, sender, days=1)
    await _look(api_database, sender, days=2)
    assert len(await _rule_notices(alice)) == 1
    assert rule["id"]


async def test_several_new_things_are_one_notification_naming_them(api_database) -> None:
    alice = await member(api_database, "rule-notice-several")
    sims = await _sims(alice)
    for n in range(1, 6):
        await sims.add(f"SIM {n}", n)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})

    await _look(api_database, FakeSender())
    [told] = await _rule_notices(alice)
    assert told["title"] == "SIM expiry"
    assert told["body"] == "5 things now match: SIM 1, SIM 2, SIM 3 and 2 more"
    url = urlsplit(told["url"])
    workspace = await personal_id(alice)
    assert (url.path, parse_qs(url.query)) == (
        "/maintenance",
        {"view": ["rules"], "rule": [rule["id"]], "workspace": [workspace]},
    )


async def test_a_snoozed_thing_is_told_of_again_once_its_snooze_ends(api_database) -> None:
    alice = await member(api_database, "rule-notice-snooze")
    sims = await _sims(alice)
    soon = await sims.add("SIM 1", 20)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()
    await _look(api_database, sender)
    assert len(await _rule_notices(alice)) == 1

    until = (TODAY + timedelta(days=3)).isoformat()
    await alice.ok("PUT", f"{RULES}/{rule['id']}/things/{soon['id']}", {"snoozed_until": until})
    await _look(api_database, sender, days=1)
    await _look(api_database, sender, days=2)
    assert len(await _rule_notices(alice)) == 1
    # Its day: back, and told of again.
    await _look(api_database, sender, days=3)
    assert len(await _rule_notices(alice)) == 2


async def test_an_ignored_thing_is_not_told_of_until_undone(api_database) -> None:
    alice = await member(api_database, "rule-notice-ignore")
    sims = await _sims(alice)
    soon = await sims.add("SIM 1", 20)
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    path = f"{RULES}/{rule['id']}/things/{soon['id']}"
    await alice.ok("PUT", path, {"ignored": True})
    sender = FakeSender()

    await _look(api_database, sender)
    await _look(api_database, sender, days=1)
    assert await _rule_notices(alice) == []
    await alice.ok("PUT", path, {"ignored": False})
    await _look(api_database, sender, days=2)
    assert len(await _rule_notices(alice)) == 1


async def test_a_thing_that_stops_matching_and_comes_back_is_told_of_again(api_database) -> None:
    alice = await member(api_database, "rule-notice-edit")
    sims = await _sims(alice)
    soon = await sims.add("SIM 1", 20)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()
    await _look(api_database, sender)

    # Renewed: a year on, no longer found.
    await sims.expire(soon, 365)
    await _look(api_database, sender, days=1)
    assert len(await _rule_notices(alice)) == 1
    # The renewal was a mistake: found again, told of again.
    await sims.expire(soon, 10)
    await _look(api_database, sender, days=2)
    assert len(await _rule_notices(alice)) == 2


async def test_the_digest_counts_the_rules_things_and_the_new_ones(api_database) -> None:
    alice = await member(api_database, "rule-notice-digest")
    await alice.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "09:00"})
    sims = await _sims(alice)
    await sims.add("Expired", -2)
    await sims.add("Today", 0)
    await sims.add("Soon", 20)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()

    await _look(api_database, sender)
    [digest_sent] = [one for one in sender.sent if one["tag"].startswith("maintenance:")]
    assert digest_sent["body"] == "1 overdue, 1 due today, 3 matching rules (3 new)"
    url = urlsplit(digest_sent["url"])
    workspace = await personal_id(alice)
    assert (url.path, parse_qs(url.query)) == (
        "/maintenance",
        {"view": ["rules"], "workspace": [workspace]},
    )
    # The next day: what is overdue, and what the rules still match, nothing new.
    await _look(api_database, sender, days=1)
    last = [one for one in sender.sent if one["tag"].startswith("maintenance:")][-1]
    assert last["body"] == "2 overdue, 3 matching rules"


async def test_the_digest_counts_a_thing_two_rules_find_once(api_database) -> None:
    alice = await member(api_database, "rule-notice-two")
    await alice.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "09:00"})
    sims = await _sims(alice)
    await sims.add("Expired", -2)
    await sims.add("Today", 0)
    for name, q in (("Soon", "sim.expiry<+60d"), ("Now", "class:SIM sim.expiry<+7d")):
        await alice.ok("POST", RULES, {"name": name, "q": q})
    sender = FakeSender()
    await _look(api_database, sender)
    [digest_sent] = [one for one in sender.sent if one["tag"].startswith("maintenance:")]
    assert digest_sent["body"] == "1 overdue, 1 due today, 2 matching rules (2 new)"


async def test_a_rule_finding_nothing_sends_no_digest(api_database) -> None:
    alice = await member(api_database, "rule-notice-quiet")
    await alice.ok("PUT", "/api/account/maintenance-digest", {"enabled": True, "send_at": "09:00"})
    sims = await _sims(alice)
    await sims.add("Later", 300)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()

    await _look(api_database, sender)
    assert sender.sent == [] and await _rule_notices(alice) == []


async def test_each_member_is_told_on_their_own(api_database) -> None:
    alice = await member(api_database, "rule-notice-alice")
    bob = await member(api_database, "rule-notice-bob")
    workspace = await personal_id(alice)
    await joined(alice, bob, workspace)
    sims = await _sims(alice)
    await sims.add("SIM 1", 20)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    sender = FakeSender()

    await _look(api_database, sender)
    assert len(await _rule_notices(alice)) == 1
    assert len(await _rule_notices(bob)) == 1
    # Another account in another workspace hears nothing of it.
    eve = await member(api_database, "rule-notice-eve")
    await _look(api_database, sender, days=1)
    assert await _rule_notices(eve) == []
