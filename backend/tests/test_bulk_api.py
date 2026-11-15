"""One action over many Things (``POST /things:bulk``, ``POST /lists/{id}/items:bulk``):
each Thing as its single route would take it, a result per Thing, one that
fails failing alone."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def outcomes(body: dict) -> list[tuple[str, str, str | None]]:
    return [(one["id"], one["outcome"], one["code"]) for one in body["results"]]


async def test_a_bulk_move_moves_each_thing_and_fails_only_the_ones_the_move_refuses(
    api_database,
) -> None:
    alice = await member(api_database, "bulkmove")
    garage = await alice.thing("Garage", is_place=True)
    lens = await alice.thing("Lens")
    amp = await alice.thing("Amp")
    missing = str(uuid4())
    # Garage into itself is a loop; an id the workspace does not have is not found.
    ids = [lens["id"], garage["id"], missing, amp["id"]]
    body = await alice.ok(
        "POST", "/api/things:bulk", {"action": "move", "ids": ids, "parent_id": garage["id"]}
    )
    assert outcomes(body) == [
        (lens["id"], "done", None),
        (garage["id"], "failed", "thing.move_cycle"),
        (missing, "failed", "thing.not_found"),
        (amp["id"], "done", None),
    ]
    assert (body["done"], body["unchanged"], body["failed"]) == (2, 0, 2)
    assert body["results"][1]["message"]
    inside = await alice.ok("GET", "/api/things", parent_id=garage["id"])
    assert sorted(item["name"] for item in inside["items"]) == ["Amp", "Lens"]
    assert (await alice.ok("GET", f"/api/things/{garage['id']}"))["parent_id"] is None
    # Recorded as a move of each, as the single route records it.
    events = await alice.ok("GET", f"/api/things/{lens['id']}/events")
    assert events["items"][0]["event_type"] == "moved"

    # Back to the top level.
    body = await alice.ok(
        "POST", "/api/things:bulk", {"action": "move", "ids": [lens["id"]], "parent_id": None}
    )
    assert outcomes(body) == [(lens["id"], "done", None)]
    assert (await alice.ok("GET", f"/api/things/{lens['id']}"))["parent_id"] is None


async def test_a_bulk_move_into_a_parent_the_workspace_does_not_have_moves_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "bulknoparent")
    bob = await member(api_database, "bulknoparentbob")
    bobs_garage = await bob.thing("Garage", is_place=True)
    lens = await alice.thing("Lens")
    for parent_id in (bobs_garage["id"], str(uuid4())):
        status, body, _ = await alice.call(
            "POST",
            "/api/things:bulk",
            {"action": "move", "ids": [lens["id"]], "parent_id": parent_id},
        )
        assert status == 404 and body["detail"]["code"] == "thing.parent_not_found", body
    assert (await alice.ok("GET", f"/api/things/{lens['id']}/events"))["items"][0][
        "event_type"
    ] == "created"


async def test_a_bulk_status_sets_each_thing_and_records_it(api_database) -> None:
    alice = await member(api_database, "bulkstatus")
    lens = await alice.thing("Lens")
    amp = await alice.thing("Amp", status="wanted")
    body = await alice.ok(
        "POST",
        "/api/things:bulk",
        {"action": "status", "ids": [lens["id"], amp["id"]], "status": "gone"},
    )
    assert outcomes(body) == [(lens["id"], "done", None), (amp["id"], "done", None)]
    for thing in (lens, amp):
        assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["status"] == "gone"
    events = await alice.ok("GET", f"/api/things/{amp['id']}/events")
    assert events["items"][0]["event_type"] == "status_changed"
    assert events["items"][0]["payload"]["from"] == "wanted"


async def test_a_bulk_class_applies_it_to_each_and_leaves_one_that_has_it(api_database) -> None:
    alice = await member(api_database, "bulkclass")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "Rack", "type": "text"}]}
    )
    eva1 = await alice.thing("eva-01")
    eva2 = await alice.thing("eva-02")
    await alice.ok("POST", f"/api/things/{eva2['id']}/classes", {"class_id": server["id"]})
    missing = str(uuid4())
    body = await alice.ok(
        "POST",
        "/api/things:bulk",
        {"action": "class", "ids": [eva1["id"], eva2["id"], missing], "class_id": server["id"]},
    )
    assert outcomes(body) == [
        (eva1["id"], "done", None),
        (eva2["id"], "unchanged", None),
        (missing, "failed", "thing.not_found"),
    ]
    assert (body["done"], body["unchanged"], body["failed"]) == (1, 1, 1)
    for thing in (eva1, eva2):
        got = await alice.ok("GET", f"/api/things/{thing['id']}")
        assert [cls["name"] for cls in got["classes"]] == ["Server"]
    # Recorded as the single route records it, once.
    events = await alice.ok("GET", f"/api/things/{eva1['id']}/events")
    assert events["items"][0]["event_type"] == "class_applied"
    events = await alice.ok("GET", f"/api/things/{eva2['id']}/events")
    assert [e["event_type"] for e in events["items"]].count("class_applied") == 1


async def test_a_bulk_class_the_workspace_does_not_have_applies_nothing(api_database) -> None:
    alice = await member(api_database, "bulknoclass")
    bob = await member(api_database, "bulknoclassbob")
    bobs = await bob.ok("POST", "/api/classes", {"name": "Server", "fields": []})
    lens = await alice.thing("Lens")
    for class_id in (bobs["id"], str(uuid4())):
        status, body, _ = await alice.call(
            "POST",
            "/api/things:bulk",
            {"action": "class", "ids": [lens["id"]], "class_id": class_id},
        )
        assert status == 404 and body["detail"]["code"] == "class.not_found", body
    assert (await alice.ok("GET", f"/api/things/{lens['id']}"))["classes"] == []


async def test_a_bulk_delete_keeps_a_thing_that_holds_others_unless_told_what_happens_to_them(
    api_database,
) -> None:
    alice = await member(api_database, "bulkdelete")
    box = await alice.thing("Box", is_place=True)
    cable = await alice.thing("Cable", parent_id=box["id"])
    lens = await alice.thing("Lens")
    body = await alice.ok(
        "POST", "/api/things:bulk", {"action": "delete", "ids": [lens["id"], box["id"]]}
    )
    assert outcomes(body) == [
        (lens["id"], "done", None),
        (box["id"], "failed", "thing.has_children"),
    ]
    status, _, _ = await alice.call("GET", f"/api/things/{lens['id']}")
    assert status == 404
    await alice.ok("GET", f"/api/things/{box['id']}")

    # Moved up: what it held stays, at the top level now.
    body = await alice.ok(
        "POST",
        "/api/things:bulk",
        {"action": "delete", "ids": [box["id"]], "children": "move_to_parent"},
    )
    assert outcomes(body) == [(box["id"], "done", None)]
    assert (await alice.ok("GET", f"/api/things/{cable['id']}"))["parent_id"] is None


async def test_a_thing_deleted_with_one_named_before_it_is_done_and_one_never_there_is_not(
    api_database,
) -> None:
    alice = await member(api_database, "bulksubtree")
    rack = await alice.thing("Rack", is_place=True)
    server = await alice.thing("Server", parent_id=rack["id"])
    missing = str(uuid4())
    body = await alice.ok(
        "POST",
        "/api/things:bulk",
        {
            "action": "delete",
            "ids": [rack["id"], server["id"], missing],
            "children": "delete_subtree",
        },
    )
    assert outcomes(body) == [
        (rack["id"], "done", None),
        (server["id"], "done", None),
        (missing, "failed", "thing.not_found"),
    ]
    assert (await alice.ok("GET", "/api/things"))["items"] == []


def without_ids(body: dict) -> list[dict]:
    return [{key: value for key, value in one.items() if key != "id"} for one in body["results"]]


async def test_another_workspaces_things_answer_as_never_existing_ones_and_stay_as_they_were(
    api_database,
) -> None:
    alice = await member(api_database, "bulkalice")
    bob = await member(api_database, "bulkbob")
    bobs = await bob.thing("Bob's lens")
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wishlist"})
    for payload in (
        {"action": "status", "status": "gone"},
        {"action": "delete", "children": "delete_subtree"},
        {"action": "move", "parent_id": None},
    ):
        body = await alice.ok("POST", "/api/things:bulk", {**payload, "ids": [bobs["id"]]})
        assert outcomes(body) == [(bobs["id"], "failed", "thing.not_found")], payload
        absent = await alice.ok("POST", "/api/things:bulk", {**payload, "ids": [str(uuid4())]})
        assert without_ids(body) == without_ids(absent), payload
    body = await alice.ok(
        "POST", f"/api/lists/{wishlist['id']}/items:bulk", {"thing_ids": [bobs["id"]]}
    )
    absent = await alice.ok(
        "POST", f"/api/lists/{wishlist['id']}/items:bulk", {"thing_ids": [str(uuid4())]}
    )
    assert outcomes(body) == [(bobs["id"], "failed", "thing.not_found")]
    assert without_ids(body) == without_ids(absent)
    assert (await bob.ok("GET", f"/api/things/{bobs['id']}"))["status"] == "owned"

    # Bob's static list: as one that never existed, and it takes nothing.
    bobs_list = await bob.ok("POST", "/api/lists", {"kind": "static", "name": "Bob's"})
    mine = await alice.thing("Lens")
    answers = []
    for list_id in (bobs_list["id"], str(uuid4())):
        status, body, _ = await alice.call(
            "POST", f"/api/lists/{list_id}/items:bulk", {"thing_ids": [mine["id"]]}
        )
        answers.append((status, body["detail"]["code"]))
    assert answers == [(404, "list.not_found")] * 2
    assert (await bob.ok("GET", f"/api/lists/{bobs_list['id']}/items"))["items"] == []


async def test_a_viewer_may_change_nothing_in_bulk_and_an_editor_may(api_database) -> None:
    alice = await member(api_database, "bulkowner")
    lens = await alice.thing("Lens")
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wishlist"})
    viewer = await _joined(api_database, alice, "bulkviewer", "viewer")
    editor = await _joined(api_database, alice, "bulkeditor", "editor")
    status_change = {"action": "status", "ids": [lens["id"]], "status": "wanted"}
    to_list = {"thing_ids": [lens["id"]]}

    status, body = await viewer("POST", "/api/things:bulk", status_change)
    assert status == 403, body
    status, body = await viewer("POST", f"/api/lists/{wishlist['id']}/items:bulk", to_list)
    assert status == 403, body
    assert (await alice.ok("GET", f"/api/things/{lens['id']}"))["status"] == "owned"
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}/items"))["items"] == []

    status, body = await editor("POST", "/api/things:bulk", status_change)
    assert status == 200 and body["done"] == 1, body
    status, body = await editor("POST", f"/api/lists/{wishlist['id']}/items:bulk", to_list)
    assert status == 200 and body["done"] == 1, body


@pytest.mark.parametrize(
    "ids",
    [[], "twice", "too many"],
    ids=["none", "one twice", "over 200"],
)
async def test_a_bulk_request_names_between_one_and_200_things_each_once(api_database, ids) -> None:
    alice = await member(api_database, "bulkbounds")
    lens = await alice.thing("Lens")
    if ids == "twice":
        ids = [lens["id"], lens["id"]]
    elif ids == "too many":
        ids = [str(uuid4()) for _ in range(201)]
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wishlist"})
    status, _, _ = await alice.call(
        "POST", "/api/things:bulk", {"action": "status", "ids": ids, "status": "gone"}
    )
    assert status == 422
    status, _, _ = await alice.call(
        "POST", f"/api/lists/{wishlist['id']}/items:bulk", {"thing_ids": ids}
    )
    assert status == 422
    assert (await alice.ok("GET", f"/api/things/{lens['id']}"))["status"] == "owned"


async def test_things_put_in_a_list_in_bulk_come_last_and_one_already_in_it_is_unchanged(
    api_database,
) -> None:
    alice = await member(api_database, "bulklist")
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wishlist"})
    things = {name: await alice.thing(name) for name in ("Lens", "Amp", "Tripod")}
    await alice.ok(
        "POST",
        f"/api/lists/{wishlist['id']}/items",
        {"thing_id": things["Amp"]["id"], "note": "the old one"},
    )
    missing = str(uuid4())
    ids = [things["Tripod"]["id"], things["Amp"]["id"], missing, things["Lens"]["id"]]
    body = await alice.ok(
        "POST",
        f"/api/lists/{wishlist['id']}/items:bulk",
        {"thing_ids": ids, "note": "for Dad"},
    )
    assert outcomes(body) == [
        (things["Tripod"]["id"], "done", None),
        (things["Amp"]["id"], "unchanged", None),
        (missing, "failed", "thing.not_found"),
        (things["Lens"]["id"], "done", None),
    ]
    assert (body["done"], body["unchanged"], body["failed"]) == (2, 1, 1)
    items = (await alice.ok("GET", f"/api/lists/{wishlist['id']}/items"))["items"]
    assert [(item["thing"]["name"], item["note"]) for item in items] == [
        ("Amp", "the old one"),
        ("Tripod", "for Dad"),
        ("Lens", "for Dad"),
    ]


async def test_a_list_with_no_room_fails_the_things_past_its_limit(
    api_database, monkeypatch
) -> None:
    from app.application.lists import commands

    monkeypatch.setattr(commands, "MAX_ITEMS", 2)
    alice = await member(api_database, "bulklimit")
    wishlist = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Wishlist"})
    ids = [(await alice.thing(name))["id"] for name in ("A", "B", "C")]
    body = await alice.ok("POST", f"/api/lists/{wishlist['id']}/items:bulk", {"thing_ids": ids})
    assert [one["outcome"] for one in body["results"]] == ["done", "done", "failed"]
    assert body["results"][2]["code"] == "list.item_limit"


async def test_a_list_that_is_not_there_or_not_static_takes_nothing(api_database) -> None:
    alice = await member(api_database, "bulknolist")
    lens = await alice.thing("Lens")
    dynamic = await alice.ok("POST", "/api/lists", {"name": "Servers", "q": "class:server"})
    status, body, _ = await alice.call(
        "POST", f"/api/lists/{dynamic['id']}/items:bulk", {"thing_ids": [lens["id"]]}
    )
    assert status == 409 and body["detail"]["code"] == "list.not_static", body
    status, body, _ = await alice.call(
        "POST", f"/api/lists/{uuid4()}/items:bulk", {"thing_ids": [lens["id"]]}
    )
    assert status == 404 and body["detail"]["code"] == "list.not_found", body
    assert (await alice.ok("GET", f"/api/things/{lens['id']}/lists"))["items"] == []
