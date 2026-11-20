"""A dashboard page as JSON: exported, saved whole from Edit JSON (all of it
or nothing) and imported as a new page; problems named where they are; who
may do which.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import json
import re
from uuid import UUID

import pytest
from sqlalchemy import select

from db.models import DashboardCard
from tests.test_dashboard_cards import _card, _home, _servers
from tests.test_lists_api import _joined
from tests.things_support import Read, member

pytestmark = pytest.mark.asyncio

UUID_TEXT = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


async def _definition(who, dashboard_id: str) -> Read:
    return await who.read(f"/api/dashboards/{dashboard_id}/definition")


async def _furnished(alice) -> str:
    """Home with a card of each kind besides its own: a sum by a class field
    over a list, a group with a note count, a chart; one built-in hidden, one
    card moved across the row."""

    home = await _home(alice)
    await _servers(alice)
    await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": 'list:"Servers"', "aggregate": "sum", "field": "server.ram", "title": "RAM"},
    )
    await alice.ok(
        "POST",
        f"/api/dashboards/{home}/groups",
        {
            "title": "Lab",
            "tiles": [
                {"label": "Servers", "query": "class:server"},
                {
                    "label": "New",
                    "query": "-is:place",
                    "tone": "brand",
                    "note": "+{n} today",
                    "note_query": "added>-1d",
                },
            ],
        },
    )
    await alice.ok(
        "POST",
        f"/api/dashboards/{home}/charts",
        {"query": "", "aggregate": "sum", "field": "price", "step": "week", "steps": 8},
    )
    cards = (await alice.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    layout = [
        {
            "key": card["key"],
            "column": "narrow" if card["title"] == "Places" else card["column"],
            "span": "row" if card["title"] == "Recently added" else card["span"],
            "hidden": card["title"] == "Classes",
        }
        for card in cards
    ]
    await alice.ok("PUT", f"/api/dashboards/{home}/layout", {"cards": layout})
    return home


def _unkeyed(cards: list[dict]) -> list[dict]:
    """The cards without their ids, which a new page's cards do not share."""

    return [
        {k: v for k, v in card.items() if k not in ("key", "id")}
        | {"tiles": [{k: v for k, v in t.items() if k != "id"} for t in card["tiles"] or []]}
        for card in cards
    ]


async def test_an_exported_page_imports_as_the_same_page(api_database) -> None:
    alice = await member(api_database, "def-trip")
    home = await _furnished(alice)
    exported = await _definition(alice, home)
    # No "version": the file is its name and cards.
    assert list(exported) == ["name", "cards"] and exported["name"] == "Home"
    # The built-in cards are query cards of their format, as any other.
    assert [card["kind"] for card in exported["cards"]] == [
        "group",
        *["query"] * 8,
        "group",
        "chart",
    ]
    assert [card["aggregate"] for card in exported["cards"][1:8]] == [
        "tiles",
        "places",
        "sum",
        "warranty",
        "due",
        "missing",
        "classes",
    ]
    # Lists and fields go by name; no id of anything in the workspace is in it.
    assert exported["cards"][8]["query"] == 'list:"Servers"'
    assert not UUID_TEXT.search(json.dumps(exported))

    made = await alice.ok(
        "POST", "/api/dashboards/import", {"scope": "personal", "definition": exported}
    )
    assert (made["name"], made["scope"], made["can_edit"]) == ("Home", "personal", True)
    assert made["id"] != home
    assert await _definition(alice, made["id"]) == exported
    # The cards come out as Home's do, figures and all.
    before = (await alice.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    after = (await alice.ok("GET", f"/api/dashboards/{made['id']}/cards"))["cards"]
    assert _unkeyed(after) == _unkeyed(before)


async def test_an_import_adds_a_page_and_changes_none_there_is(api_database) -> None:
    alice = await member(api_database, "def-new")
    home = await _home(alice)
    exported = await _definition(alice, home)
    for _ in range(2):
        await alice.ok(
            "POST", "/api/dashboards/import", {"scope": "shared", "definition": exported}
        )
    listed = await alice.ok("GET", "/api/dashboards")
    assert [(one["name"], one["scope"]) for one in listed["dashboards"]] == [("Home", "shared")] * 3
    assert await _definition(alice, home) == exported


async def test_edit_json_saves_the_name_and_every_card_at_once(api_database) -> None:
    alice = await member(api_database, "def-save")
    home = await _home(alice)
    saved = await alice.ok(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {
            "read_digest": (await _definition(alice, home)).digest,
            "definition": {
                "name": "  Overview ",
                "cards": [
                    {
                        "kind": "query",
                        "query": "status:owned",
                        "aggregate": "due",
                        "top_n": 8,
                        "title": "Maintenance due",
                    },
                    {
                        "kind": "query",
                        "query": "status:wanted",
                        "aggregate": "count",
                        "hidden": True,
                    },
                ],
            },
        },
    )
    assert saved["dashboard"]["name"] == "Overview"
    assert [
        (card["kind"], card["title"], card["query"], card["aggregate"], card["hidden"])
        for card in saved["cards"]
    ] == [
        ("query", "Maintenance due", "status:owned", "due", False),
        ("query", "Things", "status:wanted", "count", True),
    ]
    # The rest went.
    cards = (await alice.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    assert [card["id"] for card in cards] == [card["id"] for card in saved["cards"]]
    listed = await alice.ok("GET", "/api/dashboards")
    assert listed["dashboards"][0]["name"] == "Overview"


async def test_a_page_changed_after_it_was_read_is_not_overwritten(api_database) -> None:
    alice = await member(api_database, "def-stale")
    home = await _home(alice)
    read = await _definition(alice, home)
    editor = await _joined(api_database, alice, "def-stalee", "editor")
    status, added = await editor(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": "tag:lab", "aggregate": "count", "title": "Editor's"},
    )
    assert status == 201, added

    status, reply, _ = await alice.call(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {"read_digest": read.digest, "definition": {**read, "name": "Mine"}},
    )
    assert status == 409 and reply["detail"]["code"] == "dashboard.definition_stale"
    now = await _definition(alice, home)
    assert now["name"] == read["name"]
    assert "Editor's" in [card.get("title") for card in now["cards"]]
    # Read again, the same edit is saved.
    saved = await alice.ok(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {"read_digest": now.digest, "definition": {**now, "name": "Mine"}},
    )
    assert saved["dashboard"]["name"] == "Mine"
    assert "Editor's" in [card["title"] for card in saved["cards"]]


async def test_a_save_keeps_the_list_a_card_was_made_from(api_database) -> None:
    """0030 makes a list card a query card of ``list:"<name>"`` and keeps its
    ``list_id`` so that its downgrade can make it a list card again: a Save
    that leaves the card's search as it was keeps it."""

    alice = await member(api_database, "def-list")
    servers = await _servers(alice)
    home = await _home(alice)
    from_list = await _card(alice, 'list:"Servers"', "count", title="Servers")
    async with api_database.session_factory() as db:
        (await db.get(DashboardCard, UUID(from_list["id"]))).list_id = UUID(servers["id"])
        await db.commit()

    read = await _definition(alice, home)
    await alice.ok(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {"read_digest": read.digest, "definition": read},
    )
    async with api_database.session_factory() as db:
        kept = (
            await db.execute(
                select(DashboardCard.query, DashboardCard.list_id).where(
                    DashboardCard.dashboard_id == UUID(home), DashboardCard.kind == "query"
                )
            )
        ).all()
    assert [tuple(row) for row in kept if row.list_id] == [('list:"Servers"', UUID(servers["id"]))]


async def test_a_definition_that_does_not_hold_is_refused_where_it_is_and_saves_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "def-bad")
    home = await _home(alice)
    before = await _definition(alice, home)

    async def refused(body: dict) -> list[tuple[tuple, str]]:
        status, reply, _ = await alice.call(
            "PUT",
            f"/api/dashboards/{home}/definition",
            {"read_digest": before.digest, "definition": body},
        )
        assert status == 422, reply
        return [(tuple(one["loc"]), one["msg"]) for one in reply["detail"]]

    page = {"name": "Home"}
    # Every search and field that does not hold, in the definition's order.
    problems = await refused(
        {
            **page,
            "cards": [
                {"kind": "query", "query": "tag:lab", "aggregate": "count"},
                {"kind": "query", "query": 'name:"lamp', "aggregate": "sum", "field": "gpu.vram"},
                {
                    "kind": "group",
                    "tiles": [
                        {"label": "A", "query": "is:place"},
                        {"label": "B", "query": "bought>soon", "note": "{n}", "note_query": "("},
                    ],
                },
                {"kind": "chart", "query": 'list:"Gone"'},
            ],
        }
    )
    assert [loc for loc, _msg in problems] == [
        ("body", "definition", "cards", 1, "field"),
        ("body", "definition", "cards", 1, "query"),
        ("body", "definition", "cards", 2, "tiles", 1, "note_query"),
        ("body", "definition", "cards", 2, "tiles", 1, "query"),
        ("body", "definition", "cards", 3, "query"),
    ]
    assert "price or a number field" in problems[0][1]
    assert "Gone" in problems[4][1]

    # Its shape: an unknown key ("version" is one: the file has none), a
    # built-in card, a card without a kind, too many cards.
    loc, msg = (await refused({**page, "cards": [], "colour": "red"}))[0]
    assert loc == ("body", "definition", "colour") and "xtra" in msg
    loc, msg = (await refused({**page, "version": 2, "cards": []}))[0]
    assert loc == ("body", "definition", "version") and "xtra" in msg
    builtin = {"kind": "builtin", "builtin_key": "places"}
    loc, _msg = (await refused({**page, "cards": [builtin]}))[0]
    assert loc == ("body", "definition", "cards", 0)
    loc, _msg = (await refused({**page, "cards": [{"query": "", "aggregate": "count"}]}))[0]
    assert loc == ("body", "definition", "cards", 0)
    count = {"kind": "query", "query": "", "aggregate": "count"}
    loc, _msg = (await refused({**page, "cards": [count] * 25}))[0]
    assert loc == ("body", "definition", "cards")

    assert await _definition(alice, home) == before


async def test_an_import_names_its_problems_under_definition(api_database) -> None:
    alice = await member(api_database, "def-bad-import")
    await _home(alice)
    status, reply, _ = await alice.call(
        "POST",
        "/api/dashboards/import",
        {
            "definition": {
                "name": "Lab",
                "cards": [{"kind": "query", "query": 'list:"Servers"', "aggregate": "count"}],
            }
        },
    )
    assert status == 422
    # The list is not here: the card naming it is.
    assert [tuple(one["loc"]) for one in reply["detail"]] == [
        ("body", "definition", "cards", 0, "query")
    ]
    listed = await alice.ok("GET", "/api/dashboards")
    assert [one["name"] for one in listed["dashboards"]] == ["Home"]


async def test_who_may_export_save_and_import(api_database) -> None:
    alice = await member(api_database, "def-roles")
    home = await _home(alice)
    exported = await _definition(alice, home)
    secret = await alice.ok("POST", "/api/dashboards", {"name": "Alice only"})
    viewer = await _joined(api_database, alice, "def-rolesv", "viewer")

    # A viewer reads a shared page's definition, but saves none and imports none shared.
    body = await viewer.read(f"/api/dashboards/{home}/definition")
    assert body == exported and body.digest == exported.digest
    unchanged = {"read_digest": exported.digest, "definition": exported}
    status, reply = await viewer("PUT", f"/api/dashboards/{home}/definition", unchanged)
    assert status == 403 and reply["detail"]["code"] == "workspace.editor_required"
    status, reply = await viewer(
        "POST", "/api/dashboards/import", {"scope": "shared", "definition": exported}
    )
    assert status == 403 and reply["detail"]["code"] == "workspace.editor_required"
    # Their own page they import and save; another member's own is none of theirs.
    status, own = await viewer(
        "POST", "/api/dashboards/import", {"scope": "personal", "definition": exported}
    )
    assert status == 201 and own["scope"] == "personal"
    mine = await viewer.read(f"/api/dashboards/{own['id']}/definition")
    status, _saved = await viewer(
        "PUT",
        f"/api/dashboards/{own['id']}/definition",
        {"read_digest": mine.digest, "definition": {**mine, "name": "Mine"}},
    )
    assert status == 200
    for method, payload in (("GET", None), ("PUT", unchanged)):
        status, reply = await viewer(method, f"/api/dashboards/{secret['id']}/definition", payload)
        assert status == 404, method
    assert await _definition(alice, home) == exported
