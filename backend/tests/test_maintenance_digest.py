"""The daily maintenance digest: an account's own setting (off by default,
09:00) on its Preferences zone (the chosen one, else the zone its browser
reported, else Kyiv; the digest has no zone of its own), and the job that sends each workspace's digest once a day
at that time, only with something due. Its link names the workspace, so a
click opens that workspace's maintenance whichever one the tab is in.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from inator_backend_kit.notifications import Channel, DeliveryWorker, Notifier
from sqlalchemy import update

from app.application.maintenance import digest
from app.application.maintenance.notices import EVENTS
from app.infrastructure.notifications import TABLES
from db.models import User, UserPreferences
from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio

PATH = "/api/account/maintenance-digest"
# 17 Nov 2026, 07:30 UTC: 09:30 in Kyiv (UTC+2), 02:30 in New York.
NOW = datetime(2026, 11, 17, 7, 30, tzinfo=UTC)


def _link(sent: dict) -> tuple[str, dict[str, list[str]]]:
    url = urlsplit(sent["url"])
    return url.path, parse_qs(url.query)


class Shown:
    delivered, failed = 1, 0


class FakeSender:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send(self, user_id, title, body="", **options):
        self.sent.append({"user_id": str(user_id), "title": title, "body": body, **options})
        return Shown()


async def run_digest(session_factory, sender, now):
    """The day's notices are stored, then the outbox worker pushes them, as
    the server's two jobs do."""

    notifier = Notifier(
        EVENTS, TABLES, available=(Channel.INBOX, Channel.PUSH), preferences_model=UserPreferences
    )
    made = await digest.DAILY.run(notifier, session_factory, now=now())
    await DeliveryWorker(notifier, session_factory, sender).run_once(now())
    return made


async def _due(person, thing, title, day, **fields):
    return await person.ok(
        "POST",
        f"/api/things/{thing['id']}/maintenance",
        {"title": title, "scheduled_on": day, **fields},
    )


async def _on(person, **fields):
    body = {"enabled": True, "send_at": "09:00", **fields}
    return await person.ok("PUT", PATH, body)


async def _prefer(person, **fields):
    """Settings → Preferences (backend-kit's ``PATCH /auth/preferences``)."""

    return await person.ok("PATCH", "/api/auth/preferences", fields)


async def test_the_digest_is_off_until_the_account_turns_it_on(api_database) -> None:
    alice = await member(api_database, "alice")

    assert await alice.ok("GET", PATH) == {
        "enabled": False,
        "send_at": "09:00:00",
        "time_zone": "Europe/Kyiv",
        "push_available": True,
    }
    saved = await _on(alice, send_at="07:15")
    assert (saved["enabled"], saved["send_at"]) == (True, "07:15:00")
    assert (await alice.ok("GET", PATH))["send_at"] == "07:15:00"
    for wrong in ({"send_at": "25:00"}, {"time_zone": "America/New_York"}):
        status, _body, _ = await alice.call(
            "PUT", PATH, {"enabled": True, "send_at": "09:00", **wrong}
        )
        assert status == 422, wrong


async def test_the_zone_it_names_is_the_accounts_preferences_zone(api_database) -> None:
    alice = await member(api_database, "alice")
    await _on(alice)

    # Auto with a browser that reported its zone: that zone.
    await _prefer(alice, detected_time_zone="Asia/Tokyo")
    assert (await alice.ok("GET", PATH))["time_zone"] == "Asia/Tokyo"
    # A zone chosen in Preferences: that one, whatever the browser says.
    await _prefer(alice, time_zone="America/New_York")
    assert (await alice.ok("GET", PATH))["time_zone"] == "America/New_York"
    # A later time change keeps it: the digest writes no zone of its own.
    assert (await _on(alice, send_at="10:00"))["time_zone"] == "America/New_York"


async def test_cleared_quiet_hours_no_longer_name_the_zone(api_database) -> None:
    """Without a Preferences zone, the quiet hours' zone counts only while a
    window is set; both routes name the zone the notices come on."""

    alice = await member(api_database, "alice")
    await _on(alice)

    async def zones() -> tuple[str, str]:
        legacy = (await alice.ok("GET", PATH))["time_zone"]
        daily = (await alice.ok("GET", "/api/notifications/preferences"))["daily"]
        return legacy, daily["time_zone"]

    quiet = {"from": "22:00", "to": "07:00", "time_zone": "America/New_York"}
    await alice.ok("PUT", "/api/notifications/preferences", {"quiet_hours": quiet})
    assert await zones() == ("America/New_York", "America/New_York")

    cleared = {"from": None, "to": None, "time_zone": "America/New_York"}
    await alice.ok("PUT", "/api/notifications/preferences", {"quiet_hours": cleared})
    assert await zones() == ("Europe/Kyiv", "Europe/Kyiv")


async def test_each_account_has_its_own_setting(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await _on(alice)

    assert (await bob.ok("GET", PATH))["enabled"] is False


async def test_sends_each_workspaces_digest_once_a_day_at_its_time(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Tyres", "2026-11-10")
    await _due(alice, car, "Oil", "2026-11-17")
    await _due(alice, car, "Later", "2026-11-30")
    await _on(alice)
    sender = FakeSender()

    early = await run_digest(api_database.session_factory, sender, now=lambda: NOW.replace(hour=6))
    first = await run_digest(api_database.session_factory, sender, now=lambda: NOW)
    again = await run_digest(api_database.session_factory, sender, now=lambda: NOW.replace(hour=12))

    # 08:00 in Kyiv is before 09:00; 09:30 sends; later that day sends nothing more.
    assert (early, first, again) == (0, 1, 0)
    [sent] = sender.sent
    workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    assert sent["body"] == "1 overdue, 1 due today"
    assert sent["tag"] == f"maintenance:{workspace}"
    assert _link(sent) == ("/maintenance", {"due": ["overdue"], "workspace": [workspace]})
    # The next day it comes again.
    tomorrow = await run_digest(
        api_database.session_factory, sender, now=lambda: NOW.replace(day=18)
    )
    assert tomorrow == 1 and sender.sent[-1]["body"] == "2 overdue"


async def test_the_time_is_on_the_zone_chosen_in_preferences(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _on(alice)
    await _prefer(alice, time_zone="America/New_York", detected_time_zone="Europe/Kyiv")
    sender = FakeSender()

    # 12:30 UTC is 07:30 in New York: not yet, though 09:00 has passed in UTC and in Kyiv;
    # 14:30 UTC is 09:30 there.
    assert (
        await run_digest(api_database.session_factory, sender, now=lambda: NOW.replace(hour=12))
        == 0
    )
    assert (
        await run_digest(api_database.session_factory, sender, now=lambda: NOW.replace(hour=14))
        == 1
    )
    assert sender.sent[0]["body"] == "1 due today"


async def test_on_auto_the_time_is_on_the_zone_the_browser_reported(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _on(alice)
    await _prefer(alice, detected_time_zone="America/New_York")
    sender = FakeSender()

    # 09:30 in Kyiv, 02:30 in New York: not yet. 14:30 UTC is 09:30 there.
    assert await run_digest(api_database.session_factory, sender, now=lambda: NOW) == 0
    assert (
        await run_digest(api_database.session_factory, sender, now=lambda: NOW.replace(hour=14))
        == 1
    )


async def test_a_time_in_the_days_last_minutes_is_sent_after_midnight(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _on(alice, send_at="23:58")
    sender = FakeSender()

    async def look(day: int, hour: int, minute: int) -> int:
        # Kyiv is UTC+2 in November.
        at = datetime(2026, 11, day, hour, minute, tzinfo=UTC)
        return await run_digest(api_database.session_factory, sender, now=lambda: at)

    # Looks five minutes apart: 23:56 is early, the next one is past midnight.
    sent = (
        await look(17, 21, 56),
        await look(17, 22, 1),
        await look(17, 22, 6),
        await look(18, 21, 54),
        await look(18, 21, 59),
    )

    # The 17th's digest comes with the first look after its time, once; the
    # 18th's comes at its own time.
    assert sent == (0, 1, 0, 0, 1)
    assert [s["body"] for s in sender.sent] == ["1 overdue", "1 overdue"]


async def test_a_day_whose_time_is_long_past_is_not_sent_the_next_day(api_database) -> None:
    alice = await member(api_database, "alice")
    car = await alice.thing("Car")
    await _due(alice, car, "Oil", "2026-11-17")
    await _on(alice, send_at="23:30")
    sender = FakeSender()

    # Nothing looked on the 17th after 23:30 in Kyiv (the server was down):
    # five minutes past midnight does not send that day's digest.
    after_midnight = datetime(2026, 11, 17, 22, 5, tzinfo=UTC)
    assert await run_digest(api_database.session_factory, sender, now=lambda: after_midnight) == 0


async def test_nothing_due_off_done_skipped_or_gone_sends_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    car = await alice.thing("Car")
    sold = await alice.thing("Old bike")
    done = await _due(alice, car, "Done", "2026-11-10")
    await alice.ok(
        "POST", f"/api/things/{car['id']}/maintenance/{done['id']}/done", {"done_on": "2026-11-11"}
    )
    skipped = await _due(alice, car, "Skip", "2026-11-10", repeat={"every": 1, "unit": "year"})
    await alice.ok(
        "POST", f"/api/things/{car['id']}/maintenance/{skipped['id']}/skip", {"on": "2026-11-11"}
    )
    await _due(alice, sold, "Chain", "2026-11-10")
    await alice.ok("PATCH", f"/api/things/{sold['id']}", {"status": "gone"})
    await _on(alice)
    # Bob has something due and turned the digest on, then off again.
    van = await bob.thing("Van")
    await _due(bob, van, "Wash", "2026-11-10")
    await _on(bob)
    await _on(bob, enabled=False)
    # Carol has something due and the digest on, but an admin disabled her account.
    carol = await member(api_database, "carol")
    bike = await carol.thing("Bike")
    await _due(carol, bike, "Chain", "2026-11-10")
    await _on(carol)
    carol_id = UUID((await carol.ok("GET", "/api/auth/me"))["id"])
    async with api_database.session_factory() as db:
        await db.execute(update(User).where(User.id == carol_id).values(disabled_at=NOW))
        await db.commit()
    sender = FakeSender()

    assert await run_digest(api_database.session_factory, sender, now=lambda: NOW) == 0
    assert sender.sent == []


async def test_a_member_gets_one_digest_per_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    shared = await alice.ok("POST", "/api/workspaces", {"name": "Cottage"})
    await joined(alice, bob, shared["id"])
    status, boiler, _ = await call_in(
        alice, shared["id"], "POST", "/api/things", {"name": "Boiler"}
    )
    assert status == 201, boiler
    status, _entry, _ = await call_in(
        alice,
        shared["id"],
        "POST",
        f"/api/things/{boiler['id']}/maintenance",
        {"title": "Service", "scheduled_on": "2026-11-01"},
    )
    assert status == 201
    home = await personal_id(bob)
    _status, bike, _ = await call_in(bob, home, "POST", "/api/things", {"name": "Bike"})
    await call_in(
        bob,
        home,
        "POST",
        f"/api/things/{bike['id']}/maintenance",
        {"title": "Chain", "scheduled_on": "2026-11-17"},
    )
    await _on(bob)
    sender = FakeSender()

    assert await run_digest(api_database.session_factory, sender, now=lambda: NOW) == 2
    by_body = {sent["body"]: sent for sent in sender.sent}
    assert set(by_body) == {"1 overdue", "1 due today"}
    assert by_body["1 overdue"]["title"] == "Maintenance · Cottage"
    assert by_body["1 overdue"]["tag"] == f"maintenance:{shared['id']}"
    # Each opens its own workspace's maintenance, not the one the tab is in.
    assert _link(by_body["1 overdue"]) == (
        "/maintenance",
        {"due": ["overdue"], "workspace": [shared["id"]]},
    )
    assert _link(by_body["1 due today"]) == ("/maintenance", {"due": ["7"], "workspace": [home]})
    me = (await bob.ok("GET", "/api/auth/me"))["id"]
    assert {sent["user_id"] for sent in sender.sent} == {me}
