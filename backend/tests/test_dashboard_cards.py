"""Dashboard cards: the workspace's own order of the dashboard's cards, each
shown or hidden, and cards from lists that count, add up, average or rank a
list's Things on the server. Shared by the workspace: owners and editors
change them, a viewer reads them."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BUILTINS = [
    "counts",
    "recently_added",
    "places",
    "paid",
    "warranties_ending",
    "maintenance_due",
    "needs_attention",
    "classes",
]


async def _cards(who) -> dict:
    return await who.ok("GET", "/api/dashboard/cards")


async def _card(who, list_id: str, aggregate: str, **body) -> dict:
    return await who.ok(
        "POST", "/api/dashboard/cards", {"list_id": list_id, "aggregate": aggregate, **body}
    )


async def _currency(who, code: str) -> None:
    await who.ok("PUT", "/api/settings", {"default_currency": code})


async def _servers(alice) -> dict:
    """A Server class with RAM in GB, and a dynamic list of its Things."""

    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "RAM", "type": "number", "unit": "GB"},
                {"name": "Board", "type": "text"},
            ],
        },
    )
    ram = server["fields"][0]["id"]
    for name, gb in (
        ("Hulk", "128"),
        ("Bolt", "16"),
        ("Cube", "9"),
        ("Atom", "64.5"),
        ("Zed", None),
    ):
        values = [{"field_id": ram, "value": gb}] if gb is not None else []
        await alice.thing(name, class_ids=[server["id"]], field_values=values)
    # Not a server: outside the list, and without the class it has no RAM.
    await alice.thing("Lamp")
    return await alice.ok("POST", "/api/lists", {"name": "Servers", "q": "class:server"})


async def test_a_workspace_without_a_layout_sees_every_built_in_card_in_order(
    api_database,
) -> None:
    alice = await member(api_database, "fresh")
    body = await _cards(alice)
    assert [card["key"] for card in body["cards"]] == BUILTINS
    assert not any(card["hidden"] for card in body["cards"])
    assert body["can_edit"] is True


async def test_a_count_card_counts_exactly_the_lists_things(api_database) -> None:
    alice = await member(api_database, "count")
    # A wishlist is what is wanted: no implicit "owned" narrows a card.
    for name, status in (("Lens", "wanted"), ("Amp", "wanted"), ("Desk", "owned")):
        await alice.thing(name, status=status)
    wanted = await alice.ok("POST", "/api/lists", {"name": "Wanted", "status": "wanted"})
    picked = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Picked"})
    desk = (await alice.ok("GET", "/api/things", q="desk"))["items"][0]
    await alice.ok("POST", f"/api/lists/{picked['id']}/items", {"thing_id": desk["id"]})

    dynamic = await _card(alice, wanted["id"], "count")
    static = await _card(alice, picked["id"], "count", title="On my desk")
    assert dynamic["result"]["things"] == 2 and dynamic["title"] == "Wanted"
    assert static["result"]["things"] == 1 and static["title"] == "On my desk"
    assert dynamic["list"] == {"id": wanted["id"], "name": "Wanted", "kind": "dynamic"}


async def test_a_price_sum_is_one_line_per_currency_never_converted(api_database) -> None:
    alice = await member(api_database, "sum")
    # The default currency first, though fewer Things are priced in it.
    await _currency(alice, "USD")
    await alice.thing("Battery", price="4.20", currency="USD", quantity=3)
    await alice.thing("Drill", price="120", currency="EUR")
    await alice.thing("Saw", price="80.50", currency="EUR")
    await alice.thing("Rag")
    tools = await alice.ok("POST", "/api/lists", {"name": "Tools", "q": "-is:place"})

    card = await _card(alice, tools["id"], "sum", field="price")
    result = card["result"]
    # A price times its quantity, per currency, never converted.
    assert result["lines"] == [
        {"currency": "USD", "amount": "12.60", "things": 1},
        {"currency": "EUR", "amount": "200.50", "things": 2},
    ]
    assert (result["things"], result["valued"]) == (4, 3)
    assert card["field_label"] == "Price"

    # An average reads the price of one, per currency.
    average = await _card(alice, tools["id"], "avg", field="price")
    assert average["result"]["lines"] == [
        {"currency": "USD", "amount": "4.20", "things": 1},
        {"currency": "EUR", "amount": "100.25", "things": 2},
    ]


async def test_a_number_field_adds_up_and_averages_the_things_with_a_value(api_database) -> None:
    alice = await member(api_database, "ram")
    servers = await _servers(alice)

    total = await _card(alice, servers["id"], "sum", field="server.ram")
    assert total["result"] == {
        "error": None,
        "things": 5,
        "valued": 4,
        "lines": None,
        "amount": "217.5",
        "unit": "GB",
        "rows": None,
        "others": None,
    }
    assert (total["field_label"], total["unit"]) == ("RAM", "GB")
    average = await _card(alice, servers["id"], "avg", field="Server.RAM")
    assert (average["result"]["amount"], average["result"]["valued"]) == ("54.38", 4)


async def test_a_top_card_ranks_the_largest_values_first(api_database) -> None:
    alice = await member(api_database, "top")
    servers = await _servers(alice)
    top = await _card(alice, servers["id"], "top", field="server.ram", top_n=3)
    assert [(row["thing"]["name"], row["value"]) for row in top["result"]["rows"]] == [
        ("Hulk", "128"),
        ("Atom", "64.5"),
        ("Bolt", "16"),
    ]


async def test_a_top_by_price_ranks_the_default_currency_and_counts_the_others(
    api_database,
) -> None:
    alice = await member(api_database, "topprice")
    await _currency(alice, "UAH")
    await alice.thing("Fridge", price="21999", currency="UAH")
    await alice.thing("Kettle", price="1200", currency="UAH")
    await alice.thing("Mixer", price="99999", currency="USD")
    await alice.thing("Cup")
    everything = await alice.ok("POST", "/api/lists", {"name": "All"})

    top = await _card(alice, everything["id"], "top", field="price", top_n=5)
    rows = top["result"]["rows"]
    assert [(row["thing"]["name"], row["value"], row["currency"]) for row in rows] == [
        ("Fridge", "21999.00", "UAH"),
        ("Kettle", "1200.00", "UAH"),
    ]
    assert top["result"]["others"] == 1


async def test_a_list_whose_search_no_longer_reads_still_shows_its_card(api_database) -> None:
    alice = await member(api_database, "broken")
    await alice.thing("Lamp")
    lamps = await alice.ok("POST", "/api/lists", {"name": "Lamps", "q": "lamp"})
    card = await _card(alice, lamps["id"], "count")
    assert card["result"]["things"] == 1
    # Saved before the language read it otherwise: an unclosed quote.
    async with api_database.session_factory() as db:
        from sqlalchemy import update

        from db.models import ThingList

        await db.execute(update(ThingList).where(ThingList.name == "Lamps").values(q='name:"lamp'))
        await db.commit()
    (shown,) = [item for item in (await _cards(alice))["cards"] if item["kind"] == "list"]
    assert shown["result"]["error"] == "query" and shown["title"] == "Lamps"


async def test_a_card_takes_only_the_price_or_a_number_field_and_a_fitting_shape(
    api_database,
) -> None:
    alice = await member(api_database, "fields")
    servers = await _servers(alice)
    for body in (
        {"aggregate": "sum", "field": "server.board"},  # text
        {"aggregate": "sum", "field": "server.nothing"},
        {"aggregate": "avg", "field": "name"},
    ):
        status, reply, _ = await alice.call(
            "POST", "/api/dashboard/cards", {"list_id": servers["id"], **body}
        )
        assert status == 422 and reply["detail"]["code"] == "dashboard.field_invalid", body
    for body in (
        {"aggregate": "count", "field": "price"},
        {"aggregate": "sum"},
        {"aggregate": "top", "field": "price"},
        {"aggregate": "sum", "field": "price", "top_n": 3},
        {"aggregate": "top", "field": "price", "top_n": 21},
    ):
        status, _reply, _ = await alice.call(
            "POST", "/api/dashboard/cards", {"list_id": servers["id"], **body}
        )
        assert status == 422, body
    assert [card["kind"] for card in (await _cards(alice))["cards"]] == ["builtin"] * 8

    # A changed aggregate drops the field and top of the one before.
    card = await _card(alice, servers["id"], "top", field="price", top_n=3)
    counted = await alice.ok("PATCH", f"/api/dashboard/cards/{card['id']}", {"aggregate": "count"})
    assert (counted["field"], counted["top_n"], counted["result"]["things"]) == (None, None, 5)
    status, reply, _ = await alice.call(
        "PATCH", f"/api/dashboard/cards/{card['id']}", {"aggregate": "sum"}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_shape"


async def test_another_workspaces_list_is_not_found(api_database) -> None:
    alice = await member(api_database, "mine")
    bob = await member(api_database, "theirs")
    theirs = await bob.ok("POST", "/api/lists", {"name": "Bob's"})
    for path in ("/api/dashboard/cards", "/api/dashboard/cards/preview"):
        status, reply, _ = await alice.call(
            "POST", path, {"list_id": theirs["id"], "aggregate": "count"}
        )
        assert status == 404 and reply["detail"]["code"] == "list.not_found", path
    mine = await alice.ok("POST", "/api/lists", {"name": "Mine"})
    card = await _card(alice, mine["id"], "count")
    status, _reply, _ = await bob.call("DELETE", f"/api/dashboard/cards/{card['id']}")
    assert status == 404


async def test_a_preview_computes_a_card_without_adding_it(api_database) -> None:
    alice = await member(api_database, "preview")
    servers = await _servers(alice)
    preview = await alice.ok(
        "POST",
        "/api/dashboard/cards/preview",
        {"list_id": servers["id"], "aggregate": "sum", "field": "server.ram"},
    )
    assert (preview["title"], preview["unit"], preview["result"]["amount"]) == (
        "Servers",
        "GB",
        "217.5",
    )
    assert len((await _cards(alice))["cards"]) == len(BUILTINS)


async def test_a_dashboard_holds_twelve_cards_from_lists(api_database) -> None:
    alice = await member(api_database, "cap")
    things = await alice.ok("POST", "/api/lists", {"name": "Things"})
    for _ in range(12):
        await _card(alice, things["id"], "count")
    status, reply, _ = await alice.call(
        "POST", "/api/dashboard/cards", {"list_id": things["id"], "aggregate": "count"}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_limit"


async def test_a_deleted_list_takes_its_cards_with_it(api_database) -> None:
    alice = await member(api_database, "cascade")
    doomed = await alice.ok("POST", "/api/lists", {"name": "Doomed"})
    kept = await alice.ok("POST", "/api/lists", {"name": "Kept"})
    await _card(alice, doomed["id"], "count")
    stays = await _card(alice, kept["id"], "count")
    await alice.ok("DELETE", f"/api/lists/{doomed['id']}")
    keys = [card["key"] for card in (await _cards(alice))["cards"]]
    assert keys == [*BUILTINS, stays["id"]]


async def test_a_layout_keeps_its_order_and_hidden_cards(api_database) -> None:
    alice = await member(api_database, "layout")
    things = await alice.ok("POST", "/api/lists", {"name": "Things"})
    card = await _card(alice, things["id"], "count")
    # A new card comes after the built-in ones.
    assert [item["key"] for item in (await _cards(alice))["cards"]] == [*BUILTINS, card["id"]]

    order = [card["id"], "paid", *[key for key in BUILTINS if key != "paid"]]
    saved = await alice.ok(
        "PUT", "/api/dashboard/layout", {"order": order, "hidden": ["classes", card["id"]]}
    )
    assert [item["key"] for item in saved["cards"]] == order
    again = (await _cards(alice))["cards"]
    assert [item["key"] for item in again] == order
    assert {item["key"] for item in again if item["hidden"]} == {"classes", card["id"]}

    # A built-in card is hidden, not removed.
    (classes,) = [item for item in again if item["key"] == "classes"]
    assert classes["id"] is None
    status, _reply, _ = await alice.call("DELETE", f"/api/dashboard/cards/{card['id']}")
    assert status == 204
    assert [item["key"] for item in (await _cards(alice))["cards"]] == order[1:]


async def test_a_built_in_card_cannot_be_removed(api_database) -> None:
    alice = await member(api_database, "builtin")
    await alice.ok("PUT", "/api/dashboard/layout", {"order": BUILTINS, "hidden": []})
    async with api_database.session_factory() as db:
        from sqlalchemy import select

        from db.models import DashboardCard

        builtin_id = (
            await db.execute(select(DashboardCard.id).where(DashboardCard.builtin_key == "paid"))
        ).scalar_one()
    status, reply, _ = await alice.call("DELETE", f"/api/dashboard/cards/{builtin_id}")
    assert status == 422 and reply["detail"]["code"] == "dashboard.builtin_card"


async def test_a_layout_of_other_cards_than_the_dashboard_has_is_refused(api_database) -> None:
    alice = await member(api_database, "stale")
    things = await alice.ok("POST", "/api/lists", {"name": "Things"})
    read = [card["key"] for card in (await _cards(alice))["cards"]]
    # Another editor adds a card meanwhile: the order read before misses it.
    added = await _card(alice, things["id"], "count")
    for order in (read, [*read, added["id"], str(uuid4())], [*read[1:], added["id"]]):
        status, reply, _ = await alice.call(
            "PUT", "/api/dashboard/layout", {"order": order, "hidden": []}
        )
        assert status == 409 and reply["detail"]["code"] == "dashboard.layout_stale", order
    assert [card["key"] for card in (await _cards(alice))["cards"]] == [*read, added["id"]]
    # A key is a built-in card's name or a card's id: nothing longer is read as one.
    status, _reply, _ = await alice.call(
        "PUT", "/api/dashboard/layout", {"order": ["x" * 37], "hidden": []}
    )
    assert status == 422


async def test_a_viewer_sees_the_shared_layout_and_cannot_change_it(api_database) -> None:
    alice = await member(api_database, "owner")
    things = await alice.ok("POST", "/api/lists", {"name": "Things"})
    card = await _card(alice, things["id"], "count")
    order = [card["id"], *BUILTINS]
    await alice.ok("PUT", "/api/dashboard/layout", {"order": order, "hidden": ["places"]})
    viewer = await _joined(api_database, alice, "viewer", "viewer")
    editor = await _joined(api_database, alice, "editor", "editor")

    status, body = await viewer("GET", "/api/dashboard/cards")
    assert status == 200 and body["can_edit"] is False
    assert [item["key"] for item in body["cards"]] == order
    for method, path, payload in (
        ("POST", "/api/dashboard/cards", {"list_id": things["id"], "aggregate": "count"}),
        ("POST", "/api/dashboard/cards/preview", {"list_id": things["id"], "aggregate": "count"}),
        ("PATCH", f"/api/dashboard/cards/{card['id']}", {"title": "Mine"}),
        ("DELETE", f"/api/dashboard/cards/{card['id']}", None),
        ("PUT", "/api/dashboard/layout", {"order": order[::-1], "hidden": []}),
    ):
        status, _body = await viewer(method, path, payload)
        assert status == 403, (method, path, status)

    status, body = await editor(
        "PUT", "/api/dashboard/layout", {"order": order[::-1], "hidden": []}
    )
    assert status == 200 and body["can_edit"] is True
    status, body = await viewer("GET", "/api/dashboard/cards")
    assert [item["key"] for item in body["cards"]] == order[::-1]
