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
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_cross_moves_on_postgresql_close_no_loop(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(url.render_as_string(hide_password=False)) as database:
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
    postgres_database: str, how: str
) -> None:
    # Every way into a slot counts its room under the same tree lock: one of
    # two concurrent fills of the last place lands, the other is told it is full.
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(url.render_as_string(hide_password=False)) as database:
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
