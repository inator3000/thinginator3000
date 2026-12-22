"""Scan several, kept on the server: the Things a member gathers on the Scan
page, per account and workspace.

The list is there again after a reload and on the member's other devices
(a phone scanning, a computer acting on what it scans), newest first, each
Thing once. Remove takes one out, the bar's action takes out the Things it
acted on, Clear ends it, and one left alone for 24 hours is over. Another
member, or the same account in another workspace, has a list of its own;
a Thing of another workspace cannot join it.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import make_url, select

from db.models import ScanSessionItem, WorkspaceMembership
from tests.app_http import app_request
from tests.databases import database_bundle
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

SESSION = "/api/scan-session"


def _names(session: dict) -> list[str]:
    return [item["thing"]["name"] for item in session["items"]]


async def _add(who: Member, thing: dict) -> dict:
    return await who.ok("POST", f"{SESSION}/items", {"thing_id": thing["id"]})


def _device(who: Member) -> Member:
    """The same account signed in on another device (its own client)."""

    return Member(token=who.token, host=f"{who.host}-pc")


class Clock:
    """The time the session's idle limit is measured by, moved by the test."""

    def __init__(self) -> None:
        self.at = datetime(2026, 11, 25, 9, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.at


@pytest.fixture
def clock(monkeypatch) -> Clock:
    now = Clock()
    monkeypatch.setattr("app.application.scan_session.now", now)
    return now


async def test_what_is_scanned_is_there_after_a_reload_newest_first(api_database) -> None:
    alice = await member(api_database, "scanreload")
    shelf = await alice.thing("Shelf")
    box = await alice.thing("Box", parent_id=shelf["id"])
    lamp = await alice.thing("Lamp")

    empty = await alice.ok("GET", SESSION)
    assert empty["items"] == [] and empty["expires_at"] is None

    added = await _add(alice, box)
    assert added["added"] is True
    assert _names(added["session"]) == ["Box"]
    await _add(alice, lamp)

    # A reload reads it again, as the Things list shows each Thing.
    session = await alice.ok("GET", SESSION)
    assert _names(session) == ["Lamp", "Box"]
    first = session["items"][1]["thing"]
    assert first["id"] == box["id"]
    assert [step["name"] for step in first["path"]] == ["Shelf"]
    assert session["expires_at"] is not None


async def test_a_thing_scanned_again_is_in_it_once(api_database) -> None:
    alice = await member(api_database, "scantwice")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    await _add(alice, box)
    await _add(alice, lamp)

    again = await _add(alice, box)
    assert again["added"] is False
    # It keeps its place: scanning it again does not bring it first.
    assert _names(again["session"]) == ["Lamp", "Box"]
    assert _names(await alice.ok("GET", SESSION)) == ["Lamp", "Box"]


async def test_another_device_of_the_account_sees_and_adds_to_the_same_list(
    api_database,
) -> None:
    alice = await member(api_database, "scandevices")
    phone, pc = alice, _device(alice)
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")

    await _add(phone, box)
    assert _names(await pc.ok("GET", SESSION)) == ["Box"]
    await _add(pc, lamp)
    # The same Thing from the other device is still there once.
    assert (await _add(phone, lamp))["added"] is False
    assert _names(await phone.ok("GET", SESSION)) == ["Lamp", "Box"]


async def test_remove_takes_one_out_and_one_not_in_it_is_not_found(api_database) -> None:
    alice = await member(api_database, "scanremove")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    await _add(alice, box)
    await _add(alice, lamp)

    after = await alice.ok("DELETE", f"{SESSION}/items/{box['id']}")
    assert _names(after) == ["Lamp"]
    assert _names(await alice.ok("GET", SESSION)) == ["Lamp"]

    status, body, _ = await alice.call("DELETE", f"{SESSION}/items/{box['id']}")
    assert status == 404, body
    assert body["detail"]["code"] == "scan.item_not_found"


async def test_clear_ends_it_and_the_next_scan_starts_a_new_one(api_database) -> None:
    alice = await member(api_database, "scanclear")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    await _add(alice, box)

    status, _body, _ = await alice.call("DELETE", SESSION)
    assert status == 204
    cleared = await alice.ok("GET", SESSION)
    assert cleared["items"] == [] and cleared["expires_at"] is None
    # Clearing nothing is no failure.
    status, _body, _ = await alice.call("DELETE", SESSION)
    assert status == 204

    await _add(alice, lamp)
    assert _names(await alice.ok("GET", SESSION)) == ["Lamp"]


async def test_an_action_done_takes_out_what_it_acted_on_and_all_done_ends_it(
    api_database,
) -> None:
    alice = await member(api_database, "scanacted")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    cable = await alice.thing("Cable")
    for thing in (box, lamp, cable):
        await _add(alice, thing)

    # Moved: the box and the lamp; the cable failed (or was scanned on the
    # phone meanwhile) and stays. An id the list does not hold is no matter.
    after = await alice.ok(
        "POST", f"{SESSION}/items:remove", {"thing_ids": [box["id"], lamp["id"], str(uuid4())]}
    )
    assert _names(after) == ["Cable"]

    done = await alice.ok("POST", f"{SESSION}/items:remove", {"thing_ids": [cable["id"]]})
    assert done["items"] == [] and done["expires_at"] is None
    assert (await alice.ok("GET", SESSION))["items"] == []


async def test_a_list_left_alone_for_24_hours_is_over(api_database, clock: Clock) -> None:
    alice = await member(api_database, "scanidle")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    cable = await alice.thing("Cable")
    await _add(alice, box)

    # Each change keeps it another 24 hours from then.
    clock.at += timedelta(hours=20)
    await _add(alice, lamp)
    clock.at += timedelta(hours=20)
    session = await alice.ok("GET", SESSION)
    assert _names(session) == ["Lamp", "Box"]
    assert datetime.fromisoformat(session["expires_at"]) == clock.at + timedelta(hours=4)
    # Reading it does not keep it.
    clock.at += timedelta(hours=4, seconds=1)
    over = await alice.ok("GET", SESSION)
    assert over["items"] == [] and over["expires_at"] is None

    # The next scan starts a new one: what the old one held does not come back.
    await _add(alice, cable)
    assert _names(await alice.ok("GET", SESSION)) == ["Cable"]
    assert (await _add(alice, box))["added"] is True
    assert _names(await alice.ok("GET", SESSION)) == ["Box", "Cable"]


async def test_a_thing_deleted_leaves_it(api_database) -> None:
    alice = await member(api_database, "scandeleted")
    box = await alice.thing("Box")
    lamp = await alice.thing("Lamp")
    await _add(alice, box)
    await _add(alice, lamp)

    await alice.ok("DELETE", f"/api/things/{box['id']}")
    assert _names(await alice.ok("GET", SESSION)) == ["Lamp"]


async def test_a_thing_not_in_the_workspace_cannot_join(api_database) -> None:
    alice = await member(api_database, "scanforeign")
    bob = await member(api_database, "scanforeignb")
    bobs = await bob.thing("Bob's lamp")
    await _add(bob, bobs)

    for thing_id in (bobs["id"], str(uuid4())):
        status, body, _ = await alice.call("POST", f"{SESSION}/items", {"thing_id": thing_id})
        assert status == 404, body
        assert body["detail"]["code"] == "thing.not_found"
    assert (await alice.ok("GET", SESSION))["items"] == []

    # Neither B's id removes anything of B's list, nor does A's list show it.
    status, _body, _ = await alice.call("DELETE", f"{SESSION}/items/{bobs['id']}")
    assert status == 404
    await alice.ok("POST", f"{SESSION}/items:remove", {"thing_ids": [bobs["id"]]})
    status, _body, _ = await alice.call("DELETE", SESSION)
    assert status == 204
    assert _names(await bob.ok("GET", SESSION)) == ["Bob's lamp"]


async def test_each_workspace_and_each_member_has_a_list_of_its_own(api_database) -> None:
    alice = await member(api_database, "scanspaces")
    carol = await member(api_database, "scanspacesc")
    home_box = await alice.thing("Home box")
    home = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    me = await carol.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workshop), user_id=UUID(me["id"]), role="viewer")
        )
        await db.commit()

    async def call(who: Member, where: str, method: str, path: str, payload: dict | None = None):
        status, body, _ = await app_request(
            method,
            path,
            payload=payload,
            headers={"authorization": f"Bearer {who.token}", "x-workspace-id": where},
            client_host=who.host,
        )
        assert status < 300 or status == 404, (method, path, status, body)
        return status, body

    _status, drill = await call(alice, workshop, "POST", "/api/things", {"name": "Drill"})
    await call(alice, home, "POST", f"{SESSION}/items", {"thing_id": home_box["id"]})
    await call(alice, workshop, "POST", f"{SESSION}/items", {"thing_id": drill["id"]})

    # The same account: one list in each workspace.
    _status, here = await call(alice, home, "GET", SESSION)
    assert _names(here) == ["Home box"]
    _status, there = await call(alice, workshop, "GET", SESSION)
    assert _names(there) == ["Drill"]
    # The Home box is not the Workshop's.
    status, _body = await call(
        alice, workshop, "POST", f"{SESSION}/items", {"thing_id": home_box["id"]}
    )
    assert status == 404

    # Another member of the Workshop (a viewer gathers too) has their own.
    _status, carols = await call(carol, workshop, "GET", SESSION)
    assert carols["items"] == []
    _status, added = await call(
        carol, workshop, "POST", f"{SESSION}/items", {"thing_id": drill["id"]}
    )
    assert _names(added["session"]) == ["Drill"]
    await call(carol, workshop, "DELETE", SESSION)
    _status, still = await call(alice, workshop, "GET", SESSION)
    assert _names(still) == ["Drill"]


async def test_a_list_holds_at_most_200_things(api_database) -> None:
    alice = await member(api_database, "scanlimit")
    things = [await alice.thing(f"Thing {number}") for number in range(201)]
    for thing in things[:200]:
        await _add(alice, thing)

    status, body, _ = await alice.call("POST", f"{SESSION}/items", {"thing_id": things[200]["id"]})
    assert status == 409, body
    assert body["detail"]["code"] == "scan.item_limit"
    # One in it already is still no failure.
    assert (await _add(alice, things[0]))["added"] is False
    assert len((await alice.ok("GET", SESSION))["items"]) == 200


async def test_two_devices_scanning_at_once_lose_nothing_and_repeat_nothing(
    postgres_schema_database: str,
) -> None:
    # PostgreSQL only: SQLite runs no concurrent writers in production. The
    # phone and the computer add side by side, some Things on both, to a
    # session that is already going: each Thing once, each at a place of its
    # own in the newest-first order (no two at the same position).
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "scanrace")
        phone, pc = alice, _device(alice)
        await _add(phone, await alice.thing("Seed"))
        expected = ["Seed"]
        for round_number in range(5):
            things = [await alice.thing(f"R{round_number}-{n}") for n in range(6)]
            answers = await asyncio.gather(
                *(
                    who.call("POST", f"{SESSION}/items", {"thing_id": thing["id"]})
                    for thing in things
                    for who in (phone, pc)
                )
            )
            assert all(status == 200 for status, _body, _ in answers), answers
            # Each Thing added once, by one of the two.
            added = [body["added"] for _status, body, _ in answers]
            assert added.count(True) == len(things), added
            expected += [thing["name"] for thing in things]
            session = await pc.ok("GET", SESSION)
            assert sorted(_names(session)) == sorted(expected)
            async with database.session_factory() as db:
                positions = (await db.execute(select(ScanSessionItem.position))).scalars().all()
            assert len(positions) == len(expected)
            assert len(set(positions)) == len(positions), sorted(positions)


@pytest.mark.parametrize("ending", ["remove", "remove_many", "clear"])
async def test_a_scan_as_the_last_thing_is_taken_out_starts_the_next_list(
    postgres_schema_database: str, ending: str
) -> None:
    """One device takes the last Thing out (or clears the list) while the
    other scans: the scan is answered and its Thing is in the list after a
    removal, whichever of the two came first."""

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "scanend")
        phone, pc = alice, _device(alice)
        last, scanned = await alice.thing("Last"), await alice.thing("Scanned")
        end = {
            "remove": ("DELETE", f"{SESSION}/items/{last['id']}"),
            "remove_many": ("POST", f"{SESSION}/items:remove", {"thing_ids": [last["id"]]}),
            "clear": ("DELETE", SESSION),
        }[ending]
        for _ in range(15):
            await alice.call("DELETE", SESSION)
            await _add(alice, last)
            (status, body, _), (ended, _body, _) = await asyncio.gather(
                phone.call("POST", f"{SESSION}/items", {"thing_id": scanned["id"]}),
                pc.call(*end),
            )
            assert (status, body["added"]) == (200, True)
            assert ended < 300
            if ending != "clear":
                assert _names(await pc.ok("GET", SESSION)) == ["Scanned"]
