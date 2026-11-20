"""Static lists: the Things put in a list by hand, in the list's own order,
each with a short note. A dynamic list holds what its search finds and takes
no Things; a static one takes no search or filters."""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import event

from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _static(owner, name: str = "Wishlist", **state) -> dict:
    return await owner.ok("POST", "/api/lists", {"kind": "static", "name": name, **state})


async def _names(owner, list_id: str, **query) -> list[str]:
    body = await owner.ok("GET", f"/api/lists/{list_id}/items", **query)
    assert body["total"] == len(body["items"])
    return [item["thing"]["name"] for item in body["items"]]


async def test_a_static_list_keeps_its_things_in_the_order_they_were_put_in(api_database) -> None:
    alice = await member(api_database, "static")
    wishlist = await _static(alice)
    assert (wishlist["kind"], wishlist["sort"], wishlist["item_count"]) == ("static", "manual", 0)
    things = {name: await alice.thing(name) for name in ("Lens", "Amp", "Tripod")}
    for name in ("Lens", "Amp", "Tripod"):
        await alice.ok(
            "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": things[name]["id"]}
        )
    assert await _names(alice, wishlist["id"]) == ["Lens", "Amp", "Tripod"]
    (listed,) = (await alice.ok("GET", "/api/lists"))["items"]
    assert listed["item_count"] == 3

    # The same Thing twice is refused; a Thing of nowhere is not found.
    status, body, _ = await alice.call(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": things["Amp"]["id"]}
    )
    assert status == 409 and body["detail"]["code"] == "list.item_exists"
    status, body, _ = await alice.call(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": str(uuid4())}
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found"


async def test_positions_stay_0_1_2_after_a_thing_of_the_list_is_deleted(api_database) -> None:
    alice = await member(api_database, "gap")
    wishlist = await _static(alice)
    ids = {}
    for name in ("A", "B", "C"):
        ids[name] = (await alice.thing(name))["id"]
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": ids[name]})

    await alice.ok("DELETE", f"/api/things/{ids['B']}")

    body = await alice.ok("GET", f"/api/lists/{wishlist['id']}/items")
    assert [(item["thing"]["name"], item["position"]) for item in body["items"]] == [
        ("A", 0),
        ("C", 1),
    ]
    by_name = await alice.ok("GET", f"/api/lists/{wishlist['id']}/items", sort="name")
    assert [item["position"] for item in by_name["items"]] == [0, 1]
    added = await alice.ok(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": (await alice.thing("D"))["id"]}
    )
    assert added["position"] == 2


async def test_a_new_order_stays_and_an_order_of_other_things_is_refused(api_database) -> None:
    alice = await member(api_database, "order")
    wishlist = await _static(alice)
    ids = {}
    for name in ("A", "B", "C", "D"):
        ids[name] = (await alice.thing(name))["id"]
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": ids[name]})

    moved = [ids[name] for name in ("C", "A", "D", "B")]
    assert (await alice.ok("PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": moved}))[
        "thing_ids"
    ] == moved
    assert await _names(alice, wishlist["id"]) == ["C", "A", "D", "B"]

    # Taken out, the others keep their order; put in again, it comes last.
    await alice.ok("DELETE", f"/api/lists/{wishlist['id']}/items/{ids['A']}")
    assert await _names(alice, wishlist["id"]) == ["C", "D", "B"]
    added = await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": ids["A"]})
    assert added["position"] == 3
    body = await alice.ok("GET", f"/api/lists/{wishlist['id']}/items")
    assert [item["position"] for item in body["items"]] == [0, 1, 2, 3]

    # An order missing a Thing, naming one it does not hold, or one twice: refused, nothing moves.
    for order in (
        [ids[name] for name in ("C", "D", "B")],
        [ids[name] for name in ("C", "D", "B")] + [str(uuid4())],
    ):
        status, body, _ = await alice.call(
            "PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": order}
        )
        assert status == 409 and body["detail"]["code"] == "list.order_stale", order
    status, _body, _ = await alice.call(
        "PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": [ids["C"], ids["C"]]}
    )
    assert status == 422
    assert await _names(alice, wishlist["id"]) == ["C", "D", "B", "A"]


async def test_each_thing_has_its_own_note_in_each_list(api_database) -> None:
    alice = await member(api_database, "notes")
    wishlist = await _static(alice)
    gifts = await _static(alice, "Gifts")
    lens = await alice.thing("Lens")
    made = await alice.ok(
        "POST",
        f"/api/lists/{wishlist['id']}/items",
        {"thing_id": lens["id"], "note": "  the 50mm one  "},
    )
    assert made["note"] == "the 50mm one" and made["thing"]["name"] == "Lens"
    await alice.ok("POST", f"/api/lists/{gifts['id']}/items", {"thing_id": lens["id"]})

    changed = await alice.ok(
        "PATCH", f"/api/lists/{wishlist['id']}/items/{lens['id']}", {"note": "f/1.8, used is fine"}
    )
    assert changed["note"] == "f/1.8, used is fine"
    ((wish,), (gift,)) = [
        (await alice.ok("GET", f"/api/lists/{one['id']}/items"))["items"]
        for one in (wishlist, gifts)
    ]
    assert (wish["note"], gift["note"]) == ("f/1.8, used is fine", None)
    cleared = await alice.ok(
        "PATCH", f"/api/lists/{wishlist['id']}/items/{lens['id']}", {"note": " "}
    )
    assert cleared["note"] is None
    for note in ("x" * 201, "two\nlines"):
        status, _body, _ = await alice.call(
            "PATCH", f"/api/lists/{wishlist['id']}/items/{lens['id']}", {"note": note}
        )
        assert status == 422, note
    other = await alice.thing("Not in it")
    status, body, _ = await alice.call(
        "PATCH", f"/api/lists/{wishlist['id']}/items/{other['id']}", {"note": "x"}
    )
    assert status == 404 and body["detail"]["code"] == "list.item_not_found"


async def test_a_static_list_shows_its_things_in_another_sort_with_their_fields(
    api_database,
) -> None:
    alice = await member(api_database, "sorted")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "number"}]}
    )
    (ram,) = (item["id"] for item in server["fields"])
    wishlist = await _static(alice, view="table", columns=["name", "server.ram"])
    for name, gb in (("Mid", "64"), ("Big", "256"), ("Small", "16")):
        thing = await alice.thing(
            name, class_ids=[server["id"]], field_values=[{"field_id": ram, "value": gb}]
        )
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": thing["id"]})
    await alice.thing("Huge, not in the list", class_ids=[server["id"]])

    await alice.ok(
        "PATCH",
        f"/api/lists/{wishlist['id']}",
        {"sort": "field", "sort_field": "server.ram", "direction": "desc"},
    )
    body = await alice.ok("GET", f"/api/lists/{wishlist['id']}/items", fields="server.ram")
    assert [(item["thing"]["name"], item["thing"]["fields"]) for item in body["items"]] == [
        ("Big", {"server.ram": "256"}),
        ("Mid", {"server.ram": "64"}),
        ("Small", {"server.ram": "16"}),
    ]
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"sort": "name"})
    assert await _names(alice, wishlist["id"]) == ["Big", "Mid", "Small"]
    # Back to its own order, the order it was put in.
    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"sort": "manual"})
    assert await _names(alice, wishlist["id"]) == ["Mid", "Big", "Small"]

    # Another sort asked for once (a viewer's, say) leaves the list's own as it is.
    assert await _names(alice, wishlist["id"], sort="name") == ["Big", "Mid", "Small"]
    assert await _names(
        alice, wishlist["id"], sort="field", sort_field="server.ram", direction="asc"
    ) == ["Small", "Mid", "Big"]
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}"))["sort"] == "manual"
    for query in ({"direction": "asc"}, {"sort": "manual", "direction": "asc"}, {"sort": "field"}):
        status, _body, _ = await alice.call("GET", f"/api/lists/{wishlist['id']}/items", **query)
        assert status == 422, query


async def test_each_kind_refuses_what_belongs_to_the_other(api_database) -> None:
    alice = await member(api_database, "kinds")
    garage = await alice.thing("Garage", is_place=True)
    for filters in ({"q": "lens"}, {"status": "wanted"}, {"tag": "x"}, {"place_id": garage["id"]}):
        status, body, _ = await alice.call(
            "POST", "/api/lists", {"kind": "static", "name": "s", **filters}
        )
        assert status == 422 and body["detail"]["code"] == "list.static_filters", filters
    status, body, _ = await alice.call("POST", "/api/lists", {"name": "d", "sort": "manual"})
    assert status == 422 and body["detail"]["code"] == "list.manual_sort"
    status, _body, _ = await alice.call(
        "POST", "/api/lists", {"kind": "static", "name": "s", "sort": "manual", "direction": "asc"}
    )
    assert status == 422

    static = await _static(alice)
    dynamic = await alice.ok("POST", "/api/lists", {"name": "Wanted", "status": "wanted"})
    status, body, _ = await alice.call("PATCH", f"/api/lists/{static['id']}", {"q": "lens"})
    assert status == 422 and body["detail"]["code"] == "list.static_filters"
    status, body, _ = await alice.call("PATCH", f"/api/lists/{dynamic['id']}", {"sort": "manual"})
    assert status == 422 and body["detail"]["code"] == "list.manual_sort"
    # A list keeps its kind.
    status, _body, _ = await alice.call("PATCH", f"/api/lists/{dynamic['id']}", {"kind": "static"})
    assert status == 422

    lens = await alice.thing("Lens")
    for method, path, payload in (
        ("GET", f"/api/lists/{dynamic['id']}/items", None),
        ("POST", f"/api/lists/{dynamic['id']}/items", {"thing_id": lens["id"]}),
        ("PUT", f"/api/lists/{dynamic['id']}/order", {"thing_ids": []}),
    ):
        status, body, _ = await alice.call(method, path, payload)
        assert status == 409 and body["detail"]["code"] == "list.not_static", (method, path)
    kept = {one["id"]: one for one in (await alice.ok("GET", "/api/lists"))["items"]}
    assert kept[static["id"]]["q"] == "" and kept[dynamic["id"]]["sort"] == "name"


async def test_a_deleted_thing_leaves_every_list_and_a_deleted_list_leaves_the_things(
    api_database,
) -> None:
    alice = await member(api_database, "cascade")
    wishlist = await _static(alice)
    gifts = await _static(alice, "Gifts")
    lens = await alice.thing("Lens")
    amp = await alice.thing("Amp")
    for one in (wishlist, gifts):
        for thing in (lens, amp):
            await alice.ok("POST", f"/api/lists/{one['id']}/items", {"thing_id": thing["id"]})
    held = await alice.ok("GET", f"/api/things/{lens['id']}/lists")
    assert [one["name"] for one in held["items"]] == ["Gifts", "Wishlist"]

    await alice.ok("DELETE", f"/api/things/{lens['id']}")
    assert await _names(alice, wishlist["id"]) == ["Amp"]
    assert await _names(alice, gifts["id"]) == ["Amp"]
    counts = {
        one["name"]: one["item_count"] for one in (await alice.ok("GET", "/api/lists"))["items"]
    }
    assert counts == {"Gifts": 1, "Wishlist": 1}
    status, _body, _ = await alice.call("GET", f"/api/things/{lens['id']}/lists")
    assert status == 404

    await alice.ok("DELETE", f"/api/lists/{gifts['id']}")
    assert (await alice.ok("GET", f"/api/things/{amp['id']}"))["name"] == "Amp"
    assert [
        one["name"] for one in (await alice.ok("GET", f"/api/things/{amp['id']}/lists"))["items"]
    ] == ["Wishlist"]


async def test_a_viewer_reads_a_static_list_and_cannot_change_what_it_holds(api_database) -> None:
    alice = await member(api_database, "items-owner")
    wishlist = await _static(alice)
    lens = await alice.thing("Lens")
    amp = await alice.thing("Amp")
    await alice.ok(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": lens["id"], "note": "50mm"}
    )
    viewer = await _joined(api_database, alice, "items-viewer", "viewer")
    status, body = await viewer("GET", f"/api/lists/{wishlist['id']}/items")
    assert status == 200 and [(i["thing"]["name"], i["note"]) for i in body["items"]] == [
        ("Lens", "50mm")
    ]
    status, body = await viewer("GET", f"/api/things/{lens['id']}/lists")
    assert status == 200 and [one["name"] for one in body["items"]] == ["Wishlist"]
    for method, path, payload in (
        ("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": amp["id"]}),
        ("PATCH", f"/api/lists/{wishlist['id']}/items/{lens['id']}", {"note": "x"}),
        ("DELETE", f"/api/lists/{wishlist['id']}/items/{lens['id']}", None),
        ("PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": [lens["id"]]}),
    ):
        status, _body = await viewer(method, path, payload)
        assert status == 403, (method, path, status)

    editor = await _joined(api_database, alice, "items-editor", "editor")
    status, _body = await editor(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": amp["id"]}
    )
    assert status == 201
    status, _body = await editor(
        "PUT", f"/api/lists/{wishlist['id']}/order", {"thing_ids": [amp["id"], lens["id"]]}
    )
    assert status == 200
    assert await _names(alice, wishlist["id"]) == ["Amp", "Lens"]


async def test_another_workspace_neither_sees_nor_fills_a_static_list(api_database) -> None:
    alice = await member(api_database, "iso-a")
    bob = await member(api_database, "iso-b")
    wishlist = await _static(bob)
    bobs_lens = await bob.thing("Bob's lens")
    alices_amp = await alice.thing("Alice's amp")
    await bob.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": bobs_lens["id"]})
    for method, path, payload in (
        ("GET", f"/api/lists/{wishlist['id']}/items", None),
        ("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": alices_amp["id"]}),
        ("DELETE", f"/api/lists/{wishlist['id']}/items/{bobs_lens['id']}", None),
        ("GET", f"/api/things/{bobs_lens['id']}/lists", None),
    ):
        status, _body, _ = await alice.call(method, path, payload)
        assert status == 404, (method, path, status)
    # Nor does a list of Alice's take Bob's Thing.
    mine = await _static(alice)
    status, body, _ = await alice.call(
        "POST", f"/api/lists/{mine['id']}/items", {"thing_id": bobs_lens["id"]}
    )
    assert status == 404 and body["detail"]["code"] == "thing.not_found"
    assert await _names(bob, wishlist["id"]) == ["Bob's lens"]


async def test_a_static_list_takes_the_same_statements_for_few_things_as_for_many(
    api_database,
) -> None:
    alice = await member(api_database, "n-plus-one")
    server = await alice.ok(
        "POST", "/api/classes", {"name": "Server", "fields": [{"name": "RAM", "type": "number"}]}
    )
    (ram,) = (item["id"] for item in server["fields"])
    wishlist = await _static(alice, view="table", columns=["name", "server.ram", "place"])
    garage = await alice.thing("Garage", is_place=True)

    async def put_in(count: int) -> None:
        for index in range(count):
            thing = await alice.thing(
                f"Rack {uuid4().hex[:6]}",
                parent_id=garage["id"],
                class_ids=[server["id"]],
                field_values=[{"field_id": ram, "value": str(index)}],
                tags=["homelab"],
            )
            await alice.ok(
                "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": thing["id"], "note": "n"}
            )

    statements: list[str] = []

    def count(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    async def statements_for_list() -> tuple[int, int]:
        statements.clear()
        event.listen(api_database.engine.sync_engine, "before_cursor_execute", count)
        try:
            body = await alice.ok("GET", f"/api/lists/{wishlist['id']}/items", fields="server.ram")
        finally:
            event.remove(api_database.engine.sync_engine, "before_cursor_execute", count)
        assert all(item["thing"]["fields"] for item in body["items"])
        return len(statements), len(body["items"])

    await put_in(2)
    few, listed = await statements_for_list()
    assert listed == 2
    await put_in(12)
    many, listed = await statements_for_list()
    assert listed == 14
    assert many == few, (few, many)
