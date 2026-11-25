"""One action over every Thing a search finds (``POST /things:bulk-search``):
"Select all 312" on the Things page, less the Things let go, all together.

The search is found again as the action is applied, under the tree lock: a
count other than the page's (the list changed meanwhile) changes nothing and
answers 409 with the count now. One Thing refused fails the action whole
and nothing is changed; the Things left out, and another workspace's, are
never touched; the files of the Things deleted leave the disk only once the
action is committed."""

from __future__ import annotations

from pathlib import Path
from uuid import UUID, uuid4

import pytest

from tests.files_support import PDF
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ROUTE = "/api/things:bulk-search"


async def parent_of(alice, thing: dict) -> str | None:
    return (await alice.ok("GET", f"/api/things/{thing['id']}"))["parent_id"]


async def names(alice, **query) -> list[str]:
    page = await alice.ok("GET", "/api/things", limit=200, **query)
    return sorted(item["name"] for item in page["items"])


async def test_a_move_by_search_moves_every_thing_found_but_the_ones_left_out(api_database) -> None:
    alice = await member(api_database, "searchmove")
    bob = await member(api_database, "searchmovebob")
    shelf = await alice.thing("Shelf", is_place=True)
    cables = [await alice.thing(f"Cable {n}") for n in range(1, 6)]
    lamp = await alice.thing("Lamp")
    bobs = await bob.thing("Cable of Bob")
    # The page found 5, the user let Cable 3 go: 4 to move.
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "move",
            "search": {"q": "cable"},
            "exclude_ids": [cables[2]["id"]],
            "count": 4,
            "parent_id": shelf["id"],
        },
    )
    assert body == {"count": 4, "done": 4, "unchanged": 0}
    assert await names(alice, parent_id=shelf["id"]) == ["Cable 1", "Cable 2", "Cable 4", "Cable 5"]
    assert await parent_of(alice, cables[2]) is None, "the one left out stays"
    assert await parent_of(alice, lamp) is None, "the one the search does not find stays"
    assert (await bob.ok("GET", f"/api/things/{bobs['id']}"))["parent_id"] is None
    # Recorded as a move of each, as the single route records it.
    events = await alice.ok("GET", f"/api/things/{cables[0]['id']}/events")
    assert events["items"][0]["event_type"] == "moved"


async def test_a_search_that_finds_another_count_now_changes_nothing_and_says_the_count(
    api_database,
) -> None:
    alice = await member(api_database, "searchchanged")
    for n in range(3):
        await alice.thing(f"Drill {n}")
    # The page said 3; one more was added meanwhile.
    await alice.thing("Drill 3")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "drill"}, "count": 3, "status": "gone"}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_count_changed", body
    assert body["detail"]["params"]["count"] == 4
    assert "4" in body["detail"]["message"]
    assert await names(alice, status="gone") == [], "nothing changed"
    # Asked again with the count now: all four.
    body = await alice.ok(
        "POST", ROUTE, {"action": "status", "search": {"q": "drill"}, "count": 4, "status": "gone"}
    )
    assert body == {"count": 4, "done": 4, "unchanged": 0}
    assert await names(alice, status="gone") == ["Drill 0", "Drill 1", "Drill 2", "Drill 3"]


async def test_one_removed_meanwhile_is_a_changed_count_too(api_database) -> None:
    alice = await member(api_database, "searchremoved")
    keys = [await alice.thing(f"Key {n}") for n in range(3)]
    await alice.ok("DELETE", f"/api/things/{keys[0]['id']}")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "key"}, "count": 3, "status": "gone"}
    )
    assert status == 409 and body["detail"]["params"]["count"] == 2, body


async def test_one_thing_refused_fails_the_whole_action_and_nothing_is_changed(
    api_database,
) -> None:
    alice = await member(api_database, "searchonetx")
    # Found in name order: Amp first, then Box, which cannot go into itself.
    amp = await alice.thing("Amp")
    box = await alice.thing("Box", is_place=True)
    status, body, _ = await alice.call(
        "POST",
        ROUTE,
        {"action": "move", "search": {}, "count": 2, "parent_id": box["id"]},
    )
    assert status == 409 and body["detail"]["code"] == "thing.move_cycle", body
    assert body["detail"]["message"].startswith("“Box”: "), body
    assert await parent_of(alice, amp) is None, "Amp, moved before Box failed, is back where it was"
    events = await alice.ok("GET", f"/api/things/{amp['id']}/events")
    assert [one["event_type"] for one in events["items"]] == ["created"]


async def test_a_status_by_search_reads_the_filters_as_the_things_page_does(api_database) -> None:
    alice = await member(api_database, "searchfilters")
    garage = await alice.thing("Garage", is_place=True)
    inside = await alice.thing("Saw", parent_id=garage["id"])
    wanted = await alice.thing("Sander", parent_id=garage["id"], status="wanted")
    outside = await alice.thing("Ladder")
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "status",
            "search": {"within": garage["id"], "status": ["owned"], "is_place": False},
            "count": 1,
            "status": "gone",
        },
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    got = {
        thing["name"]: (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"]
        for thing in (inside, wanted, outside, garage)
    }
    assert got == {"Saw": "gone", "Sander": "wanted", "Ladder": "owned", "Garage": "owned"}


async def test_a_class_by_search_counts_the_ones_that_carry_it_already_as_unchanged(
    api_database,
) -> None:
    alice = await member(api_database, "searchclass")
    server = await alice.ok("POST", "/api/classes", {"name": "Server", "fields": []})
    one = await alice.thing("Rack A")
    two = await alice.thing("Rack B")
    await alice.ok("POST", f"/api/things/{two['id']}/classes", {"class_id": server["id"]})
    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "class", "search": {"q": "rack"}, "count": 2, "class_id": server["id"]},
    )
    assert body == {"count": 2, "done": 1, "unchanged": 1}
    for thing in (one, two):
        got = await alice.ok("GET", f"/api/things/{thing['id']}")
        assert [cls["name"] for cls in got["classes"]] == ["Server"]
    # A class the workspace does not have fails it whole.
    status, body, _ = await alice.call(
        "POST",
        ROUTE,
        {"action": "class", "search": {"q": "rack"}, "count": 2, "class_id": str(uuid4())},
    )
    assert status == 404 and body["detail"]["code"] == "class.not_found", body


def _stored(store, file_id: str) -> list[Path]:
    return sorted(store.root.glob(f"*/{UUID(file_id).hex}.*"))


async def test_a_delete_by_search_takes_a_subtree_found_with_it_and_its_files_after_the_commit(
    api_database, storage
) -> None:
    alice = await member(api_database, "searchdelete")
    store = storage["store"]
    box = await alice.thing("Old box", is_place=True)
    inner = await alice.thing("Old cable", parent_id=box["id"])
    keep = await alice.thing("New cable")
    status, manual = await alice.upload(
        f"/api/things/{inner['id']}/documents", PDF, "manual.pdf", kind="manual"
    )
    assert status == 201, manual
    assert _stored(store, manual["id"])

    # Without saying what happens to what the box holds: refused whole, nothing deleted.
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "delete", "search": {"q": "old"}, "count": 2}
    )
    assert status == 409 and body["detail"]["code"] == "thing.has_children", body
    assert await names(alice) == ["New cable", "Old box", "Old cable"]
    assert _stored(store, manual["id"]), "a refused action leaves the files"

    body = await alice.ok(
        "POST",
        ROUTE,
        {"action": "delete", "search": {"q": "old"}, "count": 2, "children": "delete_subtree"},
    )
    assert body == {"count": 2, "done": 2, "unchanged": 0}
    assert await names(alice) == ["New cable"]
    assert _stored(store, manual["id"]) == []
    assert (await alice.ok("GET", f"/api/things/{keep['id']}"))["name"] == "New cable"


async def test_a_thing_left_out_inside_a_deleted_one_is_never_deleted_with_it(api_database) -> None:
    alice = await member(api_database, "searchdeleteleftout")
    shelf = await alice.thing("Shelf", is_place=True)
    box = await alice.thing("Old box", parent_id=shelf["id"], is_place=True)
    keepsake = await alice.thing("Old keepsake", parent_id=box["id"])
    by_search = {"action": "delete", "search": {"q": "old"}, "exclude_ids": [keepsake["id"]]}

    # Deleting the box with all it holds would take the keepsake let go: refused whole.
    status, body, _ = await alice.call(
        "POST", ROUTE, {**by_search, "count": 1, "children": "delete_subtree"}
    )
    assert status == 409 and body["detail"]["code"] == "thing.bulk_left_out_inside", body
    assert "Old keepsake" in body["detail"]["message"] and "Old box" in body["detail"]["message"]
    assert await names(alice) == ["Old box", "Old keepsake", "Shelf"]

    # What the box holds moves up, the keepsake with it: it stays, in the shelf.
    body = await alice.ok("POST", ROUTE, {**by_search, "count": 1, "children": "move_to_parent"})
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    assert await names(alice) == ["Old keepsake", "Shelf"]
    assert await parent_of(alice, keepsake) == shelf["id"]


async def test_a_refused_delete_by_search_removes_no_file_of_a_thing_deleted_before_the_refusal(
    api_database, storage
) -> None:
    alice = await member(api_database, "searchdeletefiles")
    store = storage["store"]
    # "A lamp" is deleted first, then "B shelf" holds something and refuses.
    lamp = await alice.thing("A lamp")
    shelf = await alice.thing("B shelf", is_place=True)
    await alice.thing("Vase", parent_id=shelf["id"])
    status, manual = await alice.upload(
        f"/api/things/{lamp['id']}/documents", PDF, "lamp.pdf", kind="manual"
    )
    assert status == 201, manual
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "delete", "search": {"top_level": True}, "count": 2}
    )
    assert status == 409 and body["detail"]["message"].startswith("“B shelf”: "), body
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["name"] == "A lamp"
    assert _stored(store, manual["id"]), "the lamp's file is still there"


async def test_a_request_by_search_is_checked_before_anything_is_found(api_database) -> None:
    alice = await member(api_database, "searchrefused")
    garage = await alice.thing("Garage", is_place=True)
    cases = [
        ({"action": "status", "search": {}, "count": 0, "status": "gone"}, 422, None),
        (
            {"action": "status", "search": {}, "count": 1, "status": "gone", "ids": [garage["id"]]},
            422,
            None,
        ),
        (
            {
                "action": "status",
                "search": {"parent_id": garage["id"], "top_level": True},
                "count": 1,
                "status": "gone",
            },
            400,
            "thing.filter_conflict",
        ),
        (
            {"action": "status", "search": {"q": "(("}, "count": 1, "status": "gone"},
            422,
            "thing.query_invalid",
        ),
        (
            {
                "action": "status",
                "search": {},
                "count": 1,
                "status": "gone",
                "exclude_ids": [garage["id"], garage["id"]],
            },
            422,
            None,
        ),
        (
            {"action": "move", "search": {}, "count": 1, "parent_id": str(uuid4())},
            404,
            "thing.parent_not_found",
        ),
    ]
    for payload, expected, code in cases:
        status, body, _ = await alice.call("POST", ROUTE, payload)
        assert status == expected, (payload, body)
        if code:
            assert body["detail"]["code"] == code, body
    assert (await alice.ok("GET", f"/api/things/{garage['id']}"))["status"] == "owned"


async def test_another_workspaces_ids_reach_nothing_as_absent_ones(api_database) -> None:
    alice = await member(api_database, "searchforeign")
    bob = await member(api_database, "searchforeignbob")
    lamp = await alice.thing("Lamp")
    shed = await bob.thing("Shed", is_place=True)
    rake = await bob.thing("Rake", parent_id=shed["id"])
    bobs_class = await bob.ok("POST", "/api/classes", {"name": "Garden"})
    # B's place as the search's place finds nothing in A: a count of 1 is refused with 0.
    for search in ({"within": shed["id"]}, {"parent_id": shed["id"]}):
        status, body, _ = await alice.call(
            "POST", ROUTE, {"action": "status", "search": search, "count": 1, "status": "gone"}
        )
        assert status == 409 and body["detail"]["params"]["count"] == 0, (search, body)
    # B's place as where they go, and B's class, as absent ones.
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "move", "search": {}, "count": 1, "parent_id": shed["id"]}
    )
    assert status == 404 and body["detail"]["code"] == "thing.parent_not_found", body
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "class", "search": {}, "count": 1, "class_id": bobs_class["id"]}
    )
    assert status == 404 and body["detail"]["code"] == "class.not_found", body
    # B's Thing left out changes nothing of the count: A's one Thing is marked.
    body = await alice.ok(
        "POST",
        ROUTE,
        {
            "action": "status",
            "search": {},
            "exclude_ids": [rake["id"]],
            "count": 1,
            "status": "gone",
        },
    )
    assert body == {"count": 1, "done": 1, "unchanged": 0}
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["status"] == "gone"
    assert (await bob.ok("GET", f"/api/things/{rake['id']}"))["status"] == "owned"
    assert (await bob.ok("GET", f"/api/things/{rake['id']}"))["parent_id"] == shed["id"]


async def test_more_than_the_limit_is_refused_whole(api_database, monkeypatch) -> None:
    from app.application.things import bulk_search

    monkeypatch.setattr(bulk_search, "BULK_SEARCH_MAX", 2)
    alice = await member(api_database, "searchmany")
    for n in range(3):
        await alice.thing(f"Bolt {n}")
    status, body, _ = await alice.call(
        "POST", ROUTE, {"action": "status", "search": {"q": "bolt"}, "count": 2, "status": "gone"}
    )
    assert status == 400 and body["detail"]["code"] == "thing.bulk_too_many", body
    assert await names(alice, status="gone") == []
