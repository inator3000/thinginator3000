"""Writes to one maintenance rule at the same moment: each is saved, or told
that the rule is gone; none fails. And a workspace never holds more rules than
its limit, however many are added at once.
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

RULES = "/api/maintenance/rules"
ROUNDS = 12


def _asyncpg(database_url: str) -> str:
    url = make_url(database_url).set(drivername="postgresql+asyncpg")
    return url.render_as_string(hide_password=False)


async def _rule(alice, name: str) -> str:
    return (await alice.ok("POST", RULES, {"name": name, "q": "name:lamp"}))["id"]


async def test_a_thing_snoozed_and_ignored_at_once_keeps_the_last_of_the_two(
    postgres_schema_database: str,
) -> None:
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice = await member(database, "rule-twice")
        rule = await _rule(alice, "Lamps")
        for number in range(ROUNDS):
            path = f"{RULES}/{rule}/things/{(await alice.thing(f'Lamp {number}'))['id']}"
            answers = await asyncio.gather(
                alice.call("PUT", path, {"ignored": True}),
                alice.call("PUT", path, {"snoozed_until": "2099-01-01"}),
            )
            assert [status for status, _body, _ in answers] == [200, 200], answers
        held = await alice.ok("GET", f"{RULES}/{rule}")
        assert held["snoozed"] + held["ignored"] == ROUNDS


async def test_a_rule_deleted_during_another_write_is_gone_for_it(
    postgres_schema_database: str,
) -> None:
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice = await member(database, "rule-gone")
        lamp = await alice.thing("Lamp")
        for number in range(ROUNDS):
            path = f"{RULES}/{await _rule(alice, f'Rule {number}')}"
            deleted, *others = await asyncio.gather(
                alice.call("DELETE", path),
                alice.call("PUT", f"{path}/things/{lamp['id']}", {"ignored": True}),
                alice.call("PATCH", path, {"muted": True}),
            )
            assert deleted[0] < 300, deleted
            for status, body, _ in others:
                assert status in (200, 404), (status, body)
                if status == 404:
                    assert body["detail"]["code"] == "maintenance.rule_not_found"
        assert (await alice.ok("GET", RULES))["items"] == []


async def test_a_thing_deleted_while_it_is_snoozed_is_gone_for_the_snooze(
    postgres_schema_database: str,
) -> None:
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice = await member(database, "rule-thing")
        rule = await _rule(alice, "Lamps")
        for number in range(ROUNDS):
            thing = (await alice.thing(f"Lamp {number}"))["id"]
            deleted, snoozed = await asyncio.gather(
                alice.call("DELETE", f"/api/things/{thing}"),
                alice.call("PUT", f"{RULES}/{rule}/things/{thing}", {"ignored": True}),
            )
            assert deleted[0] < 300, deleted
            assert snoozed[0] in (200, 404), snoozed


async def test_rules_added_at_once_stop_at_the_limit(
    postgres_schema_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.application.maintenance.rules.RULES_MAX", 5)
    async with database_bundle(_asyncpg(postgres_schema_database), build_schema=False) as database:
        alice = await member(database, "rule-limit")
        for number in range(4):
            await _rule(alice, f"Rule {number}")
        for _round in range(6):
            answers = await asyncio.gather(
                *(
                    alice.call("POST", RULES, {"name": f"New {number}", "q": "name:lamp"})
                    for number in range(6)
                )
            )
            assert sorted(status for status, _body, _ in answers) == [201, *[409] * 5], answers
            (added,) = [body["id"] for status, body, _ in answers if status == 201]
            await alice.ok("DELETE", f"{RULES}/{added}")
