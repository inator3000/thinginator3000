"""A class, a field or a list renamed: every search the workspace keeps that
names it goes on finding the same Things, under the new name.

Rules, dynamic lists (with their columns and sort), dashboard cards and tiles
and the Things page's default search. A search is read as a search, so a class
whose name begins with the renamed one's, and the same word as plain text,
stay as they are.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from tests.databases import database_bundle
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

RULES = "/api/maintenance/rules"


async def _class(who: Member, name: str, *fields: tuple[str, str]) -> dict:
    return await who.ok(
        "POST",
        "/api/classes",
        {"name": name, "fields": [{"name": field, "type": kind} for field, kind in fields]},
    )


async def _rename(who: Member, cls: dict, name: str | None = None, **fields: str) -> dict:
    """The class saved under ``name``, its fields under the names of ``fields``."""

    read = await who.ok("GET", f"/api/classes/{cls['id']}")
    return await who.edit_class_ok(
        f"/api/classes/{cls['id']}",
        {
            "name": name or read["name"],
            "fields": [
                {
                    "id": item["id"],
                    "name": fields.get(item["name"], item["name"]),
                    "type": item["type"],
                }
                for item in read["fields"]
            ],
        },
    )


async def _sims(who: Member) -> dict:
    return await _class(who, "SIM", ("Expiry", "date"), ("Cost", "number"), ("Keep", "number"))


async def _rule(who: Member, q: str) -> str:
    return (await who.ok("POST", RULES, {"name": q[:80], "q": q}))["id"]


async def _read(who: Member, rule_id: str) -> tuple[str, dict | None]:
    rule = await who.ok("GET", f"{RULES}/{rule_id}")
    return rule["q"], rule["problem"]


@pytest.mark.parametrize(
    ("saved", "after"),
    [
        ("class:SIM sim.expiry<+60d", "class:Cards cards.expiry<+60d"),
        ('class:"sim" -SIM.Expiry:*', 'class:"Cards" -cards.Expiry:*'),
        ("(class:sim|sim_tray OR !sim.cost)", "(class:Cards|sim_tray OR !cards.cost)"),
        ("sim_tray.depth>1 class:sim", "sim_tray.depth>1 class:Cards"),
        ("quantity<sim.keep", "quantity<cards.keep"),
        (
            "sum(sim.cost)>5 sort:total(sim.cost):desc",
            "sum(cards.cost)>5 sort:total(cards.cost):desc",
        ),
        ('class:SIM sort:"sim.cost:desc"', 'class:Cards sort:"cards.cost:desc"'),
        # The word itself, in quotes or not, is text, and so is a value.
        ('class:SIM sim "sim.expiry" name:sim', 'class:Cards sim "sim.expiry" name:sim'),
    ],
)
async def test_a_rule_names_a_renamed_class_by_its_new_name(
    api_database, saved: str, after: str
) -> None:
    alice = await member(api_database, "rename-class")
    sims = await _sims(alice)
    await _class(alice, "SIM tray", ("Depth", "number"))
    rule = await _rule(alice, saved)
    await _rename(alice, sims, "Cards")
    assert await _read(alice, rule) == (after, None)


@pytest.mark.parametrize(
    ("saved", "after"),
    [
        ("class:SIM", 'class:"Phone cards (2)"'),
        ("sim.expiry<today", "phone_cards_2.expiry<today"),
        ("class:SIM|tray", "class:phone_cards_2|tray"),
    ],
)
async def test_a_name_of_several_words_is_written_as_the_search_writes_it(
    api_database, saved: str, after: str
) -> None:
    alice = await member(api_database, "rename-words")
    sims = await _sims(alice)
    await _class(alice, "Tray")
    rule = await _rule(alice, saved)
    await _rename(alice, sims, "Phone cards (2)")
    assert await _read(alice, rule) == (after, None)


async def test_two_fields_that_swap_names_swap_in_the_search(api_database) -> None:
    alice = await member(api_database, "rename-swap")
    sims = await _sims(alice)
    rule = await _rule(alice, "sim.cost>1 sim.keep<5")
    await _rename(alice, sims, None, Cost="Keep", Keep="Cost")
    assert await _read(alice, rule) == ("sim.keep>1 sim.cost<5", None)


async def test_a_rule_goes_on_finding_its_things_after_a_rename(api_database) -> None:
    alice = await member(api_database, "rename-finds")
    sims = await _sims(alice)
    expiry = sims["fields"][0]["id"]
    await alice.thing(
        "Old card",
        class_ids=[sims["id"]],
        field_values=[{"field_id": expiry, "value": "2020-01-01"}],
    )
    rule = await _rule(alice, "class:SIM sim.expiry<today")
    await _rename(alice, sims, "Cards", Expiry="Runs out")
    found = await alice.ok("GET", f"{RULES}/{rule}/things")
    assert [item["thing"]["name"] for item in found["items"]] == ["Old card"]


async def test_lists_and_dashboards_follow_a_renamed_class_and_field(api_database) -> None:
    alice = await member(api_database, "rename-all")
    sims = await _sims(alice)
    the_list = await alice.ok(
        "POST",
        "/api/lists",
        {
            "name": "Cards to renew",
            "kind": "dynamic",
            "q": "class:SIM sim.expiry<+60d",
            "view": "table",
            "columns": ["name", "sim.expiry", "sum(sim.cost)"],
            "pins": ["sim.expiry"],
            "sort": "field",
            "sort_field": "sim.expiry",
        },
    )
    home = (await alice.ok("GET", "/api/dashboards"))["dashboards"][0]["id"]
    card = await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": "class:SIM", "aggregate": "sum", "field": "sim.cost"},
    )
    group = await alice.ok(
        "POST",
        f"/api/dashboards/{home}/groups",
        {
            "tiles": [
                {
                    "label": "Cost",
                    "query": "class:SIM",
                    "aggregate": "sum",
                    "field": "sim.cost",
                    "note": "{n} soon",
                    "note_query": "sim.expiry<+30d",
                }
            ]
        },
    )
    space = await personal_id(alice)
    await alice.ok(
        "PUT", f"/api/workspaces/{space}/default-search", {"default_search": "-class:SIM"}
    )

    await _rename(alice, sims, "Cards", Expiry="Runs out")

    now = await alice.ok("GET", f"/api/lists/{the_list['id']}")
    assert now["q"] == "class:Cards cards.runs_out<+60d"
    assert now["columns"] == ["name", "cards.runs_out", "sum(cards.cost)"]
    assert (now["pins"], now["sort_field"]) == (["cards.runs_out"], "cards.runs_out")
    cards = {
        one["id"]: one for one in (await alice.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    }
    assert (cards[card["id"]]["query"], cards[card["id"]]["field"]) == ("class:Cards", "cards.cost")
    (tile,) = cards[group["id"]]["tiles"]
    assert (tile["query"], tile["field"], tile["note_query"]) == (
        "class:Cards",
        "cards.cost",
        "cards.runs_out<+30d",
    )
    assert (await alice.ok("GET", "/api/settings"))["default_search"] == "-class:Cards"


async def test_a_field_added_to_a_built_in_class_is_followed_too(api_database) -> None:
    alice = await member(api_database, "rename-details")
    await alice.edit_class_ok(
        "/api/classes/builtin/details", {"fields": [{"name": "Firmware", "type": "text"}]}
    )
    rule = await _rule(alice, "details.firmware:1.0 details.manufacturer:acme")
    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]
    details = next(item for item in items if item["key"] == "details")
    (firmware,) = details["custom_fields"]
    await alice.edit_class_ok(
        "/api/classes/builtin/details",
        {"fields": [{"id": firmware["id"], "name": "Boot ROM", "type": "text"}]},
    )
    assert await _read(alice, rule) == ("details.boot_rom:1.0 details.manufacturer:acme", None)


@pytest.mark.parametrize(
    ("saved", "name", "after"),
    [
        ("list:Tools", "Kit", "list:Kit"),
        ('-list:"tools"', 'My "best" kit', '-list:"My \\"best\\" kit"'),
        ("list:tools|spares", "Kit", "list:Kit|spares"),
        ("-list:tools|spares", "Hand tools", '-(list:"Hand tools" OR list:spares)'),
        ('list:"Tools old" list:tools', "Kit", 'list:"Tools old" list:Kit'),
    ],
)
async def test_a_renamed_list_is_named_by_its_new_name(
    api_database, saved: str, name: str, after: str
) -> None:
    alice = await member(api_database, "rename-list")
    tools = await alice.ok("POST", "/api/lists", {"name": "Tools", "kind": "static"})
    for other in ("Spares", "Tools old"):
        await alice.ok("POST", "/api/lists", {"name": other, "kind": "static"})
    rule = await _rule(alice, saved)
    await alice.ok("PATCH", f"/api/lists/{tools['id']}", {"name": name})
    assert await _read(alice, rule) == (after, None)


async def test_a_rename_reaches_no_other_workspace(api_database) -> None:
    alice = await member(api_database, "rename-here")
    bob = await member(api_database, "rename-there")
    sims = await _sims(alice)
    await _sims(bob)
    rule = await _rule(bob, "class:SIM sim.expiry<today")
    await _rename(alice, sims, "Cards", Expiry="Runs out")
    assert await _read(bob, rule) == ("class:SIM sim.expiry<today", None)


async def test_a_search_with_no_room_for_the_new_name_stays_and_says_so(api_database) -> None:
    alice = await member(api_database, "rename-long")
    sims = await _sims(alice)
    text = "class:SIM " + "x" * 485
    rule = await _rule(alice, text)
    await _rename(alice, sims, "A much longer name than it had")
    q, problem = await _read(alice, rule)
    assert (q, problem["message"]) == (text, 'There is no class "SIM"')


async def test_a_save_that_renames_nothing_leaves_the_searches_alone(api_database) -> None:
    alice = await member(api_database, "rename-none")
    sims = await _sims(alice)
    # Any case and punctuation is the same name to the search.
    rule = await _rule(alice, "class:SIM SIM.expiry<today")
    before = await alice.ok("GET", f"{RULES}/{rule}")
    await _rename(alice, sims, "Sim")
    assert await alice.ok("GET", f"{RULES}/{rule}") == before


@pytest.mark.parametrize("how", ["made", "edited"])
async def test_a_list_saved_while_its_class_is_renamed_takes_the_new_name(
    postgres_schema_database: str, monkeypatch, how: str
) -> None:
    # The rename arrives while the list's search is being checked: it waits
    # for the list, or it would not see the search it has to change.
    from app.application.lists import commands

    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "rename-race")
        sims = await _sims(alice)
        old = await alice.ok("POST", "/api/lists", {"name": "Old", "kind": "dynamic"})
        renames: list[asyncio.Task] = []
        check = commands._check_search

        async def renamed_meanwhile(*given) -> None:
            monkeypatch.setattr(commands, "_check_search", check)
            renames.append(asyncio.create_task(_rename(alice, sims, "Cards")))
            await asyncio.wait(renames, timeout=1.5)
            await check(*given)

        monkeypatch.setattr(commands, "_check_search", renamed_meanwhile)
        if how == "made":
            saved = await alice.ok(
                "POST", "/api/lists", {"name": "SIMs", "kind": "dynamic", "q": "class:SIM"}
            )
        else:
            saved = await alice.ok("PATCH", f"/api/lists/{old['id']}", {"q": "class:SIM"})
        await renames[0]
        now = await alice.ok("GET", f"/api/lists/{saved['id']}")
        assert now["q"] == "class:Cards"
