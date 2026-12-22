"""Asset ids: the numbers on Homebox's printed labels (``/a/000-001``).

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the races and the migration run on PostgreSQL only.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.contracts.asset_ids import MAX_ASSET_ID, asset_label, parse_asset_id
from db.models import WorkspaceMembership
from tests.app_http import app_request_raw
from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]


@pytest.mark.parametrize(
    ("number", "label"),
    [(1, "000-001"), (42, "000-042"), (999_999, "999-999"), (1_234_567, "123-4567")],
)
async def test_labels_read_and_write_like_homebox(number: int, label: str) -> None:
    assert asset_label(number) == label
    assert parse_asset_id(label) == number


@pytest.mark.parametrize("written", ["000-001", "000001", "1", " 1 ", "0-0-1", '"000-001"'])
async def test_every_way_homebox_reads_a_label(written: str) -> None:
    assert parse_asset_id(written) == 1


@pytest.mark.parametrize("written", ["", "0", "000-000", "abc", "1.5", "１", "x1", "99999999999"])
async def test_what_names_no_asset(written: str) -> None:
    assert parse_asset_id(written) is None


async def test_new_things_take_the_next_number_places_too(api_database) -> None:
    alice = await member(api_database, "alice")
    assert await alice.ok("GET", "/api/things/asset-ids/next") == {
        "asset_id": 1,
        "asset_label": "000-001",
    }
    garage = await alice.thing("Garage")
    drill = await alice.thing("Drill", parent_id=garage["id"])
    assert (garage["asset_id"], garage["asset_label"]) == (1, "000-001")
    assert (drill["asset_id"], drill["asset_label"]) == (2, "000-002")

    # A number set by hand moves the counter past it; the gap stays a gap.
    jacket = await alice.thing("Jacket", asset_id=40)
    assert jacket["asset_label"] == "000-040"
    assert (await alice.thing("Phone"))["asset_id"] == 41
    assert (await alice.ok("GET", "/api/things/asset-ids/next"))["asset_label"] == "000-042"

    listed = await alice.ok("GET", "/api/things", sort="added", direction="desc")
    assert [(item["name"], item["asset_label"]) for item in listed["items"]] == [
        ("Phone", "000-041"),
        ("Jacket", "000-040"),
        ("Drill", "000-002"),
        ("Garage", "000-001"),
    ]


async def test_things_added_after_blank_labels_print_take_the_printed_codes(api_database) -> None:
    # The flow: print blank labels, then add Things; each takes the next
    # printed code, so its sticker is already on paper.
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage")
    assert garage["asset_id"] == 1
    assert await alice.ok("GET", "/api/things/asset-ids/blank-next") == {
        "asset_id": 2,
        "asset_label": "000-002",
    }
    printed = await alice.ok("POST", "/api/things/asset-ids/blanks-printed", {"through": 4})
    assert printed == {"asset_id": 5, "asset_label": "000-005"}

    # New Things are numbered as before: the printed codes, in order.
    assert (await alice.ok("GET", "/api/things/asset-ids/next"))["asset_id"] == 2
    assert (await alice.thing("Drill"))["asset_id"] == 2
    assert (await alice.thing("Ladder"))["asset_id"] == 3
    # Add blank still starts past the printed ones.
    assert (await alice.ok("GET", "/api/things/asset-ids/blank-next"))["asset_id"] == 5
    assert (await alice.thing("Saw"))["asset_id"] == 4
    assert (await alice.thing("Vise"))["asset_id"] == 5
    # Past them, Add blank follows the Things again.
    assert (await alice.ok("GET", "/api/things/asset-ids/blank-next"))["asset_id"] == 6


async def test_blank_labels_printed_on_one_device_move_add_blank_on_another(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    await alice.thing("Garage")
    workspace = (await alice.ok("GET", "/api/auth/me"))["workspaces"][0]["id"]
    async with api_database.session_factory() as db:
        for one, role in ((bob, "editor"), (carol, "viewer")):
            me = await one.ok("GET", "/api/auth/me")
            db.add(
                WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(me["id"]), role=role)
            )
        await db.commit()

    async def as_(one, method: str, path: str, body: dict | None = None):
        return await app_request_raw(
            method,
            path,
            body=json.dumps(body).encode() if body is not None else None,
            content_type="application/json" if body is not None else None,
            headers={"authorization": f"Bearer {one.token}", "x-workspace-id": workspace},
            client_host=one.host,
        )

    # Alice prints 000-002 to 000-040 on the sheet printer; Bob's phone then
    # offers 000-041, not a code already on paper.
    await alice.ok("POST", "/api/things/asset-ids/blanks-printed", {"through": 40})
    status, _headers, raw = await as_(bob, "GET", "/api/things/asset-ids/blank-next")
    assert (status, json.loads(raw)["asset_id"]) == (200, 41)
    # A lower reprint (a typed first code, a sticker printed again) keeps the mark.
    status, _headers, raw = await as_(
        bob, "POST", "/api/things/asset-ids/blanks-printed", {"through": 3}
    )
    assert (status, json.loads(raw)["asset_id"]) == (200, 41)
    # A viewer prints no labels for the workspace.
    status, _headers, _raw = await as_(
        carol, "POST", "/api/things/asset-ids/blanks-printed", {"through": 90}
    )
    assert status == 403
    assert (await alice.ok("GET", "/api/things/asset-ids/blank-next"))["asset_id"] == 41
    # Still, the next Thing takes the first printed code.
    assert (await alice.thing("Drill"))["asset_id"] == 2


async def test_blank_labels_printed_are_the_workspaces_own(api_database) -> None:
    alice = await member(api_database, "alice")
    dave = await member(api_database, "dave")
    await alice.ok("POST", "/api/things/asset-ids/blanks-printed", {"through": 40})
    assert (await dave.ok("GET", "/api/things/asset-ids/blank-next"))["asset_id"] == 1
    # The largest number would leave Add blank no first code: refused too.
    for refused in (0, -1, 2_147_483_647, 2_147_483_648, "x"):
        status, _body, _ = await alice.call(
            "POST", "/api/things/asset-ids/blanks-printed", {"through": refused}
        )
        assert status == 422, refused


async def test_free_codes_skip_the_things_numbers_from_a_first_one(api_database) -> None:
    alice = await member(api_database, "alice")
    for number in (1, 2, 3, 5, 40):
        await alice.thing(f"Thing {number}", asset_id=number)
    free = await alice.ok("GET", "/api/things/asset-ids/free", start=1, count=4)
    assert [one["asset_label"] for one in free["items"]] == [
        "000-004",
        "000-006",
        "000-007",
        "000-008",
    ]
    free = await alice.ok("GET", "/api/things/asset-ids/free", start=39, count=3)
    assert [one["asset_id"] for one in free["items"]] == [39, 41, 42]
    # Past the largest number there is: fewer than asked.
    free = await alice.ok("GET", "/api/things/asset-ids/free", start=2_147_483_646, count=5)
    assert [one["asset_id"] for one in free["items"]] == [2_147_483_646, 2_147_483_647]
    # A run of held numbers longer than one window is walked past.
    for number in range(100, 260):
        await alice.thing(f"Run {number}", asset_id=number)
    free = await alice.ok("GET", "/api/things/asset-ids/free", start=100, count=2)
    assert [one["asset_id"] for one in free["items"]] == [260, 261]
    for start, count in ((0, 1), (1, 0), (1, 1001)):
        status, _body, _ = await alice.call(
            "GET", f"/api/things/asset-ids/free?start={start}&count={count}"
        )
        assert status == 422, (start, count)


async def test_a_number_given_as_a_label_or_none_at_all(api_database) -> None:
    alice = await member(api_database, "alice")
    labelled = await alice.thing("Camera", asset_id="000-123")
    assert labelled["asset_id"] == 123
    bare = await alice.thing("Cable", asset_id=None)
    assert (bare["asset_id"], bare["asset_label"]) == (None, None)
    for refused in (0, -1, "abc", "000-000"):
        status, _body, _ = await alice.call(
            "POST", "/api/things", {"name": "Bad", "asset_id": refused}
        )
        assert status == 422, refused


async def test_a_taken_number_is_refused_naming_its_thing(api_database) -> None:
    alice = await member(api_database, "alice")
    deck = await alice.thing("Steam Deck")
    monitor = await alice.thing("Monitor")

    status, body, _ = await alice.call("POST", "/api/things", {"name": "Twin", "asset_id": 1})
    assert status == 409
    assert body["detail"]["code"] == "thing.asset_id_taken"
    assert body["detail"]["params"] == {
        "asset_id": 1,
        "asset_label": "000-001",
        "thing_id": deck["id"],
        "thing_name": "Steam Deck",
    }

    status, body, _ = await alice.call(
        "PATCH", f"/api/things/{monitor['id']}", {"asset_id": "000-001"}
    )
    assert status == 409
    assert body["detail"]["params"]["thing_id"] == deck["id"]
    assert (await alice.ok("GET", f"/api/things/{monitor['id']}"))["asset_id"] == 2

    # Its own number again is no conflict.
    same = await alice.ok("PATCH", f"/api/things/{deck['id']}", {"asset_id": 1})
    assert same["asset_id"] == 1


async def test_changing_and_clearing_a_number_is_history(api_database) -> None:
    alice = await member(api_database, "alice")
    drill = await alice.thing("Drill")
    moved = await alice.ok("PATCH", f"/api/things/{drill['id']}", {"asset_id": 7})
    assert moved["asset_label"] == "000-007"
    cleared = await alice.ok("PATCH", f"/api/things/{drill['id']}", {"asset_id": None})
    assert (cleared["asset_id"], cleared["asset_label"]) == (None, None)
    # A freed number can be taken again.
    assert (await alice.thing("Battery", asset_id=7))["asset_id"] == 7

    events = (await alice.ok("GET", f"/api/things/{drill['id']}/events"))["items"]
    assert [(e["event_type"], e["payload"].get("changes")) for e in events] == [
        ("updated", {"asset_id": {"from": 7, "to": None}}),
        ("updated", {"asset_id": {"from": 1, "to": 7}}),
        ("created", None),
    ]
    assert events[-1]["payload"]["asset_id"] == 1


@pytest.mark.parametrize("written", ["000-002", "000002", "2"])
async def test_a_label_finds_its_thing(api_database, written: str) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Rack")
    server = await alice.thing("eva-02 server")
    await alice.thing("Router", serial_number="AX-0000027")

    found = await alice.ok("GET", f"/api/things/by-asset/{written}")
    assert found["id"] == server["id"]
    listed = await alice.ok("GET", "/api/things", q=written)
    assert server["id"] in [item["id"] for item in listed["items"]]


async def test_search_by_number_still_matches_text(api_database) -> None:
    alice = await member(api_database, "alice")
    first = await alice.thing("Rack")
    named = await alice.thing("Box 1")
    listed = await alice.ok("GET", "/api/things", q="1")
    assert {item["id"] for item in listed["items"]} == {first["id"], named["id"]}
    assert (await alice.ok("GET", "/api/things", q="000-001"))["total"] == 1


@pytest.mark.parametrize("written", ["000-123", "abc", "0"])
async def test_a_label_of_no_thing_is_not_found(api_database, written: str) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Rack")
    status, body, _ = await alice.call("GET", f"/api/things/by-asset/{written}")
    assert status == 404
    assert body["detail"]["code"] == "thing.not_found"


async def test_workspaces_number_their_things_apart(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    alice_lamp = await alice.thing("Lamp")
    alice_extra = await alice.thing("Alice only", asset_id=500)
    bob_drill = await bob.thing("Drill")
    # Both start at 1, and the same number by hand is no conflict either.
    assert alice_lamp["asset_id"] == bob_drill["asset_id"] == 1
    assert (await bob.thing("Bob too", asset_id=500))["asset_id"] == 500

    assert (await bob.ok("GET", "/api/things/by-asset/000-001"))["id"] == bob_drill["id"]
    assert (await bob.ok("GET", "/api/things/by-asset/500"))["name"] == "Bob too"
    assert (await bob.ok("GET", "/api/things", q="000-500"))["items"][0]["name"] == "Bob too"
    assert alice_extra["id"] not in str(await bob.ok("GET", "/api/things", q="500"))
    status, _body, _ = await bob.call("GET", "/api/things/by-asset/000-777")
    assert status == 404
    assert (await bob.ok("GET", "/api/things/asset-ids/next"))["asset_id"] == 501


async def test_concurrent_creates_on_postgresql_never_share_a_number(
    postgres_schema_database: str,
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(5):
            answers = await asyncio.gather(
                *(
                    alice.call("POST", "/api/things", {"name": f"T{round_number}-{i}"})
                    for i in range(6)
                )
            )
            assert all(status == 201 for status, _, _ in answers), answers
        listed = await alice.ok("GET", "/api/things", limit=200)
        assert sorted(item["asset_id"] for item in listed["items"]) == list(range(1, 31))

        # Two Things asking for the same number at once: one gets it.
        for round_number in range(5):
            # Apart enough that the racing auto number never lands on the next one.
            wanted = 100 + 10 * round_number
            answers = await asyncio.gather(
                *(
                    alice.call("POST", "/api/things", {"name": f"W{i}", "asset_id": wanted})
                    for i in range(3)
                ),
                alice.call("POST", "/api/things", {"name": "auto"}),
            )
            statuses = sorted(status for status, _, _ in answers[:3])
            assert statuses == [201, 409, 409], answers
            assert answers[3][0] == 201, answers[3]


async def test_concurrent_number_changes_on_postgresql_answer_409_never_500(
    postgres_schema_database: str,
) -> None:
    # A PATCH that sets a number checks it under the same lock as the creates:
    # a lost race is the documented 409, not the unique index's error.
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(8):
            first = await alice.thing(f"A{round_number}", asset_id=None)
            second = await alice.thing(f"B{round_number}", asset_id=None)
            wanted = 1000 + round_number
            answers = await asyncio.gather(
                alice.call("PATCH", f"/api/things/{first['id']}", {"asset_id": wanted}),
                alice.call("PATCH", f"/api/things/{second['id']}", {"asset_id": wanted}),
            )
            assert sorted(status for status, _, _ in answers) == [200, 409], answers

        # The number a new Thing would get, taken by a PATCH while a create runs.
        for round_number in range(8):
            spare = await alice.thing(f"spare{round_number}", asset_id=None)
            following = (await alice.ok("GET", "/api/things/asset-ids/next"))["asset_id"]
            answers = await asyncio.gather(
                alice.call("PATCH", f"/api/things/{spare['id']}", {"asset_id": following}),
                alice.call("POST", "/api/things", {"name": f"auto{round_number}"}),
            )
            statuses = [status for status, _, _ in answers]
            assert statuses[1] == 201 and statuses[0] in (200, 409), answers


def _alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


async def test_migration_numbers_existing_things_in_the_order_they_were_added(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0004_files")

    start = datetime(2026, 1, 1, tzinfo=UTC)
    home, office = uuid4(), uuid4()
    # Inserted out of order; ids sort another way than the timestamps.
    rows = [
        (home, "third", 3),
        (office, "office first", 1),
        (home, "first", 1),
        (home, "second (a place)", 2),
        (office, "office second", 2),
    ]
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            for workspace_id, name in ((home, "Home"), (office, "Office")):
                await connection.execute(
                    text("INSERT INTO workspaces (id, name, kind) VALUES (:id, :name, 'shared')"),
                    {"id": workspace_id, "name": name},
                )
            for workspace_id, name, day in rows:
                await connection.execute(
                    text(
                        "INSERT INTO things (id, workspace_id, name, name_key, is_place, "
                        "created_at, updated_at) VALUES (:id, :ws, :name, :name, :place, :at, :at)"
                    ),
                    {
                        "id": uuid4(),
                        "ws": workspace_id,
                        "name": name,
                        "place": "place" in name,
                        "at": start + timedelta(days=day),
                    },
                )
        _alembic(database_url, "head")
        async with engine.connect() as connection:
            numbered = (
                await connection.execute(
                    text("SELECT workspace_id, name, asset_id FROM things ORDER BY asset_id, name")
                )
            ).all()
    finally:
        await engine.dispose()
    assert [(ws == home, name, asset) for ws, name, asset in numbered] == [
        (True, "first", 1),
        (False, "office first", 1),
        (False, "office second", 2),
        (True, "second (a place)", 2),
        (True, "third", 3),
    ]


async def test_after_the_last_number_there_is_no_next_one(api_database) -> None:
    alice = await member(api_database, "assetlast")
    await alice.thing("Nearly", asset_id=MAX_ASSET_ID - 1)
    assert (await alice.ok("GET", "/api/things/asset-ids/next"))["asset_id"] == MAX_ASSET_ID
    await alice.thing("Last", asset_id=MAX_ASSET_ID)
    assert (await alice.ok("GET", "/api/things/asset-ids/next"))["asset_id"] is None
