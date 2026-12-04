"""``GET /api/search``, the shell's "/" dialog: Things (and the ones that hold Things) through the
Things query language over the workspace's default search, gone Things last
in a group of their own while the text names no status, lists and classes by
name, plain text when the language can't read the query, and never another
workspace's records.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import UUID

import pytest
from inator_backend_kit import search as kit_search
from inator_backend_kit.context import OperationContext
from inator_backend_kit.search_testing import search_isolation_problems

from app.application import search
from app.application.search import registry
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _no_search_budget(monkeypatch) -> None:
    """The search's budget is wall time: past 2 s the groups not asked yet
    answer ``timeout``, with no hits. On a loaded runner a request can take
    that long, and then Gone (asked last) and Wanted come back empty or stand
    where a test says they are not. What each group holds is what these
    tests are about, so the budget is lifted, as the kit's own
    ``search_isolation_problems`` does; the budget is the kit's to test."""

    real = kit_search.run_search

    async def unhurried(*args, **kwargs):
        kwargs["budget_seconds"] = float("inf")
        return await real(*args, **kwargs)

    monkeypatch.setattr(kit_search, "run_search", unhurried)


async def _seed(someone: Member) -> dict:
    server = await someone.ok("POST", "/api/classes", {"name": "Server", "fields": []})
    rack = await someone.thing("Rack")
    hulk = await someone.thing("hulk", parent_id=rack["id"], class_ids=[server["id"]])
    ssd = await someone.thing("SSD", parent_id=hulk["id"], serial_number="S4X1")
    spare = await someone.thing("Spare SSD")
    sold = await someone.thing("SSD old", status="gone")
    wish = await someone.ok("POST", "/api/lists", {"kind": "static", "name": "SSD upgrades"})
    saved = await someone.ok("POST", "/api/lists", {"name": "Servers", "q": "class:server"})
    return {
        "server": server,
        "rack": rack,
        "hulk": hulk,
        "ssd": ssd,
        "spare": spare,
        "sold": sold,
        "wish": wish,
        "saved": saved,
    }


def _groups(body: dict) -> dict[str, dict]:
    return {group["key"]: group for group in body["groups"]}


async def test_groups_answer_in_order_and_things_rank_the_whole_name_first(api_database) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)

    body = await alice.ok("GET", "/api/search", q="ssd")

    assert [group["key"] for group in body["groups"]] == [
        "things",
        "places",
        "lists",
        "classes",
        "wanted",
        "gone",
    ]
    things = _groups(body)["things"]
    assert [hit["title"] for hit in things["hits"]] == ["SSD", "Spare SSD"]
    first = things["hits"][0]
    assert first["url"] == f"/things/{seed['ssd']['id']}"
    assert first["subtitle"] == "Rack › hulk"
    assert first["score"] == 1.0
    assert things["total"] == 2, "the gone one is left out, as on the Things page"
    assert things["more_url"] == "/things?default=1&q=ssd"
    assert _groups(body)["places"]["hits"] == []


async def test_the_things_language_works_in_the_dialog(api_database) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)

    # hulk holds an SSD: it is among the Things that have things inside.
    servers = _groups(await alice.ok("GET", "/api/search", q="class:server"))["places"]
    by_serial = _groups(await alice.ok("GET", "/api/search", q="S4X1"))["things"]
    gone = _groups(await alice.ok("GET", "/api/search", q="ssd status:gone"))["things"]

    assert [hit["id"] for hit in servers["hits"]] == [seed["hulk"]["id"]]
    assert servers["hits"][0]["subtitle"] == "Rack · Server"
    assert [hit["title"] for hit in by_serial["hits"]] == ["SSD"]
    assert by_serial["hits"][0]["score"] == 0.2, "found by another field than the name"
    assert [hit["title"] for hit in gone["hits"]] == ["SSD old"]


async def _set_default(someone: Member, text: str) -> None:
    space = await personal_id(someone)
    await someone.ok("PUT", f"/api/workspaces/{space}/default-search", {"default_search": text})


def _titles(group: dict) -> list[str]:
    return [hit["title"] for hit in group["hits"]]


async def test_gone_things_come_last_in_their_own_group_while_no_status_is_named(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)

    plain = _groups(await alice.ok("GET", "/api/search", q="ssd"))
    exact = _groups(await alice.ok("GET", "/api/search", q="ssd old"))

    assert _titles(plain["gone"]) == ["SSD old"]
    assert plain["gone"]["label"] == "Gone"
    assert plain["gone"]["hits"][0]["url"] == f"/things/{seed['sold']['id']}"
    assert plain["gone"]["more_url"] == "/things?default=1&q=ssd%20status%3Agone%20is%3Aany"
    assert "SSD old" not in _titles(plain["things"])
    # A gone Thing named exactly is no top hit: the dialog leads with score 1 only.
    assert exact["gone"]["hits"][0]["score"] < 1.0


async def _kingsmith(someone: Member) -> None:
    await someone.thing("KingSmith treadmill")
    await someone.thing("KingSmith WalkingPad R3", status="wanted")


async def test_wanted_things_the_default_leaves_out_come_in_wanted_before_gone(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    await _kingsmith(alice)
    await alice.thing("KingSmith old belt", status="gone")

    body = await alice.ok("GET", "/api/search", q="kingsm")
    groups = _groups(body)
    keys = [group["key"] for group in body["groups"]]

    assert _titles(groups["things"]) == ["KingSmith treadmill"]
    assert _titles(groups["wanted"]) == ["KingSmith WalkingPad R3"]
    assert groups["wanted"]["label"] == "Wanted"
    assert groups["wanted"]["more_url"] == "/things?default=1&q=kingsm%20status%3Awanted%20is%3Aany"
    assert _titles(groups["gone"]) == ["KingSmith old belt"]
    assert keys.index("things") < keys.index("wanted") < keys.index("gone")
    assert keys[-1] == "gone", "Gone still comes last"


async def test_a_status_group_the_default_lets_through_reads_nothing(
    api_database, monkeypatch
) -> None:
    alice = await member(api_database, "alice")
    await _kingsmith(alice)
    real = search.thing_queries.list_things
    asked: list[str] = []

    async def counting(**kwargs):
        asked.append(kwargs["q"])
        return await real(**kwargs)

    monkeypatch.setattr(search.thing_queries, "list_things", counting)

    groups = _groups(await alice.ok("GET", "/api/search", q="kingsm"))

    assert "owned" not in groups
    assert len(asked) == 4, f"things, places, wanted and gone only: {asked}"
    assert not any("status:owned is:any" in q for q in asked)


@pytest.mark.parametrize("status", ["status:wanted", "status:any"])
async def test_a_status_typed_gives_no_status_groups(api_database, status) -> None:
    alice = await member(api_database, "alice")
    await _kingsmith(alice)

    groups = _groups(await alice.ok("GET", "/api/search", q=f"kingsm {status}"))

    assert "wanted" not in groups and "gone" not in groups and "owned" not in groups
    expected = {
        "status:wanted": ["KingSmith WalkingPad R3"],
        "status:any": ["KingSmith WalkingPad R3", "KingSmith treadmill"],
    }[status]
    assert sorted(_titles(groups["things"])) == expected


async def test_any_status_the_default_leaves_out_gets_its_group_in_the_fixed_order(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _kingsmith(alice)
    await alice.thing("KingSmith old belt", status="gone")
    await _set_default(alice, "status:wanted")

    body = await alice.ok("GET", "/api/search", q="kingsm")
    groups = _groups(body)
    keys = [group["key"] for group in body["groups"]]

    assert _titles(groups["things"]) == ["KingSmith WalkingPad R3"]
    assert _titles(groups["owned"]) == ["KingSmith treadmill"]
    assert groups["owned"]["label"] == "Owned"
    assert "wanted" not in groups, "the default lets wanted ones through: they are Things"
    assert keys.index("owned") < keys.index("gone") == len(keys) - 1


@pytest.mark.parametrize("status", ["status:gone", "status:any", "status:owned"])
async def test_a_status_in_the_text_is_honoured_as_typed_without_a_gone_group(
    api_database, status
) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)

    groups = _groups(await alice.ok("GET", "/api/search", q=f"ssd {status}"))

    assert "gone" not in groups
    expected = {
        "status:gone": ["SSD old"],
        "status:any": ["SSD", "SSD old", "Spare SSD"],
        "status:owned": ["SSD", "Spare SSD"],
    }[status]
    assert sorted(_titles(groups["things"])) == expected


async def test_things_and_places_search_over_the_workspaces_default_search(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    await alice.thing("SSD wish", status="wanted")
    shelf = await alice.thing("SSD shelf", status="wanted")
    await alice.thing("Screws", parent_id=shelf["id"], status="wanted")

    await _set_default(alice, "status:wanted")
    wanted = _groups(await alice.ok("GET", "/api/search", q="ssd"))
    await _set_default(alice, "")
    everything = _groups(await alice.ok("GET", "/api/search", q="ssd"))

    assert _titles(wanted["things"]) == ["SSD wish"]
    assert _titles(wanted["places"]) == ["SSD shelf"]
    assert _titles(wanted["gone"]) == ["SSD old"], "status:wanted leaves gone ones out"
    assert sorted(_titles(everything["things"])) == ["SSD", "SSD old", "SSD wish", "Spare SSD"]
    assert "gone" not in everything, "gone ones are among the Things already"


@pytest.mark.parametrize("default", ["status:owned OR class:server", "(status:any class:server)"])
async def test_a_default_that_lets_some_gone_ones_through_shows_none_twice(
    api_database, default
) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)
    await alice.thing("SSD box", class_ids=[seed["server"]["id"]], status="gone")
    await _set_default(alice, default)

    groups = _groups(await alice.ok("GET", "/api/search", q="ssd"))

    assert "SSD box" in _titles(groups["things"])
    assert "gone" not in groups


@pytest.mark.parametrize(
    ("default", "typed"),
    [
        ("maker:hp", "details.manufacturer:dell"),
        ("purchase.shop:amazon", "purchase.vendor:ebay"),
    ],
)
async def test_a_term_typed_under_another_name_takes_the_default_terms_place(
    api_database, default, typed
) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("SSD hp", manufacturer="HP", vendor="Amazon")
    await alice.thing("SSD dell", manufacturer="Dell", vendor="eBay")
    await _set_default(alice, default)

    groups = _groups(await alice.ok("GET", "/api/search", q=f"ssd {typed}"))

    assert _titles(groups["things"]) == ["SSD dell"]


async def test_a_default_hiding_gone_ones_by_a_negated_status_still_offers_them_in_gone(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    await _set_default(alice, "-status:gone")

    groups = _groups(await alice.ok("GET", "/api/search", q="ssd"))

    assert "SSD old" not in _titles(groups["things"])
    assert _titles(groups["gone"]) == ["SSD old"]


async def test_gone_holders_come_in_gone_too(api_database) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    drawer = await alice.thing("SSD drawer", status="gone")
    await alice.thing("Cables", parent_id=drawer["id"], status="gone")

    groups = _groups(await alice.ok("GET", "/api/search", q="ssd"))

    assert sorted(_titles(groups["gone"])) == ["SSD drawer", "SSD old"]
    assert "SSD drawer" not in _titles(groups["places"])


@pytest.mark.parametrize(
    ("kind", "gone"), [("has:children", "SSD drawer"), ("-has:children", "SSD old")]
)
async def test_a_has_term_typed_holds_in_gone_too(api_database, kind, gone) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    drawer = await alice.thing("SSD drawer", status="gone")
    await alice.thing("Cables", parent_id=drawer["id"], status="gone")

    groups = _groups(await alice.ok("GET", "/api/search", q=f"ssd {kind}"))

    assert _titles(groups["gone"]) == [gone]


async def test_a_default_the_workspace_can_no_longer_read_gives_way_to_the_built_in(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)
    await _set_default(alice, "class:server")
    await alice.ok("DELETE", f"/api/classes/{seed['server']['id']}?detach=true")

    groups = _groups(await alice.ok("GET", "/api/search", q="ssd"))

    assert _titles(groups["things"]) == ["SSD", "Spare SSD"]
    assert groups["things"]["error"] is None
    assert _titles(groups["gone"]) == ["SSD old"]


async def test_a_query_the_language_cannot_read_is_searched_as_plain_text(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing('Monitor 27"')

    status, body, _ = await alice.call("GET", "/api/search", q='27"')
    assert status == 200, body
    things = _groups(body)["things"]
    assert [hit["title"] for hit in things["hits"]] == ['Monitor 27"']
    assert things["notice"] == "Read as plain text"
    assert things["error"] is None


async def test_a_query_with_terms_still_finds_lists_and_classes_by_its_plain_words(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)
    await alice.ok("POST", "/api/lists", {"kind": "static", "name": "NAS"})

    nas = _groups(await alice.ok("GET", "/api/search", q="class:server nas"))
    servers = _groups(await alice.ok("GET", "/api/search", q="has:children serv"))
    left_out = _groups(await alice.ok("GET", "/api/search", q="status:owned -nas ssd"))
    group_out = _groups(await alice.ok("GET", "/api/search", q="-(nas) ssd"))
    terms_only = _groups(await alice.ok("GET", "/api/search", q="class:server"))

    assert _titles(nas["lists"]) == ["NAS"]
    assert _titles(servers["lists"]) == ["Servers"]
    assert _titles(servers["classes"]) == ["Server"]
    assert _titles(left_out["lists"]) == ["SSD upgrades"], "a word left out with - is no word"
    assert _titles(group_out["lists"]) == ["SSD upgrades"], "nor is a group left out with -"
    assert sorted(_titles(left_out["things"])) == ["SSD", "Spare SSD"]
    assert "lists" not in terms_only and "classes" not in terms_only, "no plain words: no name"
    assert _titles(terms_only["places"]) == ["hulk"]


async def test_places_lists_and_classes_lead_to_their_pages(api_database) -> None:
    alice = await member(api_database, "alice")
    seed = await _seed(alice)

    places = _groups(await alice.ok("GET", "/api/search", q="rack"))["places"]
    lists = _groups(await alice.ok("GET", "/api/search", q="s"))["lists"]
    classes = _groups(await alice.ok("GET", "/api/search", q="serv"))["classes"]

    assert [hit["url"] for hit in places["hits"]] == [f"/things/{seed['rack']['id']}"]
    assert places["more_url"] == "/things?default=1&q=rack%20has%3Achildren"
    urls = {hit["title"]: hit["url"] for hit in lists["hits"]}
    assert urls == {
        "SSD upgrades": f"/lists/{seed['wish']['id']}",
        "Servers": f"/things?list={seed['saved']['id']}",
    }
    assert [hit["url"] for hit in classes["hits"]] == [f"/classes/{seed['server']['id']}"]


async def test_providers_narrows_and_limit_caps(api_database) -> None:
    alice = await member(api_database, "alice")
    await _seed(alice)

    body = await alice.ok("GET", "/api/search", q="ssd", providers="lists", limit=1)

    assert [group["key"] for group in body["groups"]] == ["lists"]
    assert len(body["groups"][0]["hits"]) == 1


async def test_signed_out_is_refused(api_database) -> None:
    from tests.things_support import app_request

    status, _body, _ = await app_request("GET", "/api/search?q=ssd")
    assert status == 401


async def _context(someone: Member) -> OperationContext:
    me = await someone.ok("GET", "/api/auth/me")
    return OperationContext(
        actor_id=UUID(str(me["id"])) if isinstance(me["id"], str) else me["id"],
        workspace_id=UUID(str(me["default_workspace_id"])),
        role="owner",
    )


async def test_no_provider_answers_with_the_twin_workspaces_records(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await _seed(alice)
    await _seed(bob)

    async with api_database.session_factory() as db, db.begin():
        problems = await search_isolation_problems(
            registry,
            db=db,
            mine=await _context(alice),
            theirs=await _context(bob),
            texts=["ssd", "rack", "serv", "class:server", "S4X1"],
        )

    assert problems == []


async def test_a_hit_says_its_quantity_unless_it_is_one(api_database) -> None:
    """Out of stock (0) is said like any count but one."""

    alice = await member(api_database, "alice")
    for name, quantity in (("Fuse used up", 0), ("Fuse single", 1), ("Fuse pack", 5)):
        await alice.thing(name, quantity=quantity)

    things = _groups(await alice.ok("GET", "/api/search", q="fuse"))["things"]

    said = {hit["title"]: hit["meta"].get("Quantity") for hit in things["hits"]}
    assert said == {"Fuse used up": 0, "Fuse single": None, "Fuse pack": 5}
