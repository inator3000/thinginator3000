"""Maintenance rules in the whole workspace's export (``lists.json``'s
``maintenance_rules``) and back: each rule's name and search, its classes
named as they came (``SIM (2)``); its snoozes and ignores stay behind. The
same export imported again makes no rule twice.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import io
import json
import zipfile

import pytest

from tests.export_support import fetch_export, import_own, upload_own
from tests.homebox_support import run_queued_import
from tests.test_field_types_import_export import LENS_FIELDS, _lens
from tests.test_lists_export import _server
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

RULES = "/api/maintenance/rules"


async def _sim_class(
    owner: Member, name: str = "SIM", field: str = "Expiry", field_type: str = "date"
) -> dict:
    return await owner.ok(
        "POST", "/api/classes", {"name": name, "fields": [{"name": field, "type": field_type}]}
    )


async def _rules(owner: Member) -> dict[str, str]:
    return {item["name"]: item["q"] for item in (await owner.ok("GET", RULES))["items"]}


async def test_a_round_trip_keeps_each_rules_name_and_search(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    cls = await _sim_class(alice)
    sim = await alice.thing(
        "SIM 1",
        class_ids=[cls["id"]],
        field_values=[{"field_id": cls["fields"][0]["id"], "value": "2026-12-01"}],
    )
    rule = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    await alice.ok("POST", RULES, {"name": "Warranty", "q": "warranty<today"})
    await alice.ok("PUT", f"{RULES}/{rule['id']}/things/{sim['id']}", {"ignored": True})

    export = await fetch_export(alice)
    document = json.loads(export.file("lists.json"))
    assert document["maintenance_rules"] == [
        {"name": "SIM expiry", "q": "sim.expiry<+60d"},
        {"name": "Warranty", "q": "warranty<today"},
    ]

    bob = await member(api_database, "bob")
    done = await import_own(api_database, bob, export.raw)
    assert (done["result"]["rules_created"], done["result"]["rules_matched"]) == (2, 0)
    assert await _rules(bob) == {"SIM expiry": "sim.expiry<+60d", "Warranty": "warranty<today"}
    # Alice's ignore stays with her: Bob's copy of the SIM is found.
    [bobs] = (await bob.ok("GET", RULES))["items"][:1]
    assert (bobs["matching"], bobs["ignored"]) == (1, 0)

    again = await import_own(api_database, bob, export.raw)
    assert (again["result"]["rules_created"], again["result"]["rules_matched"]) == (0, 2)
    assert len(await _rules(bob)) == 2


async def test_a_muted_rule_comes_back_muted(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await _sim_class(alice)
    quiet = await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "sim.expiry<+60d"})
    await alice.ok("PATCH", f"{RULES}/{quiet['id']}", {"muted": True})
    await alice.ok("POST", RULES, {"name": "Warranty", "q": "warranty<today"})

    export = await fetch_export(alice)
    # Only a muted rule says so: an older reader takes the rest as it was.
    assert json.loads(export.file("lists.json"))["maintenance_rules"] == [
        {"name": "SIM expiry", "q": "sim.expiry<+60d", "muted": True},
        {"name": "Warranty", "q": "warranty<today"},
    ]

    bob = await member(api_database, "bob")
    await import_own(api_database, bob, export.raw)
    items = (await bob.ok("GET", RULES))["items"]
    assert {item["name"]: item["muted"] for item in items} == {
        "SIM expiry": True,
        "Warranty": False,
    }


async def test_a_rules_class_that_came_under_another_name_is_named_so(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await _sim_class(alice)
    await alice.ok("POST", RULES, {"name": "SIM expiry", "q": "class:sim sim.expiry<+60d"})
    bob = await member(api_database, "bob")
    # Bob's own class, a name the search reads as Alice's: hers comes as "SIM (2)".
    await _sim_class(bob, name="SIM!", field="PIN", field_type="text")

    await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert await _rules(bob) == {"SIM expiry": "class:sim_2 sim_2.expiry<+60d"}


async def test_a_rule_whose_search_is_too_long_to_rename_its_class_says_so(
    api_database, storage
) -> None:
    """Kept as it was, it names this workspace's own class: the import says
    that, as it does for a list."""

    alice = await member(api_database, "alice")
    await _sim_class(alice)
    plain = {"name": "SIM expiry", "q": "class:sim sim.expiry<+60d"}
    long = {"name": "Long", "q": "class:sim sim.expiry<+60d " + "x" * 472}
    assert len(long["q"]) == 498
    for rule in (plain, long):
        await alice.ok("POST", RULES, rule)
    bob = await member(api_database, "bob")
    await _sim_class(bob, name="SIM!", field="PIN", field_type="text")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    rules = await _rules(bob)
    assert rules["SIM expiry"] == "class:sim_2 sim_2.expiry<+60d"
    assert rules["Long"] == long["q"]
    said = {
        item["message"].split(":")[0]: item["message"]
        for item in done["result"]["warnings"]
        if item["code"] == "rule_class_renamed"
    }
    assert sorted(said) == ["Long", "SIM expiry"]
    assert "too long to rename" in said["Long"]


async def test_a_rule_naming_a_field_that_went_to_imported_extras_follows_it_and_says_so(
    api_database, storage
) -> None:
    """Bob's Server has a text RAM, Alice's a number: hers goes to Imported
    extras, and her rule finds it there. One too long to name it there stays
    as it was, and the import says which field it no longer means."""

    alice = await member(api_database, "alice")
    await _server(alice, "Server", "number", "Eva")
    head = "server.ram>=16 "
    # The rename adds 16 characters: this one fits at 500 as it is, not after.
    long = head + "x" * (500 - len(head))
    for name, q in (("Big", "server.ram>=16"), ("Long", long)):
        await alice.ok("POST", RULES, {"name": name, "q": q})
    bob = await member(api_database, "bob")
    await _server(bob, "server", "text", "Bob's box")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    rules = await _rules(bob)
    assert rules == {"Big": "imported_extras.server_ram>=16", "Long": long}
    said = {
        item["message"].split(":")[0]: item["message"]
        for item in done["result"]["warnings"]
        if item["code"] == "rule_field_moved"
    }
    assert set(said) == {"Big", "Long"}
    assert "server.ram" in said["Long"] and "too long to name it there" in said["Long"]
    assert "too long" not in said["Big"]


async def test_a_rule_too_long_to_follow_a_moved_field_still_follows_its_renamed_class(
    api_database, storage
) -> None:
    """Alice's SIM comes as "SIM (2)", her Server's RAM goes to Imported
    extras. Naming the RAM there would pass 500 characters; the classes' new
    names alone fit, so the rule takes those."""

    alice = await member(api_database, "alice")
    await _sim_class(alice)
    await _server(alice, "Server", "number", "Eva")
    head = "class:sim sim.expiry<+60d server.ram>=16 "
    # The class rename adds 4 characters, the move 16 more.
    q = head + "x" * (490 - len(head))
    await alice.ok("POST", RULES, {"name": "Both", "q": q})
    bob = await member(api_database, "bob")
    await _sim_class(bob, name="SIM!", field="PIN", field_type="text")
    await _server(bob, "server", "text", "Bob's box")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert await _rules(bob) == {"Both": q.replace("sim", "sim_2")}
    said = {
        item["code"]: item["message"]
        for item in done["result"]["warnings"]
        if item["code"] in ("rule_class_renamed", "rule_field_moved")
    }
    assert "names that one" in said["rule_class_renamed"]
    assert "too long to name it there" in said["rule_field_moved"]


async def test_a_rule_naming_a_skipped_choice_says_it_finds_the_one_here(api_database) -> None:
    alice = await member(api_database, "io-skip-rule")
    dave = await member(api_database, "io-skip-rule-dave")
    await alice.ok("POST", "/api/classes", {"name": "Lens", "fields": LENS_FIELDS})
    await _lens(alice, {"Mount": "E"})
    await alice.ok("POST", RULES, {"name": "Sony", "q": "lens.mount:e"})
    fewer = {"name": "Mount", "type": "choice", "options": ["EF", "RF"]}
    await dave.ok("POST", "/api/classes", {"name": "Lens", "fields": [fewer]})

    status, created = await upload_own(dave, (await fetch_export(alice)).raw)
    assert status == 201
    (row,) = [r for r in created["preview"]["additions"] if r["field_name"] == "Mount"]
    choices = {"fields": {row["ref"]: "skip"}}
    await dave.ok("POST", f"/api/imports/{created['id']}/start", {"choices": choices})
    assert await run_queued_import(api_database)
    done = await dave.ok("GET", f"/api/imports/{created['id']}")

    assert await _rules(dave) == {"Sony": "lens.mount:e"}
    said = [w["message"] for w in done["result"]["warnings"] if w["code"] == "rule_field_skipped"]
    assert said == [
        (
            "Sony: it names lens.mount, which was left out: it finds this workspace's own field "
            "of that name"
        )
    ]


async def test_a_rule_that_cannot_be_read_is_left_out_with_a_warning(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Lamp")
    raw = (await fetch_export(alice)).raw
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as old, zipfile.ZipFile(out, "w") as new:
        for name in old.namelist():
            data = old.read(name)
            if name == "lists.json":
                data = json.dumps(
                    {
                        "lists": [],
                        "maintenance_rules": [
                            {"name": "Good", "q": "status:owned"},
                            # Only ``true`` mutes a rule.
                            {"name": "Said false", "q": "status:owned", "muted": "false"},
                            {"name": "Said one", "q": "status:owned", "muted": 1},
                            {"name": "", "q": "status:owned"},
                            {"name": "Two lines", "q": "status:owned\nclass:x"},
                            {"name": "Long", "q": "x" * 501},
                            "not a rule",
                        ],
                    }
                ).encode()
            new.writestr(name, data)

    bob = await member(api_database, "bob")
    status, preview = await upload_own(bob, out.getvalue())
    assert status == 201, preview
    assert "rule_left_out" in {item["code"] for item in preview["preview"]["warnings"]}
    await import_own(api_database, bob, out.getvalue())

    items = (await bob.ok("GET", RULES))["items"]
    assert {item["name"]: (item["q"], item["muted"]) for item in items} == {
        "Good": ("status:owned", False),
        "Said false": ("status:owned", False),
        "Said one": ("status:owned", False),
    }


async def test_a_part_of_the_workspace_carries_no_rules(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    await alice.ok("POST", RULES, {"name": "Owned", "q": "status:owned"})

    export = await fetch_export(alice, f"/api/things/{lamp['id']}/export")
    assert "lists.json" not in export.names()


async def test_a_rule_comparing_with_a_class_field_brings_that_class_named_as_it_came(
    api_database, storage
) -> None:
    """``quantity<consumable.keep`` names Consumable only in its value: the
    export carries the class though no Thing has it, and the import names it
    as it came."""

    alice = await member(api_database, "alice")
    await _sim_class(alice, name="Consumable", field="Keep", field_type="number")
    await alice.ok("POST", RULES, {"name": "Low stock", "q": "quantity<consumable.keep"})
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    # Carol's own class, a name the search reads as Alice's: hers comes as "Consumable (2)".
    await _sim_class(carol, name="Consumable!", field="Shop", field_type="text")
    export = (await fetch_export(alice)).raw

    await import_own(api_database, bob, export)
    await import_own(api_database, carol, export)

    assert await _rules(bob) == {"Low stock": "quantity<consumable.keep"}
    [bobs] = (await bob.ok("GET", RULES))["items"]
    assert bobs["problem"] is None
    assert await _rules(carol) == {"Low stock": "quantity<consumable_2.keep"}


async def test_a_rule_comparing_with_a_field_that_went_to_imported_extras_follows_it(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await _server(alice, "Server", "number", "Eva")
    await alice.ok("POST", RULES, {"name": "Few", "q": "quantity<server.ram"})
    bob = await member(api_database, "bob")
    await _server(bob, "server", "text", "Bob's box")

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert await _rules(bob) == {"Few": "quantity<imported_extras.server_ram"}
    assert [item["code"] for item in done["result"]["warnings"]].count("rule_field_moved") == 1
