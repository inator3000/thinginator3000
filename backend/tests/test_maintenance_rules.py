"""Maintenance rules: a name and a search. What the search finds is under the
rule, found anew on each read (a Thing whose date is edited comes or goes at
once), by the day of the date the search compares, overdue once it has
passed; one Thing at a time can be snoozed until a day or ignored until
undone. Another workspace's rules and Things are never reached.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from tests.test_workspaces_api import call_in, joined, personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

RULES = "/api/maintenance/rules"


def _today() -> date:
    # An account with no zone reads the UTC day (``thing_query.today``).
    return datetime.now(UTC).date()


class Sims:
    def __init__(self, alice: Member, class_id: str, field_id: str) -> None:
        self.alice, self.class_id, self.field_id = alice, class_id, field_id

    async def add(self, name: str, days: int | None) -> dict:
        values = []
        if days is not None:
            day = (_today() + timedelta(days=days)).isoformat()
            values = [{"field_id": self.field_id, "value": day}]
        return await self.alice.thing(name, class_ids=[self.class_id], field_values=values)

    async def expire(self, thing: dict, days: int) -> None:
        day = (_today() + timedelta(days=days)).isoformat()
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


async def _rule(alice: Member, q: str, name: str = "SIM expiry") -> dict:
    return await alice.ok("POST", RULES, {"name": name, "q": q})


async def _things(alice: Member, rule: dict, show: str | None = None) -> list[dict]:
    path = f"{RULES}/{rule['id']}/things"
    return (await alice.ok("GET", path, show=show))["items"]


async def _names(alice: Member, rule: dict, show: str | None = None) -> list[str]:
    return [item["thing"]["name"] for item in await _things(alice, rule, show)]


async def _counts(alice: Member, rule: dict) -> tuple[int, int, int, int]:
    got = await alice.ok("GET", f"{RULES}/{rule['id']}")
    return got["matching"], got["overdue"], got["snoozed"], got["ignored"]


async def test_a_rule_finds_what_its_search_finds_by_due_day(api_database) -> None:
    alice = await member(api_database, "rules-find")
    sims = await _sims(alice)
    await sims.add("Gone", -5)
    await sims.add("Soon", 20)
    await sims.add("Later", 90)
    await sims.add("Undated", None)
    await alice.thing("Router")

    rule = await _rule(alice, "sim.expiry<+60d")
    assert rule["due_name"] == "Expiry"
    assert (rule["name"], rule["q"], rule["due_key"]) == (
        "SIM expiry",
        "sim.expiry<+60d",
        "sim.expiry",
    )
    assert (rule["matching"], rule["overdue"]) == (2, 1)
    items = await _things(alice, rule)
    assert [(i["thing"]["name"], i["overdue"]) for i in items] == [("Gone", True), ("Soon", False)]
    assert items[0]["due_on"] == (_today() - timedelta(days=5)).isoformat()
    assert items[1]["due_on"] == (_today() + timedelta(days=20)).isoformat()
    listed = await alice.ok("GET", RULES)
    assert [one["name"] for one in listed["items"]] == ["SIM expiry"]
    assert listed["today"] == _today().isoformat()


async def test_a_rule_naming_a_parent_class_finds_its_childrens_things_with_their_due_day(
    api_database,
) -> None:
    """A rule reads its search as the Things page does, so a Thing of a
    child class counts as one of its parent, its date included."""

    alice = await member(api_database, "rules-inherit")
    card = await alice.ok(
        "POST", "/api/classes", {"name": "Card", "fields": [{"name": "Expiry", "type": "date"}]}
    )
    sim = await alice.ok("POST", "/api/classes", {"name": "SIM", "parent_id": card["id"]})
    expiry = card["fields"][0]["id"]
    soon = (_today() + timedelta(days=20)).isoformat()
    await alice.thing(
        "Phone SIM", class_ids=[sim["id"]], field_values=[{"field_id": expiry, "value": soon}]
    )
    await alice.thing("Router")

    rule = await _rule(alice, "class:card card.expiry<+60d", name="Cards")

    assert (rule["matching"], rule["due_name"]) == (1, "Expiry")
    (item,) = await _things(alice, rule)
    assert (item["thing"]["name"], item["due_on"]) == ("Phone SIM", soon)


async def test_a_thing_comes_and_goes_as_its_date_is_edited(api_database) -> None:
    alice = await member(api_database, "rules-live")
    sims = await _sims(alice)
    gone = await sims.add("Gone", -5)
    later = await sims.add("Later", 90)
    rule = await _rule(alice, "sim.expiry<+60d")

    await sims.expire(later, 10)
    assert await _names(alice, rule) == ["Gone", "Later"]
    await sims.expire(gone, 400)
    assert await _names(alice, rule) == ["Later"]
    # A new Thing the search finds is there at once.
    await sims.add("New", 1)
    assert await _names(alice, rule) == ["New", "Later"]


async def test_the_undated_come_last_and_a_search_without_a_date_has_them_due_today(
    api_database,
) -> None:
    alice = await member(api_database, "rules-undated")
    sims = await _sims(alice)
    await sims.add("Zed", 3)
    alpha = await sims.add("Alpha", None)
    await sims.add("Beta", 1)

    # No date to go by: what the search finds is due now, by name.
    undated = await _rule(alice, "class:sim")
    assert undated["due_key"] is None
    items = await _things(alice, undated)
    assert [i["thing"]["name"] for i in items] == ["Alpha", "Beta", "Zed"]
    assert {i["due_on"] for i in items} == {_today().isoformat()}
    assert not any(i["overdue"] for i in items)
    assert (undated["matching"], undated["overdue"]) == (3, 0)
    # One snoozed is not due while it waits.
    snooze = (_today() + timedelta(days=7)).isoformat()
    await alice.ok(
        "PUT", f"{RULES}/{undated['id']}/things/{alpha['id']}", {"snoozed_until": snooze}
    )
    [snoozed] = await _things(alice, undated, "snoozed")
    assert (snoozed["due_on"], snoozed["snoozed_until"]) == (None, snooze)

    # The first date the search compares outside a -: the undated after the dated.
    either = await _rule(alice, "class:sim (sim.expiry<+5d OR !sim.expiry)")
    assert either["due_key"] == "sim.expiry"
    assert await _names(alice, either) == ["Beta", "Zed", "Alpha"]
    left_out = await _rule(alice, "class:sim -sim.expiry>+2d")
    assert left_out["due_key"] is None


async def test_a_built_in_date_is_a_due_day_too(api_database) -> None:
    alice = await member(api_database, "rules-builtin")
    past = (_today() - timedelta(days=1)).isoformat()
    soon = (_today() + timedelta(days=3)).isoformat()
    await alice.thing("Drill", warranty_until=past)
    await alice.thing("Saw", warranty_until=soon)

    rule = await _rule(alice, "warranty<+30d", name="Warranty ending")
    assert (rule["due_key"], rule["matching"], rule["overdue"]) == ("warranty", 2, 1)
    assert rule["due_name"] == "Warranty until"
    items = await _things(alice, rule)
    assert [(i["thing"]["name"], i["due_on"]) for i in items] == [("Drill", past), ("Saw", soon)]


async def test_snooze_hides_a_thing_until_its_day(api_database) -> None:
    alice = await member(api_database, "rules-snooze")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 20)
    await sims.add("Other", 30)
    rule = await _rule(alice, "sim.expiry<+60d")
    path = f"{RULES}/{rule['id']}/things/{soon['id']}"

    until = (_today() + timedelta(days=7)).isoformat()
    state = await alice.ok("PUT", path, {"snoozed_until": until})
    assert state == {
        "rule_id": rule["id"],
        "thing_id": soon["id"],
        "snoozed_until": until,
        "ignored": False,
    }
    assert await _names(alice, rule) == ["Other"]
    assert await _counts(alice, rule) == (1, 0, 1, 0)
    [snoozed] = await _things(alice, rule, "snoozed")
    assert (snoozed["thing"]["name"], snoozed["snoozed_until"]) == ("Soon", until)

    # On its day it is back, while the search still finds it.
    await alice.ok("PUT", path, {"snoozed_until": _today().isoformat()})
    assert await _names(alice, rule) == ["Soon", "Other"]
    assert await _counts(alice, rule) == (2, 0, 0, 0)
    # Snoozed again and taken back.
    await alice.ok("PUT", path, {"snoozed_until": until})
    await alice.ok("PUT", path, {"snoozed_until": None})
    assert await _names(alice, rule) == ["Soon", "Other"]


async def test_ignore_hides_a_thing_until_undone(api_database) -> None:
    alice = await member(api_database, "rules-ignore")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 20)
    await sims.add("Other", 30)
    rule = await _rule(alice, "sim.expiry<+60d")
    path = f"{RULES}/{rule['id']}/things/{soon['id']}"

    await alice.ok("PUT", path, {"ignored": True})
    assert await _names(alice, rule) == ["Other"]
    assert await _counts(alice, rule) == (1, 0, 0, 1)
    assert await _names(alice, rule, "ignored") == ["Soon"]
    # Ignored is not snoozed: no day brings it back.
    assert await _names(alice, rule, "snoozed") == []

    await alice.ok("PUT", path, {"ignored": False})
    assert await _names(alice, rule) == ["Soon", "Other"]
    assert await _names(alice, rule, "ignored") == []

    # An ignore is the rule's own: another rule still finds the Thing.
    other = await _rule(alice, "class:sim", name="All SIMs")
    await alice.ok("PUT", path, {"ignored": True})
    assert await _names(alice, other) == ["Other", "Soon"]


async def test_a_search_that_does_not_read_is_refused(api_database) -> None:
    alice = await member(api_database, "rules-refused")
    await _sims(alice)
    for q in ["sim.expiry<", "class:nope", "sim.expiry<soon", "sort:"]:
        status, body, _ = await alice.call("POST", RULES, {"name": "R", "q": q})
        assert status == 422, q
        assert body["detail"]["code"] == "thing.query_invalid", q
    for bad in [{"name": " ", "q": "class:sim"}, {"name": "R", "q": " "}, {"name": "R"}]:
        status, _body, _ = await alice.call("POST", RULES, bad)
        assert status == 422, bad


async def test_a_rule_whose_class_is_deleted_says_why_it_finds_nothing(api_database) -> None:
    alice = await member(api_database, "rules-deleted")
    sims = await _sims(alice)
    await sims.add("Soon", 3)
    rule = await _rule(alice, "sim.expiry<+60d")
    await alice.ok("DELETE", f"/api/classes/{sims.class_id}", detach="true")

    got = await alice.ok("GET", f"{RULES}/{rule['id']}")
    assert got["matching"] == 0 and got["problem"]["message"]
    assert await _things(alice, rule) == []
    fixed = await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"q": "name:soon"})
    assert (fixed["problem"], fixed["matching"]) == (None, 1)


async def test_a_rule_is_renamed_edited_and_deleted(api_database) -> None:
    alice = await member(api_database, "rules-edit")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 3)
    rule = await _rule(alice, "sim.expiry<+60d")

    renamed = await alice.ok("PATCH", f"{RULES}/{rule['id']}", {"name": "SIMs"})
    assert (renamed["name"], renamed["q"]) == ("SIMs", "sim.expiry<+60d")
    status, body, _ = await alice.call("PATCH", f"{RULES}/{rule['id']}", {"q": "sim.expiry<"})
    assert status == 422 and body["detail"]["code"] == "thing.query_invalid"

    await alice.ok("PUT", f"{RULES}/{rule['id']}/things/{soon['id']}", {"ignored": True})
    status, _body, _ = await alice.call("DELETE", f"{RULES}/{rule['id']}")
    assert status == 204
    status, body, _ = await alice.call("GET", f"{RULES}/{rule['id']}")
    assert status == 404 and body["detail"]["code"] == "maintenance.rule_not_found"
    # The Thing stays.
    assert (await alice.ok("GET", f"/api/things/{soon['id']}"))["name"] == "Soon"


async def test_a_deleted_thing_leaves_its_snooze(api_database) -> None:
    alice = await member(api_database, "rules-thing-deleted")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 3)
    rule = await _rule(alice, "class:sim")
    await alice.ok("PUT", f"{RULES}/{rule['id']}/things/{soon['id']}", {"ignored": True})
    await alice.ok("DELETE", f"/api/things/{soon['id']}")

    assert await _counts(alice, rule) == (0, 0, 0, 0)


async def test_a_viewer_reads_rules_and_only_editors_change_them(api_database) -> None:
    alice = await member(api_database, "rules-owner")
    bob = await member(api_database, "rules-viewer")
    workspace = await personal_id(alice)
    await joined(alice, bob, workspace, role="viewer")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 3)
    rule = await _rule(alice, "class:sim")

    status, body, _ = await call_in(bob, workspace, "GET", RULES)
    assert status == 200 and [one["name"] for one in body["items"]] == ["SIM expiry"]
    for method, path, payload in [
        ("POST", RULES, {"name": "Mine", "q": "class:sim"}),
        ("PATCH", f"{RULES}/{rule['id']}", {"name": "Mine"}),
        ("DELETE", f"{RULES}/{rule['id']}", None),
        ("PUT", f"{RULES}/{rule['id']}/things/{soon['id']}", {"ignored": True}),
    ]:
        status, _body, _ = await call_in(bob, workspace, method, path, payload)
        assert status == 403, (method, path)


async def test_another_workspaces_rules_and_things_are_never_reached(api_database) -> None:
    alice = await member(api_database, "rules-alice")
    eve = await member(api_database, "rules-eve")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 3)
    rule = await _rule(alice, "class:sim")
    eve_rule = await eve.ok("POST", RULES, {"name": "Eve's", "q": "status:owned"})
    eve_thing = await eve.thing("Eve's thing")

    assert (await eve.ok("GET", RULES))["items"] == [
        await eve.ok("GET", f"{RULES}/{eve_rule['id']}")
    ]
    for method, path, payload in [
        ("GET", f"{RULES}/{rule['id']}", None),
        ("GET", f"{RULES}/{rule['id']}/things", None),
        ("PATCH", f"{RULES}/{rule['id']}", {"name": "Mine"}),
        ("DELETE", f"{RULES}/{rule['id']}", None),
        ("PUT", f"{RULES}/{rule['id']}/things/{soon['id']}", {"ignored": True}),
    ]:
        status, body, _ = await eve.call(method, path, payload)
        assert status == 404, (method, path)
        assert body["detail"]["code"] == "maintenance.rule_not_found"
    # Her own rule with Alice's Thing, Alice's rule with hers: neither is here.
    status, body, _ = await eve.call(
        "PUT", f"{RULES}/{eve_rule['id']}/things/{soon['id']}", {"ignored": True}
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found"
    status, _body, _ = await alice.call(
        "PUT", f"{RULES}/{rule['id']}/things/{eve_thing['id']}", {"ignored": True}
    )
    assert status == 404
    # Her search finds her Things only.
    assert await _names(eve, eve_rule) == ["Eve's thing"]
    assert await _names(alice, rule) == ["Soon"]


async def test_a_workspace_holds_at_most_fifty_rules(api_database) -> None:
    alice = await member(api_database, "rules-limit")
    for n in range(50):
        await _rule(alice, "status:owned", name=f"R{n}")
    status, body, _ = await alice.call("POST", RULES, {"name": "One more", "q": "status:owned"})
    assert status == 409 and body["detail"]["code"] == "maintenance.rule_limit_reached"


async def test_a_snooze_ends_on_its_day(api_database) -> None:
    alice = await member(api_database, "rules-snooze-ends")
    sims = await _sims(alice)
    soon = await sims.add("Soon", 3)
    rule = await _rule(alice, "sim.expiry<+60d")
    path = f"{RULES}/{rule['id']}/things/{soon['id']}"
    for days, shown in ((1, (_today() + timedelta(days=1)).isoformat()), (0, None)):
        day = (_today() + timedelta(days=days)).isoformat()
        await alice.ok("PUT", path, {"ignored": True, "snoozed_until": day})
        (row,) = await _things(alice, rule, "ignored")
        assert row["snoozed_until"] == shown, f"snoozed until {day}"
    await alice.ok("PUT", path, {"snoozed_until": _today().isoformat()})
    assert await _names(alice, rule) == ["Soon"], "back on its day"
