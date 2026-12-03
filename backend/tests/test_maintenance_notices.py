"""Maintenance in the bell: at the account's digest time each open entry due
today or overdue becomes a notification in its inbox, once, linking to its
Thing in its own workspace; a device gets only the digest unless the account
asks for more; and one account never sees another's.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from inator_backend_kit.notifications import DAILY_JOB, Channel, DeliveryWorker, Notifier

from app.application.maintenance import digest
from app.application.maintenance.notices import EVENTS
from app.infrastructure import notifications
from app.infrastructure.notifications import TABLES
from db.models import UserPreferences
from tests.test_workspaces_api import joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

# 17 Nov 2026, 07:30 UTC: 09:30 in Kyiv, past the default 09:00.
NOW = datetime(2026, 11, 17, 7, 30, tzinfo=UTC)
INBOX = "/api/notifications"


class Shown:
    delivered, failed = 1, 0


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, user_id, title, body="", **options):
        self.sent.append({"title": title, "body": body, **options})
        return Shown()


def _notifier() -> Notifier:
    return Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.PUSH), preferences_model=UserPreferences
    )


async def _look(database, sender: FakeSender, at: datetime = NOW) -> None:
    notifier = _notifier()
    await digest.DAILY.run(notifier, database.session_factory, now=at)
    await DeliveryWorker(notifier, database.session_factory, sender).run_once(at)


async def _due(person, thing, title, day):
    return await person.ok(
        "POST", f"/api/things/{thing['id']}/maintenance", {"title": title, "scheduled_on": day}
    )


async def test_due_and_overdue_entries_reach_the_inbox_once_without_any_setting(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _due(alice, car, "Tyres", "2026-11-14")
    await _due(alice, car, "Ancient", "2026-10-01")
    await _due(alice, car, "Later", "2026-11-30")
    sender = FakeSender()

    await _look(api_database, sender, NOW.replace(hour=6))
    assert (await alice.ok("GET", f"{INBOX}/unread-count")) == {"unread": 0}
    await _look(api_database, sender)
    await _look(api_database, sender, NOW.replace(hour=12))

    items = (await alice.ok("GET", INBOX))["items"]
    by_title = {item["title"]: item for item in items}
    # A week back at most; the digest is push-only and off: no push, no row.
    assert set(by_title) == {"Oil · Car", "Tyres · Car"}
    assert by_title["Oil · Car"]["body"] == "Due today"
    # The day in the account's date format: Auto without a browser's locale is Named.
    assert by_title["Tyres · Car"]["body"] == "Overdue since 14 Nov 2026"
    url = urlsplit(by_title["Oil · Car"]["url"])
    workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    assert (url.path, parse_qs(url.query)) == (f"/things/{car['id']}", {"workspace": [workspace]})
    assert (await alice.ok("GET", f"{INBOX}/unread-count")) == {"unread": 2}
    assert sender.sent == []


async def test_the_digest_switch_is_the_digests_push_and_entries_can_push_too(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await alice.ok(
        "PUT",
        "/api/account/maintenance-digest",
        {"enabled": True, "send_at": "09:00"},
    )
    prefs = await alice.ok("GET", f"{INBOX}/preferences")
    digest_pref = next(event for event in prefs["events"] if event["key"] == "maintenance.digest")
    assert digest_pref["channels"]["push"] is True
    await alice.ok("PUT", f"{INBOX}/preferences", {"events": {"maintenance.due": {"push": True}}})
    sender = FakeSender()

    await _look(api_database, sender)

    titles = sorted(sent["title"] for sent in sender.sent)
    assert len(titles) == 2 and titles[0].startswith("Maintenance · ") and titles[1] == "Oil · Car"
    # Turning the switch off in Settings → Notifications turns the digest off.
    await alice.ok(
        "PUT", f"{INBOX}/preferences", {"events": {"maintenance.digest": {"push": False}}}
    )
    assert (await alice.ok("GET", "/api/account/maintenance-digest"))["enabled"] is False


async def test_one_account_never_reads_or_marks_anothers_notifications(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _look(api_database, FakeSender())
    [mine] = (await alice.ok("GET", INBOX))["items"]

    assert (await bob.ok("GET", INBOX))["items"] == []
    status, _body, _ = await bob.call("POST", f"{INBOX}/{mine['id']}/read")
    assert status == 404
    assert (await alice.ok("GET", f"{INBOX}/unread-count")) == {"unread": 1}
    status, _body, _ = await alice.call("POST", f"{INBOX}/{mine['id']}/read")
    assert status == 204
    assert (await alice.ok("GET", f"{INBOX}/unread-count")) == {"unread": 0}


async def test_leaving_a_workspace_takes_its_notifications_from_the_leaver_only(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    alice_id = UUID((await alice.ok("GET", "/api/auth/me"))["id"])
    bob_id = UUID((await bob.ok("GET", "/api/auth/me"))["id"])
    notifier = _notifier()
    async with api_database.session_factory() as db, db.begin():
        for person in (alice_id, bob_id):
            await notifier.notify(
                db,
                user_id=person,
                event="maintenance.due",
                title="Oil · Lathe",
                dedupe_key="due:lathe",
                workspace_id=UUID(space),
                now=NOW,
            )
            await notifier.notify(
                db,
                user_id=person,
                event="maintenance.due",
                title="Oil · Car",
                dedupe_key="due:car",
                now=NOW,
            )

    await bob.ok("DELETE", f"/api/workspaces/{space}/members/{bob_id}")

    assert [item["title"] for item in (await bob.ok("GET", INBOX))["items"]] == ["Oil · Car"]
    assert sorted(item["title"] for item in (await alice.ok("GET", INBOX))["items"]) == [
        "Oil · Car",
        "Oil · Lathe",
    ]


class FakeNtfy:
    """The ntfy servers' half: what each account's topic was sent."""

    def __init__(self) -> None:
        self.published: list[dict] = []

    async def send(self, target, title, body="", *, url=None):
        self.published.append(
            {"topic": target.url, "token": target.token, "title": title, "body": body, "url": url}
        )
        return type("Result", (), {"status": "sent", "error": None})()


async def test_ntfy_is_there_for_every_account_with_no_server_setting(api_database) -> None:
    alice = await member(api_database, "alice")
    prefs = await alice.ok("GET", f"{INBOX}/preferences")
    assert prefs["ntfy"] == {"url": None, "token_set": False}
    assert {c["key"]: c["available"] for c in prefs["channels"]}["ntfy"] is True


async def test_an_account_that_sets_its_topic_and_ticks_ntfy_gets_its_due_entries_there(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    saved = await alice.ok(
        "PUT",
        f"{INBOX}/preferences",
        {
            "events": {"maintenance.due": {"ntfy": True}},
            "ntfy": {"url": "https://ntfy.sh/alice-0123456789abcdefghij", "token": "tk_alice"},
        },
    )
    assert saved["ntfy"] == {"url": "https://ntfy.sh/alice-0123456789abcdefghij", "token_set": True}
    assert "tk_alice" not in str(saved)
    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.NTFY), preferences_model=UserPreferences
    )
    ntfy = FakeNtfy()

    await digest.DAILY.run(notifier, api_database.session_factory, now=NOW)
    await DeliveryWorker(notifier, api_database.session_factory, ntfy=ntfy).run_once(NOW)

    [published] = ntfy.published
    assert (published["topic"], published["token"]) == (
        "https://ntfy.sh/alice-0123456789abcdefghij",
        "tk_alice",
    )
    assert (published["title"], published["body"]) == ("Oil · Car", "Due today")
    assert urlsplit(published["url"]).path == f"/things/{car['id']}"


async def test_an_account_without_a_topic_gets_no_ntfy(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await alice.ok("PUT", f"{INBOX}/preferences", {"events": {"maintenance.due": {"ntfy": True}}})
    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.NTFY), preferences_model=UserPreferences
    )
    ntfy = FakeNtfy()

    await digest.DAILY.run(notifier, api_database.session_factory, now=NOW)
    await DeliveryWorker(notifier, api_database.session_factory, ntfy=ntfy).run_once(NOW)

    assert ntfy.published == []


async def test_a_topic_inside_the_servers_network_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    for url in ("https://10.0.0.5/things", "https://169.254.169.254/latest", "http://ntfy.sh/mine"):
        status, body, _ = await alice.call("PUT", f"{INBOX}/preferences", {"ntfy": {"url": url}})
        assert (status, body["detail"]["code"]) == (400, "notification.invalid_ntfy"), url
    assert (await alice.ok("GET", f"{INBOX}/preferences"))["ntfy"]["url"] is None


async def test_an_overdue_day_is_written_in_each_accounts_date_format(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    for person, date_format in ((alice, "dotted"), (bob, "iso")):
        car = await person.thing("Car")
        await _due(person, car, "Tyres", "2026-11-14")
        await person.ok("PATCH", "/api/auth/preferences", {"date_format": date_format})

    await _look(api_database, FakeSender())

    assert [item["body"] for item in (await alice.ok("GET", INBOX))["items"]] == [
        "Overdue since 14.11.2026"
    ]
    assert [item["body"] for item in (await bob.ok("GET", INBOX))["items"]] == [
        "Overdue since 2026-11-14"
    ]


async def test_braces_in_a_things_or_an_entrys_name_are_written_as_they_are(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car {2}")
    await _due(alice, car, "Tyres } {due:date}", "2026-11-14")

    await _look(api_database, FakeSender())

    items = (await alice.ok("GET", INBOX))["items"]
    assert [(item["title"], item["body"]) for item in items] == [
        ("Tyres } {due:date} · Car {2}", "Overdue since 14 Nov 2026")
    ]


async def test_the_server_looks_for_the_days_notices_with_its_other_jobs() -> None:
    # The lifespan starts every one of the installation's periodic jobs.
    assert DAILY_JOB in notifications.installation().periodic_jobs()
