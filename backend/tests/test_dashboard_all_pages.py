"""All of a member's pages as one JSON: exported, imported as new pages,
and saved whole from Edit all pages (names, order, cards, new and deleted
pages at once, or nothing); deletions only as confirmed; a viewer's file
holds their own pages only.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

import pytest

from app.application.dashboard import all_pages
from app.contracts.dashboard import DashboardDefinitionSaveIn, DashboardsDefinitionSaveIn
from app.contracts.json_bounds import max_json_length
from tests.app_http import app_request_raw
from tests.test_dashboard_cards import _home, _servers
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ALL = "/api/dashboards/definition"
EDITABLE = f"{ALL}?editable=true"

COUNT = {"kind": "query", "query": "status:owned", "aggregate": "count", "title": "Owned"}
# Export all pages of a workspace with Home and Buy it, ten cards on Home
# (a group and a chart among them): a file as Export writes it, without ids,
# and without the "version" line an earlier export had.
EXPORTED = json.loads(
    (Path(__file__).parent / "fixtures" / "all-pages.dashboard.json").read_text("utf-8")
)


def _page(name: str, scope: str, cards: list[dict], id_: str | None = None) -> dict:
    return {"id": id_, "name": name, "scope": scope, "cards": cards}


def _plan(file: dict, mode: str = "add", scope: str | None = None) -> dict:
    """Import's body: every page of ``file`` planned alike (``scope`` none:
    each in the file's)."""

    step = {"mode": mode} if scope is None else {"mode": mode, "scope": scope}
    return {"definition": file, "pages": [{"index": i, **step} for i in range(len(file["pages"]))]}


IMPORT = "/api/dashboards/import-pages"


def _shape(definition: dict) -> list[tuple]:
    """Each page's name, scope and card titles, in order."""

    return [
        (page["name"], page["scope"], [card["title"] for card in page["cards"]])
        for page in definition["pages"]
    ]


async def _save(who, read: dict, pages: list[dict], delete: list[str] | None = None):
    return await who.call(
        "PUT",
        ALL,
        {"read_digest": read.digest, "definition": {"pages": pages}, "delete": delete or []},
    )


async def _pages(alice) -> tuple[str, str]:
    """Home (shared) and Mine (alice's own, one card)."""

    home = await _home(alice)
    mine = await alice.ok("POST", "/api/dashboards", {"name": "Mine", "scope": "personal"})
    await alice.ok("POST", f"/api/dashboards/{mine['id']}/cards", COUNT)
    return home, mine["id"]


async def test_all_pages_export_and_import_as_new_pages_of_the_same_content(api_database) -> None:
    alice = await member(api_database, "all-trip")
    home, mine = await _pages(alice)
    await _servers(alice)
    await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": 'list:"Servers"', "aggregate": "sum", "field": "server.ram", "title": "RAM"},
    )
    exported = await alice.ok("GET", ALL)
    assert list(exported) == ["pages"]
    assert [(page["id"], page["name"], page["scope"]) for page in exported["pages"]] == [
        (home, "Home", "shared"),
        (mine, "Mine", "personal"),
    ]
    # Each page is that page's own definition, with its scope and id.
    for page in exported["pages"]:
        one = await alice.ok("GET", f"/api/dashboards/{page['id']}/definition")
        assert {"name": page["name"], "cards": page["cards"]} == one

    made = await alice.call("POST", IMPORT, _plan(exported))
    assert made[0] == 201, made
    listed = made[1]["dashboards"]
    assert [(one["name"], one["scope"]) for one in listed] == [
        ("Home", "shared"),
        ("Home", "shared"),
        ("Mine", "personal"),
        ("Mine", "personal"),
    ]
    # The ids in the file are not read: the pages there are as they were,
    # and the new ones hold the same cards.
    after = await alice.ok("GET", ALL)
    assert [page["id"] for page in after["pages"]][0::2] == [home, mine]
    assert [{**page, "id": None} for page in after["pages"][0::2]] == [
        {**page, "id": None} for page in after["pages"][1::2]
    ]
    assert after["pages"][0::2] == exported["pages"]


async def test_an_all_pages_import_can_make_every_page_the_members_own(api_database) -> None:
    alice = await member(api_database, "all-own")
    await _pages(alice)
    exported = await alice.ok("GET", ALL)
    await alice.ok("POST", IMPORT, _plan(exported, scope="personal"))
    listed = (await alice.ok("GET", "/api/dashboards"))["dashboards"]
    assert [(one["name"], one["scope"]) for one in listed] == [
        ("Home", "shared"),
        ("Mine", "personal"),
        ("Home", "personal"),
        ("Mine", "personal"),
    ]


async def test_edit_all_saves_names_order_cards_and_new_pages_at_once(api_database) -> None:
    alice = await member(api_database, "all-save")
    home, mine = await _pages(alice)
    office = (await alice.ok("POST", "/api/dashboards", {"name": "Office", "scope": "shared"}))[
        "id"
    ]
    read = await alice.read(EDITABLE)
    pages = {page["id"]: page for page in read["pages"]}
    kept_cards = (await alice.ok("GET", f"/api/dashboards/{mine}/cards"))["cards"]

    status, saved, _ = await _save(
        alice,
        read,
        [
            # Office first, renamed and given a card; Home after it as it was.
            _page("Desk", "shared", [COUNT], office),
            pages[home],
            # Mine made shared, last of the shared pages.
            {**pages[mine], "scope": "shared"},
            # A new page of alice's own.
            _page("Wishes", "personal", [{**COUNT, "query": "status:wanted", "title": "Wanted"}]),
        ],
    )
    assert status == 200, saved
    assert [(one["name"], one["scope"]) for one in saved["dashboards"]] == [
        ("Desk", "shared"),
        ("Home", "shared"),
        ("Mine", "shared"),
        ("Wishes", "personal"),
    ]
    now = await alice.read(EDITABLE)
    assert _shape(now)[0] == ("Desk", "shared", ["Owned"])
    assert now["pages"][1] == pages[home]
    assert _shape(now)[3] == ("Wishes", "personal", ["Wanted"])
    # A page whose cards are as they were keeps them, ids and all.
    assert (await alice.ok("GET", f"/api/dashboards/{mine}/cards"))["cards"] == kept_cards


async def test_a_card_that_stopped_reading_blocks_no_other_page(api_database) -> None:
    alice = await member(api_database, "all-dead-list")
    home, mine = await _pages(alice)
    tools = await alice.ok("POST", "/api/lists", {"name": "Tools", "q": "drill"})
    await alice.ok(
        "POST", f"/api/dashboards/{home}/cards", {**COUNT, "query": 'list:"Tools"', "title": "T"}
    )
    await alice.ok("DELETE", f"/api/lists/{tools['id']}")
    read = await alice.read(EDITABLE)
    pages = {page["id"]: page for page in read["pages"]}

    # Another page renamed, Home left as it is: saved.
    status, saved, _ = await _save(alice, read, [pages[home], {**pages[mine], "name": "Renamed"}])
    assert status == 200, saved
    assert [one["name"] for one in saved["dashboards"]] == ["Home", "Renamed"]

    # Home's cards changed while that card still names the deleted list: refused there.
    read = await alice.read(EDITABLE)
    pages = {page["id"]: page for page in read["pages"]}
    changed = {**pages[home], "cards": [*pages[home]["cards"], COUNT]}
    status, body, _ = await _save(alice, read, [changed, pages[mine]])
    assert status == 422
    assert any('There is no list "Tools"' in item["msg"] for item in body["detail"])


async def test_a_page_left_out_is_deleted_only_when_delete_names_it(api_database) -> None:
    alice = await member(api_database, "all-del")
    home, mine = await _pages(alice)
    read = await alice.read(EDITABLE)
    keep = [page for page in read["pages"] if page["id"] == home]

    status, reply, _ = await _save(alice, read, keep)
    assert status == 422, reply
    assert [(item["loc"], item["msg"]) for item in reply["detail"]] == [
        (["body", "delete"], "Saving deletes “Mine”: name exactly those pages in delete")
    ]
    assert await alice.read(EDITABLE) == read
    # Naming a page that stays is no confirmation either.
    status, reply, _ = await _save(alice, read, keep, [mine, home])
    assert status == 422 and reply["detail"][0]["loc"] == ["body", "delete"]

    status, saved, _ = await _save(alice, read, keep, [mine])
    assert status == 200, saved
    assert [one["id"] for one in saved["dashboards"]] == [home]
    status, _gone, _ = await alice.call("GET", f"/api/dashboards/{mine}/definition")
    assert status == 404


async def test_problems_are_named_by_page_and_nothing_is_saved(api_database) -> None:
    alice = await member(api_database, "all-bad")
    _home, _mine = await _pages(alice)
    read = await alice.read(EDITABLE)
    home_page, mine_page = read["pages"]
    status, reply, _ = await _save(
        alice,
        read,
        [
            {**home_page, "name": "Renamed"},
            {
                **mine_page,
                "cards": [
                    {**COUNT, "query": 'list:"Nowhere"'},
                    {**COUNT, "aggregate": "sum", "field": "nope.x"},
                ],
            },
        ],
    )
    assert status == 422, reply
    locs = [item["loc"] for item in reply["detail"]]
    assert ["body", "definition", "pages", 1, "cards", 0, "query"] in locs
    assert ["body", "definition", "pages", 1, "cards", 1, "field"] in locs
    assert await alice.read(EDITABLE) == read


async def test_the_workspace_keeps_one_shared_page(api_database) -> None:
    alice = await member(api_database, "all-last")
    home, _mine = await _pages(alice)
    read = await alice.read(EDITABLE)
    status, reply, _ = await _save(alice, read, [read["pages"][1]], [home])
    assert status == 422, reply
    assert (["body", "definition", "pages"], "The workspace keeps one shared page") in [
        (item["loc"], item["msg"]) for item in reply["detail"]
    ]
    # Nor may a shared page become one's own.
    status, reply, _ = await _save(
        alice, read, [{**read["pages"][0], "scope": "personal"}, read["pages"][1]]
    )
    assert status == 422
    assert (["body", "definition", "pages", 0, "scope"], "A shared page stays shared") in [
        (item["loc"], item["msg"]) for item in reply["detail"]
    ]


async def test_pages_changed_after_they_were_read_are_not_overwritten(api_database) -> None:
    alice = await member(api_database, "all-stale")
    home, _mine = await _pages(alice)
    read = await alice.read(EDITABLE)
    editor = await _joined(api_database, alice, "all-stalee", "editor")
    status, added = await editor("POST", f"/api/dashboards/{home}/cards", COUNT)
    assert status == 201, added

    status, reply, _ = await _save(
        alice, read, [{**page, "name": f"{page['name']}!"} for page in read["pages"]]
    )
    assert status == 409, reply
    assert reply["detail"]["code"] == "dashboard.definition_stale"
    names = [one["name"] for one in (await alice.ok("GET", "/api/dashboards"))["dashboards"]]
    assert names == ["Home", "Mine"]


async def test_a_viewer_edits_only_their_own_pages(api_database) -> None:
    alice = await member(api_database, "all-roles")
    home, mine = await _pages(alice)
    viewer = await _joined(api_database, alice, "all-rolesv", "viewer")
    status, own = await viewer("POST", "/api/dashboards", {"name": "Notes", "scope": "personal"})
    assert status == 201, own

    # Export holds what they see; Edit all pages only what they may change.
    status, seen = await viewer("GET", ALL)
    assert status == 200 and [page["name"] for page in seen["pages"]] == ["Home", "Notes"]
    read = await viewer.read(EDITABLE)
    assert [page["id"] for page in read["pages"]] == [own["id"]]

    payload = {"read_digest": read.digest, "delete": []}
    # A shared page given back, by its id or as a new shared one, is refused at that page.
    status, reply = await viewer(
        "PUT",
        ALL,
        {**payload, "definition": {"pages": [*read["pages"], seen["pages"][0]]}},
    )
    assert status == 422, reply
    assert (
        ["body", "definition", "pages", 1, "id"],
        "Shared pages are read-only for viewers: leave this page out",
    ) in [(item["loc"], item["msg"]) for item in reply["detail"]]
    status, reply = await viewer(
        "PUT",
        ALL,
        {
            **payload,
            "definition": {
                "pages": [*read["pages"], _page("Mine too", "shared", [])],
            },
        },
    )
    assert status == 422, reply
    assert (
        ["body", "definition", "pages", 1, "scope"],
        "Only owners and editors add shared pages",
    ) in [(item["loc"], item["msg"]) for item in reply["detail"]]
    # Their own pages save; the shared ones stay as they are.
    shared_before = await alice.ok("GET", f"/api/dashboards/{home}/definition")
    status, saved = await viewer(
        "PUT",
        ALL,
        {
            **payload,
            "definition": {
                "pages": [_page("Later", "personal", [COUNT]), {**read["pages"][0], "name": "Log"}],
            },
        },
    )
    assert status == 200, saved
    assert [(one["name"], one["scope"]) for one in saved["dashboards"]] == [
        ("Home", "shared"),
        ("Later", "personal"),
        ("Log", "personal"),
    ]
    assert await alice.ok("GET", f"/api/dashboards/{home}/definition") == shared_before
    # Alice's own pages are none of the viewer's: not seen, not deleted.
    assert [one["id"] for one in (await alice.ok("GET", "/api/dashboards"))["dashboards"]] == [
        home,
        mine,
    ]

    # A viewer imports a file with a shared page only as their own pages.
    status, reply = await viewer("POST", IMPORT, _plan(seen))
    assert status == 403, reply
    status, made = await viewer("POST", IMPORT, _plan(seen, scope="personal"))
    assert status == 201, made
    assert [one["scope"] for one in made["dashboards"]] == ["shared", *["personal"] * 4]


async def test_an_owners_save_leaves_other_members_own_pages(api_database) -> None:
    alice = await member(api_database, "all-others")
    _home, _mine = await _pages(alice)
    editor = await _joined(api_database, alice, "all-otherse", "editor")
    status, theirs = await editor(
        "POST", "/api/dashboards", {"name": "Theirs", "scope": "personal"}
    )
    assert status == 201, theirs
    read = await alice.read(EDITABLE)
    assert theirs["id"] not in [page["id"] for page in read["pages"]]
    status, saved, _ = await _save(alice, read, [read["pages"][0]], [read["pages"][1]["id"]])
    assert status == 200, saved
    status, listed = await editor("GET", "/api/dashboards")
    assert [one["name"] for one in listed["dashboards"]] == ["Home", "Theirs"]


def _with_names(body, names: dict[str, str]) -> str:
    text = json.dumps(body, sort_keys=True)
    for value, name in names.items():
        text = text.replace(value, name)
    return text


async def test_a_save_naming_another_workspaces_page_answers_as_an_unknown_one(
    api_database,
) -> None:
    # A page's id names a page of ``read``, ``delete`` the ones left out:
    # another workspace's page in either is answered like one that never
    # existed, and neither workspace's pages change.
    bob = await member(api_database, "all-cross-bob")
    bob_home, _bob_mine = await _pages(bob)
    bob_before = await bob.read(EDITABLE)

    answers = {}
    for label, foreign in (("bob's", bob_home), ("none", str(uuid4()))):
        alice = await member(api_database, f"all-cross-{len(answers)}")
        await _pages(alice)
        read = await alice.read(EDITABLE)
        first, second = read["pages"]
        as_page = await _save(alice, read, [{**first, "id": foreign}, second], [first["id"]])
        as_deleted = await _save(alice, read, [first], [second["id"], foreign])
        # Whole answers, the ids sent replaced, as the probe runner compares;
        # each round has its own alice, so her pages' ids are replaced too.
        names = {foreign: "<foreign>", first["id"]: "<first>", second["id"]: "<second>"}
        answers[label] = tuple(
            (status, _with_names(body, names)) for status, body, _ in (as_page, as_deleted)
        )
        assert await alice.read(EDITABLE) == read, label
    assert answers["bob's"] == answers["none"], answers
    assert all(400 <= status < 500 for status, _ in answers["none"]), answers
    assert await bob.read(EDITABLE) == bob_before


async def _fails(request) -> None:
    """The request ends in a server error (raised through the test app or
    answered as 500)."""

    try:
        status, body, _ = await request
    except RuntimeError:
        return
    assert status == 500, body


async def test_a_save_or_import_whose_answer_fails_saves_nothing(api_database, monkeypatch) -> None:
    alice = await member(api_database, "all-answer")
    await _pages(alice)
    read = await alice.read(EDITABLE)

    def broken(*_args, **_kwargs):
        raise RuntimeError("the pages could not be listed")

    monkeypatch.setattr(all_pages, "dashboards_out", broken)
    renamed = [{**read["pages"][0], "name": "Renamed"}, read["pages"][1]]
    await _fails(_save(alice, read, renamed))
    imported = {"pages": [_page("Imported", "personal", [COUNT])]}
    await _fails(alice.call("POST", IMPORT, _plan(imported)))
    monkeypatch.undo()

    # Neither the rename nor the new page was kept, so Save again is not
    # stale and an import retried does not make the page twice.
    assert await alice.read(EDITABLE) == read
    status, saved, _ = await _save(alice, read, renamed)
    assert status == 200, saved


async def _parts(alice) -> None:
    """The classes Buy it's cards add up: CPU's cores and RAM's capacity."""

    for name, field in (("CPU", "Cores"), ("RAM", "Capacity")):
        await alice.ok(
            "POST", "/api/classes", {"name": name, "fields": [{"name": field, "type": "number"}]}
        )


async def test_an_exported_file_pasted_over_its_pages_updates_them_by_name(api_database) -> None:
    alice = await member(api_database, "all-paste")
    await _parts(alice)
    home = await _home(alice)
    await alice.ok("POST", f"/api/dashboards/{home}/cards", COUNT)
    read = await alice.read(EDITABLE)

    # No "id" in the file: Home is the Home there, by its name and scope,
    # so nothing is deleted; Buy it is no page there, so it is added.
    status, saved, _ = await _save(alice, read, EXPORTED["pages"])
    assert status == 200, saved
    assert [(one["name"], one["scope"]) for one in saved["dashboards"]] == [
        ("Home", "shared"),
        ("Buy it", "shared"),
    ]
    now = await alice.read(EDITABLE)
    assert now["pages"][0]["id"] == home
    # Every card as the file has it, the chart too.
    assert [{**page, "id": None} for page in now["pages"]] == [
        {**page, "id": None} for page in EXPORTED["pages"]
    ]

    # Case and the spaces around a name aside; the file's name is the page's.
    status, saved, _ = await _save(
        alice, now, [{**now["pages"][1]}, _page("  HOME ", "shared", [COUNT])]
    )
    assert status == 200, saved
    assert [(one["id"], one["name"]) for one in saved["dashboards"]][1] == (home, "HOME")


async def test_a_name_more_than_one_page_has_asks_for_the_id(api_database) -> None:
    alice = await member(api_database, "all-twins")
    home = await _home(alice)
    first = (await alice.ok("POST", "/api/dashboards", {"name": "Garage", "scope": "shared"}))["id"]
    second = (await alice.ok("POST", "/api/dashboards", {"name": "garage", "scope": "shared"}))[
        "id"
    ]
    read = await alice.read(EDITABLE)
    by_id = {page["id"]: page for page in read["pages"]}

    status, reply, _ = await _save(
        alice, read, [by_id[home], _page("GARAGE", "shared", [COUNT])], [first, second]
    )
    assert status == 422, reply
    assert [(item["loc"], item["msg"]) for item in reply["detail"]] == [
        (
            ["body", "definition", "pages", 1, "name"],
            '2 pages are named “GARAGE”: add the "id" of the page this is',
        )
    ]
    # Two pages of the file for the one page of that name: the same.
    status, reply, _ = await _save(
        alice,
        read,
        [_page("Home", "shared", []), _page("home", "shared", []), by_id[first], by_id[second]],
        [home],
    )
    assert status == 422, reply
    assert [(item["loc"][-2:], item["msg"]) for item in reply["detail"]] == [
        (
            [index, "name"],
            f'2 pages here are named “{name}”, as one page is: add the "id" of the page this is',
        )
        for index, name in ((0, "Home"), (1, "home"))
    ]
    assert await alice.read(EDITABLE) == read

    # One of them named by its id: the other is the one of that name.
    status, saved, _ = await _save(
        alice, read, [by_id[home], by_id[first], _page("Garage", "shared", [COUNT])]
    )
    assert status == 200, saved
    assert [(one["id"], one["name"]) for one in saved["dashboards"]] == [
        (home, "Home"),
        (first, "Garage"),
        (second, "Garage"),
    ]


async def _definitions(who) -> dict[str, dict]:
    """Each page the member may change, as Edit all pages reads it, by id."""

    return {page["id"]: page for page in (await who.read(EDITABLE))["pages"]}


async def test_an_import_plans_each_page_add_replace_or_skip(api_database) -> None:
    alice = await member(api_database, "all-replace")
    home, mine = await _pages(alice)
    await _parts(alice)
    office = (await alice.ok("POST", "/api/dashboards", {"name": "Office", "scope": "shared"}))[
        "id"
    ]
    wanted = {**COUNT, "query": "status:wanted", "title": "Wanted"}
    office_before = await alice.ok("GET", f"/api/dashboards/{office}/definition")
    home_page, buy_it = EXPORTED["pages"]
    file = {
        "pages": [
            home_page,
            buy_it,
            _page("mine", "personal", [wanted]),
            # A shared page is not one's own page of that name.
            _page("Mine", "shared", []),
            # Skipped: its card that does not read is not checked.
            _page("Broken", "personal", [{**COUNT, "query": 'list:"Nowhere"'}]),
        ],
    }
    plan = [
        {"index": 0, "mode": "replace"},
        {"index": 1, "mode": "add", "scope": "personal"},
        {"index": 2, "mode": "replace", "scope": "personal"},
        {"index": 3, "mode": "add"},
        {"index": 4, "mode": "skip"},
    ]

    made = await alice.call("POST", IMPORT, {"definition": file, "pages": plan})

    assert made[0] == 201, made
    assert [(one["name"], one["scope"]) for one in made[1]["dashboards"]] == [
        ("Home", "shared"),
        ("Office", "shared"),
        ("Mine", "shared"),
        ("mine", "personal"),
        ("Buy it", "personal"),
    ]
    now = await _definitions(alice)
    # Home and alice's own Mine are the file's, where they were; Office,
    # in no file, as it was; Buy it (her own, as the plan says) and a shared
    # Mine new; Broken not there.
    assert now[home]["cards"] == home_page["cards"]
    assert _shape({"pages": [now[mine]]}) == [("mine", "personal", ["Wanted"])]
    assert await alice.ok("GET", f"/api/dashboards/{office}/definition") == office_before
    added = [page for id_, page in now.items() if id_ not in {home, mine, office}]
    assert [{**page, "id": None} for page in added] == [
        _page("Mine", "shared", []),
        {**buy_it, "id": None, "scope": "personal"},
    ]

    # A viewer replaces only their own pages: the shared Home is not theirs.
    viewer = await _joined(api_database, alice, "all-replacev", "viewer")
    one = {"pages": [home_page]}
    status, reply = await viewer("POST", IMPORT, _plan(one, "add", "shared"))
    assert status == 403, reply
    status, made = await viewer("POST", IMPORT, _plan(one, "add", "personal"))
    assert status == 201, made
    renamed = {"pages": [{**buy_it, "name": "home"}]}
    status, made = await viewer("POST", IMPORT, _plan(renamed, "replace", "personal"))
    assert status == 201, made
    status, listed = await viewer("GET", EDITABLE)
    assert _shape(listed) == _shape({"pages": [{**buy_it, "name": "home", "scope": "personal"}]})
    assert (await _definitions(alice))[home]["cards"] == home_page["cards"]

    # Two pages of the name: which one is not clear, and nothing is imported.
    await alice.ok("POST", "/api/dashboards", {"name": "office", "scope": "shared"})
    before = await alice.read(EDITABLE)
    status, reply, _ = await alice.call(
        "POST", IMPORT, _plan({"pages": [_page("Office", "shared", [])]}, "replace")
    )
    assert status == 422, reply
    assert [(item["loc"], item["msg"]) for item in reply["detail"]] == [
        (
            ["body", "definition", "pages", 0, "name"],
            "2 pages are named “Office”: rename one, so it is clear which one this replaces",
        )
    ]
    assert await alice.read(EDITABLE) == before


async def test_replace_needs_the_page_it_replaces_in_that_scope(api_database) -> None:
    alice = await member(api_database, "all-replace-none")
    await _pages(alice)
    before = await alice.read(EDITABLE)
    file = {"pages": [_page("Nowhere", "shared", []), _page("Mine", "personal", [COUNT])]}

    status, reply, _ = await alice.call(
        "POST",
        IMPORT,
        {
            "definition": file,
            "pages": [
                {"index": 0, "mode": "replace"},
                # Alice's Mine is her own: there is no shared Mine to replace.
                {"index": 1, "mode": "replace", "scope": "shared"},
            ],
        },
    )

    assert status == 422, reply
    assert [(item["loc"], item["msg"]) for item in reply["detail"]] == [
        (["body", "pages", 0, "mode"], "There is no shared page “Nowhere” to replace: add it"),
        (["body", "pages", 1, "mode"], "There is no shared page “Mine” to replace: add it"),
    ]
    assert await alice.read(EDITABLE) == before


async def test_a_plan_takes_each_page_once_and_imports_one_at_least(api_database) -> None:
    alice = await member(api_database, "all-plan")
    await _pages(alice)
    before = await alice.read(EDITABLE)
    file = {"pages": [_page("A", "personal", [COUNT]), _page("B", "personal", [])]}

    async def problems(plan: list[dict]) -> list[tuple[list, str]]:
        status, reply, _ = await alice.call("POST", IMPORT, {"definition": file, "pages": plan})
        assert status == 422, reply
        return [(item["loc"], item["msg"]) for item in reply["detail"]]

    assert await problems([{"index": 0, "mode": "add"}, {"index": 2, "mode": "add"}]) == [
        (["body", "pages", 1, "index"], "The file has 2 pages: no page 2"),
        (["body", "pages"], "Say what to do with “B”"),
    ]
    assert await problems(
        [{"index": 0, "mode": "add"}, {"index": 1, "mode": "add"}, {"index": 0, "mode": "skip"}]
    ) == [(["body", "pages", 2, "index"], "Page 0 is planned twice")]
    assert await problems([]) == [(["body", "pages"], "Say what to do with “A”, “B”")]
    assert await problems([{"index": 0, "mode": "skip"}, {"index": 1, "mode": "skip"}]) == [
        (["body", "pages"], "Every page is skipped: nothing is imported")
    ]
    status, reply, _ = await alice.call(
        "POST", IMPORT, {"definition": file, "pages": [{"index": -1, "mode": "add"}]}
    )
    assert status == 422
    assert [item["loc"] for item in reply["detail"]] == [["body", "pages", 0, "index"]]
    assert await alice.read(EDITABLE) == before


async def test_a_skipped_page_is_still_read_as_a_page(api_database) -> None:
    # Skip leaves a page's searches unchecked, not its shape: the file is
    # still read whole (the dialog sends only the pages it imports).
    alice = await member(api_database, "all-skip-shape")
    await _pages(alice)
    before = await alice.read(EDITABLE)
    file = {
        "pages": [
            _page("Kept", "personal", [COUNT]),
            _page("Odd", "personal", [{"kind": "query", "bogus": 1}]),
        ]
    }

    status, reply, _ = await alice.call(
        "POST",
        IMPORT,
        {
            "definition": file,
            "pages": [{"index": 0, "mode": "add"}, {"index": 1, "mode": "skip"}],
        },
    )

    assert status == 422, reply
    assert ["body", "definition", "pages", 1, "cards", 0, "query", "bogus"] in [
        item["loc"] for item in reply["detail"]
    ]
    assert await alice.read(EDITABLE) == before


async def test_a_failure_midway_through_the_plan_imports_nothing(api_database, monkeypatch) -> None:
    alice = await member(api_database, "all-midway")
    _home_id, mine = await _pages(alice)
    before = await alice.read(EDITABLE)
    wanted = {**COUNT, "query": "status:wanted", "title": "Wanted"}
    body = {
        "definition": {
            "pages": [_page("Mine", "personal", [wanted]), _page("New", "personal", [COUNT])]
        },
        "pages": [{"index": 0, "mode": "replace"}, {"index": 1, "mode": "add"}],
    }
    rows = all_pages._card_rows
    made: list[int] = []

    def second_fails(*args, **kwargs):
        # Mine's cards are replaced and written; New's rows fail.
        made.append(1)
        if len(made) == 2:
            raise RuntimeError("the second page could not be written")
        return rows(*args, **kwargs)

    monkeypatch.setattr(all_pages, "_card_rows", second_fails)
    await _fails(alice.call("POST", IMPORT, body))
    monkeypatch.undo()

    assert len(made) == 2
    # Mine keeps its cards and no page was added.
    assert await alice.read(EDITABLE) == before
    status, reply, _ = await alice.call("POST", IMPORT, body)
    assert status == 201, reply
    assert _shape({"pages": [(await _definitions(alice))[mine]]}) == [
        ("Mine", "personal", ["Wanted"])
    ]


async def test_a_page_replaced_by_name_is_no_page_more(api_database) -> None:
    alice = await member(api_database, "all-full")
    await _home(alice)
    for n in range(19):
        await alice.ok("POST", "/api/dashboards", {"name": f"S{n}", "scope": "shared"})
    file = {"pages": [_page("S3", "shared", [COUNT])]}

    # Twenty shared pages: one more is too many, the same one replaced is not.
    status, reply, _ = await alice.call("POST", IMPORT, _plan(file))
    assert status == 422 and reply["detail"]["code"] == "dashboard.limit"
    status, made, _ = await alice.call("POST", IMPORT, _plan(file, "replace"))
    assert status == 201, made
    assert len(made["dashboards"]) == 20


async def test_a_file_without_version_imports_and_one_with_it_names_the_key(
    api_database,
) -> None:
    alice = await member(api_database, "all-noversion")
    await _parts(alice)
    before = await alice.ok("GET", "/api/dashboards")
    read = await alice.read(EDITABLE)

    # An earlier export's "version" is a key like any other the file may not have.
    older = {"version": 2, **EXPORTED}
    for method, path, body in (
        ("POST", IMPORT, _plan(older)),
        ("PUT", ALL, {"read_digest": read.digest, "definition": older, "delete": []}),
    ):
        status, reply, _ = await alice.call(method, path, body)
        assert status == 422, reply
        assert [(item["loc"], item["type"]) for item in reply["detail"]] == [
            (["body", "definition", "version"], "extra_forbidden")
        ]
    assert await alice.ok("GET", "/api/dashboards") == before

    # That line deleted, the file pastes into Edit all pages and imports.
    status, saved, _ = await alice.call(
        "PUT", ALL, {"read_digest": read.digest, "definition": EXPORTED, "delete": []}
    )
    assert status == 200, saved
    assert [one["name"] for one in saved["dashboards"]] == ["Home", "Buy it"]
    made = await alice.call("POST", IMPORT, _plan(EXPORTED))
    assert made[0] == 201, made
    exported = await alice.ok("GET", ALL)
    assert list(exported) == ["pages"]
    assert [{**page, "id": None} for page in exported["pages"][:2]] == [
        {**page, "id": None} for page in EXPORTED["pages"]
    ]


async def test_pages_two_imports_took_save_back_whole(api_database) -> None:
    # A save names what it read by its digest, and takes as large a body as
    # the pages may be: more than one import's worth of pages saves back.
    alice = await member(api_database, "all-heavy")
    await _home(alice)
    tile = {"label": "L" * 40, "query": 'name:"' + "x" * 490 + '"', "aggregate": "count"}
    group = {"kind": "group", "title": "T" * 80, "tiles": [tile] * 8}
    for part in "ab":
        pages = [_page(f"Heavy {part}{n}", "personal", [group] * 24) for n in range(6)]
        imported = _plan({"pages": pages})
        assert 512 * 1024 < len(json.dumps(imported)) < 1024 * 1024
        await alice.ok("POST", IMPORT, imported)
    read = await alice.read(EDITABLE)
    assert len(json.dumps(read)) > 1024 * 1024
    renamed = [{**page, "name": f"{page['name']}!"} for page in read["pages"]]

    status, saved, _ = await _save(alice, read, renamed)

    assert status == 200, saved
    assert [page["name"] for page in saved["dashboards"]][-1] == "Heavy b5!"
    one = read["pages"][-1]
    alone = await alice.read(f"/api/dashboards/{one['id']}/definition")
    status, _body, _ = await alice.call(
        "PUT",
        f"/api/dashboards/{one['id']}/definition",
        {"read_digest": alone.digest, "definition": alone},
    )
    assert status == 200


async def test_a_save_longer_than_the_pages_can_be_is_refused_unread(api_database) -> None:
    alice = await member(api_database, "all-cap")
    home = await _home(alice)
    pages = await alice.read(EDITABLE)
    page = await alice.read(f"/api/dashboards/{home}/definition")
    # What the editor is told it may send holds the pages and cards at every limit.
    assert pages.max_bytes >= max_json_length(DashboardsDefinitionSaveIn)
    assert page.max_bytes >= max_json_length(DashboardDefinitionSaveIn)

    for path, read in ((ALL, pages), (f"/api/dashboards/{home}/definition", page)):
        status, _headers, body = await app_request_raw(
            "PUT",
            path,
            body=b" " * (read.max_bytes + 1),
            content_type="application/json",
            headers={"authorization": f"Bearer {alice.token}"},
            client_host=alice.host,
        )
        assert status == 413, (path, body[:200])
        assert json.loads(body)["detail"]["code"] == "request_body_too_large"
    assert await alice.read(EDITABLE) == pages
