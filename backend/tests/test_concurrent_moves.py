"""Tree changes that race each other, sent at the same time.

A into B while B goes into A: each request alone is valid against the tree it
reads. The workspace's tree lock makes the second one read the first one's
result, so one move lands and the other is refused as a cycle: never both
(a loop), never a 500 (PostgreSQL's deadlock between the two row locks).
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url, text

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_cross_moves_on_postgresql_close_no_loop(postgres_schema_database: str) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(10):
            a = await alice.thing(f"A{round_number}")
            b = await alice.thing(f"B{round_number}")
            answers = await asyncio.gather(
                alice.call("POST", f"/api/things/{a['id']}/move", {"parent_id": b["id"]}),
                alice.call("POST", f"/api/things/{b['id']}/move", {"parent_id": a["id"]}),
            )
            statuses = sorted(status for status, _body, _cookies in answers)
            assert statuses == [200, 409], answers
            refused = next(body for status, body, _ in answers if status == 409)
            assert refused["detail"]["code"] == "thing.move_cycle"
            a_now = await alice.ok("GET", f"/api/things/{a['id']}")
            b_now = await alice.ok("GET", f"/api/things/{b['id']}")
            assert (a_now["parent_id"] is None) != (b_now["parent_id"] is None)


@pytest.mark.parametrize("how", ["create", "set_slot", "move"])
async def test_two_things_racing_for_the_last_place_in_a_slot(
    postgres_schema_database: str, how: str
) -> None:
    # Every way into a slot counts its room under the same tree lock: one of
    # two concurrent fills of the last place lands, the other is told it is full.
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        server = await alice.ok(
            "POST",
            "/api/classes",
            {"name": "Server", "fields": [{"name": "PSU", "type": "item", "max": 1}]},
        )
        psu = server["fields"][0]["id"]
        for round_number in range(10):
            box = await alice.thing(f"eva-{round_number}", class_ids=[server["id"]])
            calls = await _fills(alice, how, box["id"], psu)
            answers = await asyncio.gather(*calls)
            statuses = sorted(status for status, _body, _cookies in answers)
            assert statuses == [200 if how != "create" else 201, 409], answers
            page = await alice.ok("GET", f"/api/things/{box['id']}")
            assert page["applied_classes"][0]["fields"][0]["slot"]["count"] == 1


async def _fills(alice, how: str, box_id: str, psu: str) -> list:
    """Two requests that each put a Thing into the box's PSU slot; for
    set_slot and move the Things exist first, so only the fills race."""

    if how == "create":
        return [
            alice.call(
                "POST",
                "/api/things",
                {"name": f"PSU {n}", "parent_id": box_id, "slot_field_id": psu},
            )
            for n in (1, 2)
        ]
    units = [
        await alice.thing(f"PSU {n}", parent_id=box_id if how == "set_slot" else None)
        for n in (1, 2)
    ]
    if how == "set_slot":
        return [
            alice.call("PUT", f"/api/things/{unit['id']}/slot", {"slot_field_id": psu})
            for unit in units
        ]
    return [
        alice.call(
            "POST", f"/api/things/{unit['id']}/move", {"parent_id": box_id, "slot_field_id": psu}
        )
        for unit in units
    ]


@pytest.mark.parametrize("how", ["set_values", "create"])
async def test_a_type_change_and_a_value_racing_never_leave_a_mismatch(
    postgres_schema_database: str, how: str
) -> None:
    # A class edit counts a field's values under the tree lock; a value written
    # meanwhile (on a Thing, or with a new one) takes the same lock. Either the
    # value lands first and the type change is refused, or the type changes
    # first and the text is no number.
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(10):
            cls = await alice.ok(
                "POST",
                "/api/classes",
                {"name": f"Box {round_number}", "fields": [{"name": "Label", "type": "text"}]},
            )
            label = cls["fields"][0]["id"]
            value = {"field_id": label, "value": "hello"}
            if how == "create":
                write = alice.call(
                    "POST",
                    "/api/things",
                    {"name": "box", "class_ids": [cls["id"]], "field_values": [value]},
                )
            else:
                box = await alice.thing(f"box {round_number}", class_ids=[cls["id"]])
                write = alice.call("PUT", f"/api/things/{box['id']}/fields", {"values": [value]})
            answers = await asyncio.gather(
                alice.edit_class(
                    f"/api/classes/{cls['id']}",
                    {
                        "name": cls["name"],
                        "fields": [{"id": label, "name": "Label", "type": "number"}],
                    },
                ),
                write,
            )
            done = 201 if how == "create" else 200
            statuses = [status for status, _body, _cookies in answers]
            assert statuses in ([200, 422], [409, done]), answers
            now = await alice.ok("GET", f"/api/classes/{cls['id']}")
            field = now["fields"][0]
            assert (field["type"], field["values_count"]) in (("number", 0), ("text", 1))


async def test_deleting_a_class_while_it_is_applied_never_fails(
    postgres_schema_database: str,
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        for round_number in range(10):
            cls = await alice.ok("POST", "/api/classes", {"name": f"Gone {round_number}"})
            lamp = await alice.thing(f"lamp {round_number}")
            answers = await asyncio.gather(
                alice.call("DELETE", f"/api/classes/{cls['id']}?detach=true"),
                alice.call("POST", f"/api/things/{lamp['id']}/classes", {"class_id": cls["id"]}),
            )
            statuses = sorted(status for status, _body, _cookies in answers)
            assert statuses in ([200, 200], [200, 404]), answers
            assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["classes"] == []


async def test_a_class_asking_for_a_class_deleted_meanwhile_is_refused_not_a_500(
    postgres_schema_database: str,
) -> None:
    # The delete holds the tree lock (as ``DELETE /api/classes`` does) and
    # has removed "Memory" but not committed yet when the create asks for it.
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        memory = await alice.ok("POST", "/api/classes", {"name": "Memory"})
        async with database.engine.connect() as connection:
            transaction = await connection.begin()
            workspace_id = (
                await connection.execute(
                    text("SELECT workspace_id FROM thing_classes WHERE id = :id"),
                    {"id": memory["id"]},
                )
            ).scalar_one()
            await connection.execute(
                text("SELECT id FROM workspaces WHERE id = :id FOR NO KEY UPDATE"),
                {"id": workspace_id},
            )
            await connection.execute(
                text("DELETE FROM thing_classes WHERE id = :id"), {"id": memory["id"]}
            )
            create = asyncio.create_task(
                alice.call(
                    "POST",
                    "/api/classes",
                    {
                        "name": "Server",
                        "fields": [
                            {"name": "RAM", "type": "item", "accepts_class_ids": [memory["id"]]}
                        ],
                    },
                )
            )
            await _until_a_backend_waits_for_a_lock(database)
            await transaction.commit()
        status, body, _ = await create
        assert status == 404, body
        assert body["detail"]["code"] == "class.accepts_class_not_found"
        names = [c["name"] for c in (await alice.ok("GET", "/api/classes"))["items"]]
        assert "Server" not in names and "Memory" not in names


async def _until_a_backend_waits_for_a_lock(database) -> None:
    """Until another connection waits for a lock this one holds: the create
    has reached the point the race is about (the tree lock with the fix, the
    class row's foreign key without it), never earlier or later."""

    # Autocommit: every poll is its own transaction, so it reads
    # pg_stat_activity afresh (a transaction keeps its first snapshot of it
    # and would never see a backend that connects later).
    async with database.engine.connect() as connection:
        watcher = await connection.execution_options(isolation_level="AUTOCOMMIT")
        for _ in range(200):
            waiting = (
                await watcher.execute(
                    text(
                        "SELECT count(*) FROM pg_stat_activity"
                        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
                    )
                )
            ).scalar_one()
            if waiting:
                return
            await asyncio.sleep(0.05)
    raise AssertionError("the create never waited for the delete's locks")
