"""All of a member's pages as one JSON: exported, imported as new pages,
and saved whole from Edit all pages (names, order, cards, new and deleted
pages at once, or nothing); deletions only as confirmed; a viewer's file
holds their own pages only.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from app.application.dashboard import all_pages
from tests.test_dashboard_cards import _home, _servers
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ALL = "/api/dashboards/definition"
EDITABLE = f"{ALL}?editable=true"

COUNT = {"kind": "query", "query": "status:owned", "aggregate": "count", "title": "Owned"}


def _page(name: str, scope: str, cards: list[dict], id_: str | None = None) -> dict:
    return {"id": id_, "name": name, "scope": scope, "cards": cards}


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
        {"read": read, "definition": {"version": 2, "pages": pages}, "delete": delete or []},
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
    assert exported["version"] == 2
    assert [(page["id"], page["name"], page["scope"]) for page in exported["pages"]] == [
        (home, "Home", "shared"),
        (mine, "Mine", "personal"),
    ]
    # Each page is that page's own definition, with its scope and id.
    for page in exported["pages"]:
        one = await alice.ok("GET", f"/api/dashboards/{page['id']}/definition")
        assert {"version": 2, "name": page["name"], "cards": page["cards"]} == one

    made = await alice.call("POST", "/api/dashboards/import-pages", {"definition": exported})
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
    await alice.ok(
        "POST", "/api/dashboards/import-pages", {"scope": "personal", "definition": exported}
    )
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
    read = await alice.ok("GET", EDITABLE)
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
    now = await alice.ok("GET", EDITABLE)
    assert _shape(now)[0] == ("Desk", "shared", ["Owned"])
    assert now["pages"][1] == pages[home]
    assert _shape(now)[3] == ("Wishes", "personal", ["Wanted"])
    # A page whose cards are as they were keeps them, ids and all.
    assert (await alice.ok("GET", f"/api/dashboards/{mine}/cards"))["cards"] == kept_cards


async def test_a_page_left_out_is_deleted_only_when_delete_names_it(api_database) -> None:
    alice = await member(api_database, "all-del")
    home, mine = await _pages(alice)
    read = await alice.ok("GET", EDITABLE)
    keep = [page for page in read["pages"] if page["id"] == home]

    status, reply, _ = await _save(alice, read, keep)
    assert status == 422, reply
    assert [(item["loc"], item["msg"]) for item in reply["detail"]] == [
        (["body", "delete"], "Saving deletes “Mine”: name exactly those pages in delete")
    ]
    assert await alice.ok("GET", EDITABLE) == read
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
    read = await alice.ok("GET", EDITABLE)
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
    assert await alice.ok("GET", EDITABLE) == read


async def test_the_workspace_keeps_one_shared_page(api_database) -> None:
    alice = await member(api_database, "all-last")
    home, _mine = await _pages(alice)
    read = await alice.ok("GET", EDITABLE)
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
    read = await alice.ok("GET", EDITABLE)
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
    status, read = await viewer("GET", EDITABLE)
    assert status == 200 and [page["id"] for page in read["pages"]] == [own["id"]]

    payload = {"read": read, "delete": []}
    # A shared page given back, by its id or as a new shared one, is refused at that page.
    status, reply = await viewer(
        "PUT",
        ALL,
        {**payload, "definition": {"version": 2, "pages": [*read["pages"], seen["pages"][0]]}},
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
                "version": 2,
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
                "version": 2,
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
    status, reply = await viewer("POST", "/api/dashboards/import-pages", {"definition": seen})
    assert status == 403, reply
    status, made = await viewer(
        "POST", "/api/dashboards/import-pages", {"scope": "personal", "definition": seen}
    )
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
    read = await alice.ok("GET", EDITABLE)
    assert theirs["id"] not in [page["id"] for page in read["pages"]]
    status, saved, _ = await _save(alice, read, [read["pages"][0]], [read["pages"][1]["id"]])
    assert status == 200, saved
    status, listed = await editor("GET", "/api/dashboards")
    assert [one["name"] for one in listed["dashboards"]] == ["Home", "Theirs"]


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
    read = await alice.ok("GET", EDITABLE)

    def broken(*_args, **_kwargs):
        raise RuntimeError("the pages could not be listed")

    monkeypatch.setattr(all_pages, "dashboards_out", broken)
    renamed = [{**read["pages"][0], "name": "Renamed"}, read["pages"][1]]
    await _fails(_save(alice, read, renamed))
    imported = {"version": 2, "pages": [_page("Imported", "personal", [COUNT])]}
    await _fails(alice.call("POST", "/api/dashboards/import-pages", {"definition": imported}))
    monkeypatch.undo()

    # Neither the rename nor the new page was kept, so Save again is not
    # stale and an import retried does not make the page twice.
    assert await alice.ok("GET", EDITABLE) == read
    status, saved, _ = await _save(alice, read, renamed)
    assert status == 200, saved
