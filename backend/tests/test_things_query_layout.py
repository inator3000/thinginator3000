"""``layout:`` in the query: how the Things page shows what the rest finds.
It finds every Thing, stands on its own at the top of the query as
``sort:`` does, names one of tree, cards and table (as the Things page's
switcher says them), and ``layout:any`` lets go of it; a default search and a
dynamic list may hold one.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import ThingList
from tests.test_default_search import _set
from tests.test_things_query_api import _invalid, _names
from tests.test_workspaces_api import personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_a_layout_finds_what_the_rest_of_the_query_finds(api_database) -> None:
    alice = await member(api_database, "layout-finds")
    await alice.thing("Drill", tags=["tools"])
    await alice.thing("Saw", tags=["tools"])
    await alice.thing("Lamp")

    everything = await _names(alice, "")
    for q in ["layout:table", "LAYOUT:Cards", "layout:tree", "layout:table layout:any"]:
        assert await _names(alice, q) == everything, q
    assert await _names(alice, "tag:tools layout:cards") == ["Drill", "Saw"]
    assert await _names(alice, "layout:table tag:tools sort:name:desc") == ["Drill", "Saw"]


@pytest.mark.parametrize(
    ("q", "message", "pointed"),
    [
        ("layout:grid", 'layout: takes tree, cards or table, not "grid"', "grid"),
        ('layout:"any"', 'layout: takes tree, cards or table, not "any"', '"any"'),
        # The Things page calls its first view the tree, and so does the term: no other word.
        ("layout:rows", 'layout: takes tree, cards or table, not "rows"', "rows"),
        ("layout=table", "layout takes :, as in layout:table", "layout=table"),
        ("layout:*", "layout takes :, as in layout:table", "layout:*"),
        ("!layout", "layout takes :, as in layout:table", "!layout"),
        ("tag:a OR layout:table", "layout: stands on its own", "layout:table"),
        ("-layout:table", "layout: stands on its own", "layout:table"),
        ("tag:b (tag:a layout:cards)", "layout: stands on its own", "layout:cards"),
        ("(layout:cards)", "layout: stands on its own", "layout:cards"),
        ("-layout:any", "layout:any is no filter on layout", "-layout:any"),
    ],
)
async def test_a_layout_that_names_none_or_stands_out_of_place_is_a_422(
    api_database, q, message, pointed
) -> None:
    alice = await member(api_database, "layout-wrong")

    said, at = await _invalid(alice, q)

    assert said.startswith(message), said
    assert at == pointed


async def test_a_default_search_and_a_dynamic_list_may_hold_a_layout(api_database) -> None:
    alice = await member(api_database, "layout-saved")
    await alice.thing("Drill", tags=["tools"])
    space = await personal_id(alice)

    kept, body, _ = await _set(alice, space, "status:owned layout:table")
    refused, wrong, _ = await _set(alice, space, "status:owned layout:grid")
    assert kept == 200, body
    assert refused == 422 and wrong["detail"]["code"] == "thing.query_invalid"

    status, saved, _ = await alice.call(
        "POST", "/api/lists", {"name": "Tools", "q": "tag:tools layout:cards", "view": "cards"}
    )
    assert status == 201, saved
    assert saved["q"] == "tag:tools layout:cards"
    assert await _names(alice, "list:tools") == ["Drill"]
    status, body, _ = await alice.call("POST", "/api/lists", {"name": "Bad", "q": "layout:list"})
    assert status == 422 and body["detail"]["code"] == "thing.query_invalid"


async def test_a_list_saved_some_other_way_with_a_layout_out_of_place_is_refused_where_named(
    api_database,
) -> None:
    alice = await member(api_database, "layout-list-elsewhere")
    await alice.thing("Drill", tags=["tools"])
    tools = await alice.ok("POST", "/api/lists", {"name": "Tools", "q": "tag:tools"})
    # An import, or a row from before layout:, may hold one its own view refuses.
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingList)
            .where(ThingList.id == UUID(tools["id"]))
            .values(q="tag:tools OR layout:table")
        )
        await db.commit()

    message, at = await _invalid(alice, "list:tools")
    assert (
        message
        == 'The search of the list "Tools": layout: stands on its own: not in ( ), beside OR or after -'
    )
    assert at == "tools"


async def test_a_lists_view_is_its_searchs_layout_whatever_view_is_sent_beside_it(
    api_database,
) -> None:
    alice = await member(api_database, "layout-list-view")
    # The Lists page and the public link read ``view``, the Things page the term:
    # the two must not say different views.
    made = await alice.ok(
        "POST", "/api/lists", {"name": "Tools", "q": "tag:tools layout:cards", "view": "rows"}
    )
    assert made["view"] == "cards"

    kept = await alice.ok("PATCH", f"/api/lists/{made['id']}", {"view": "table"})
    assert kept["view"] == "cards"
    moved = await alice.ok("PATCH", f"/api/lists/{made['id']}", {"q": "tag:tools layout:table"})
    assert moved["view"] == "table"
    let_go = await alice.ok(
        "PATCH",
        f"/api/lists/{made['id']}",
        {"q": "tag:tools layout:table layout:any", "view": "rows"},
    )
    assert let_go["view"] == "rows"
    tree = await alice.ok(
        "PATCH", f"/api/lists/{made['id']}", {"q": "tag:tools layout:tree", "view": "table"}
    )
    # The tree is the Things page's rows: a list keeps it as its first view, ``rows``.
    assert tree["view"] == "rows"
    plain = await alice.ok("PATCH", f"/api/lists/{made['id']}", {"q": "tag:tools", "view": "cards"})
    assert plain["view"] == "cards"
    listed = (await alice.ok("GET", "/api/lists"))["items"]
    assert [(item["name"], item["view"]) for item in listed] == [("Tools", "cards")]
