"""Dashboards and their cards: a workspace's shared dashboard ("Home", of
the default cards the first time it is read), cards of a search's Things
counted, added up, averaged, ranked or listed on the server, groups of
tiles, each card in a column or across the row, shown or hidden. Owners and
editors change a shared dashboard; a viewer reads it."""

from __future__ import annotations

from uuid import UUID, uuid4

import pytest
from sqlalchemy import select

from db.models import Dashboard, DashboardCard
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BUILTINS = [
    "recently_added",
    "places",
    "paid",
    "warranties_ending",
    "maintenance_due",
    "needs_attention",
    "classes",
]
# The built-in cards as a new Home has them: query cards, each its search in its format.
HOME_CARDS = [
    ("Recently added", "-is:place sort:added:desc", "tiles", 10),
    ("Places", "is:place !place sort:name", "places", 20),
    ("What it cost", "status:owned", "sum", None),
    ("Warranties ending", "status:owned warranty:-7d..+30d sort:warranty", "warranty", 8),
    ("Maintenance due", "status:owned", "due", 8),
    ("Needs attention", "status:owned", "missing", 5),
    ("Classes", "", "classes", 6),
]


async def legacy_builtins(api_database, who, keys=BUILTINS) -> list[UUID]:
    """Built-in rows on the member's Home after its cards, as a page made
    before 0031 holds them; their ids."""

    home = UUID(await _home(who))
    async with api_database.session_factory() as db:
        dashboard = await db.get(Dashboard, home)
        start = len(
            (
                await db.execute(select(DashboardCard.id).where(DashboardCard.dashboard_id == home))
            ).all()
        )
        rows = [
            DashboardCard(
                workspace_id=dashboard.workspace_id,
                dashboard_id=home,
                kind="builtin",
                builtin_key=key,
                position=start + index,
                column="wide" if key in ("recently_added", "places") else "narrow",
            )
            for index, key in enumerate(keys)
        ]
        db.add_all(rows)
        await db.commit()
        return [row.id for row in rows]


async def _home(who) -> str:
    body = await who.ok("GET", "/api/dashboards")
    return body["dashboards"][0]["id"]


async def _cards(who) -> dict:
    return await who.ok("GET", f"/api/dashboards/{await _home(who)}/cards")


async def _card(who, query: str, aggregate: str, **body) -> dict:
    return await who.ok(
        "POST",
        f"/api/dashboards/{await _home(who)}/cards",
        {"query": query, "aggregate": aggregate, **body},
    )


async def _currency(who, code: str) -> None:
    await who.ok("PUT", "/api/settings", {"default_currency": code})


def _layout(cards: list[dict]) -> list[dict]:
    return [
        {
            "key": card["key"],
            "column": card["column"],
            "span": card["span"],
            "hidden": card["hidden"],
        }
        for card in cards
    ]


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


async def test_a_workspace_gets_one_shared_home_of_the_default_cards(api_database) -> None:
    alice = await member(api_database, "fresh")
    first = await alice.ok("GET", "/api/dashboards")
    (home,) = first["dashboards"]
    assert (home["name"], home["scope"], home["can_edit"]) == ("Home", "shared", True)
    assert first["can_add_shared"] is True and first["last_id"] is None
    # Read again: the same one, not a second.
    assert (await alice.ok("GET", "/api/dashboards"))["dashboards"] == [home]

    body = await _cards(alice)
    counts, *builtins = body["cards"]
    # No built-in row: each is a query card, edited as any other.
    assert [
        (card["kind"], card["title"], card["query"], card["aggregate"], card["top_n"])
        for card in builtins
    ] == [("query", *card) for card in HOME_CARDS]
    assert builtins[2]["field"] == "price"
    assert all(card["click_through"] and card["key"] == card["id"] for card in builtins)
    async with api_database.session_factory() as db:
        kinds = (await db.execute(select(DashboardCard.kind))).scalars().all()
    assert "builtin" not in kinds
    assert (counts["kind"], counts["title"], counts["column"], counts["span"]) == (
        "group",
        None,
        "wide",
        "row",
    )
    assert [card["column"] for card in builtins] == ["wide", "wide", *["narrow"] * 5]
    assert [tile["label"] for tile in counts["tiles"]] == ["Things", "Places", "Wanted", "Gone"]
    assert not any(card["hidden"] for card in body["cards"])
    assert body["can_edit"] is True and body["dashboard"] == home


async def test_the_counts_group_counts_what_the_page_counted(api_database) -> None:
    alice = await member(api_database, "counts")
    garage = await alice.thing("Garage", is_place=True)
    await alice.thing("Shelf", is_place=True, parent_id=garage["id"])
    await alice.thing("Drill", parent_id=garage["id"])
    await alice.thing("Lens", status="wanted")
    await alice.thing("Old phone", status="gone")

    (counts,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    tiles = {tile["label"]: tile for tile in counts["tiles"]}
    assert {label: tile["result"]["things"] for label, tile in tiles.items()} == {
        "Things": 3,
        "Places": 2,
        "Wanted": 1,
        "Gone": 1,
    }
    # The notes: added this week, and the places at the top level.
    assert (tiles["Things"]["note"], tiles["Things"]["note_count"]) == ("+{n} this week", 3)
    assert (tiles["Places"]["note"], tiles["Places"]["note_count"]) == ("{n} top level", 1)
    assert (tiles["Wanted"]["tone"], tiles["Wanted"]["note_count"]) == ("brand", None)


async def test_a_count_card_counts_what_its_search_finds_a_list_exactly(api_database) -> None:
    alice = await member(api_database, "count")
    # A wishlist is what is wanted: no implicit "owned" narrows a card.
    for name, status in (("Lens", "wanted"), ("Amp", "wanted"), ("Desk", "owned")):
        await alice.thing(name, status=status)
    await alice.ok("POST", "/api/lists", {"name": "Wanted", "status": "wanted"})
    picked = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Picked"})
    desk = (await alice.ok("GET", "/api/things", q="desk"))["items"][0]
    await alice.ok("POST", f"/api/lists/{picked['id']}/items", {"thing_id": desk["id"]})

    dynamic = await _card(alice, 'list:"Wanted"', "count")
    static = await _card(alice, 'list:"picked"', "count", title="On my desk")
    everything = await _card(alice, "", "count")
    assert dynamic["result"]["things"] == 2 and dynamic["title"] == "Things"
    assert static["result"]["things"] == 1 and static["title"] == "On my desk"
    # An empty search is every Thing.
    assert everything["result"]["things"] == 3
    assert (dynamic["kind"], dynamic["query"], dynamic["click_through"]) == (
        "query",
        'list:"Wanted"',
        True,
    )


async def test_a_price_sum_is_one_line_per_currency_never_converted(api_database) -> None:
    alice = await member(api_database, "sum")
    # The default currency first, though fewer Things are priced in it.
    await _currency(alice, "USD")
    await alice.thing("Battery", price="4.20", currency="USD", quantity=3)
    await alice.thing("Drill", price="120", currency="EUR")
    await alice.thing("Saw", price="80.50", currency="EUR")
    await alice.thing("Rag")

    card = await _card(alice, "-is:place", "sum", field="price")
    result = card["result"]
    # A price times its quantity, per currency, never converted.
    assert result["lines"] == [
        {"currency": "USD", "amount": "12.60", "things": 1},
        {"currency": "EUR", "amount": "200.50", "things": 2},
    ]
    assert (result["things"], result["valued"]) == (4, 3)
    assert card["field_label"] == "Price"

    # An average reads the price of one, per currency.
    average = await _card(alice, "-is:place", "avg", field="price")
    assert average["result"]["lines"] == [
        {"currency": "USD", "amount": "4.20", "things": 1},
        {"currency": "EUR", "amount": "100.25", "things": 2},
    ]


async def test_a_number_field_adds_up_and_averages_the_things_with_a_value(api_database) -> None:
    alice = await member(api_database, "ram")
    await _servers(alice)

    total = await _card(alice, 'list:"Servers"', "sum", field="server.ram")
    assert (total["result"]["things"], total["result"]["valued"]) == (5, 4)
    assert (total["result"]["amount"], total["result"]["unit"]) == ("217.5", "GB")
    assert (total["field_label"], total["unit"]) == ("RAM", "GB")
    average = await _card(alice, "class:server", "avg", field="Server.RAM")
    assert (average["result"]["amount"], average["result"]["valued"]) == ("54.38", 4)


async def test_a_top_card_ranks_the_largest_values_first(api_database) -> None:
    alice = await member(api_database, "top")
    await _servers(alice)
    top = await _card(alice, "class:server", "top", field="server.ram", top_n=3)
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

    top = await _card(alice, "", "top", field="price", top_n=5)
    rows = top["result"]["rows"]
    assert [(row["thing"]["name"], row["value"], row["currency"]) for row in rows] == [
        ("Fridge", "21999.00", "UAH"),
        ("Kettle", "1200.00", "UAH"),
    ]
    assert top["result"]["others"] == 1


async def test_rows_are_the_first_things_in_the_searchs_own_sort(api_database) -> None:
    alice = await member(api_database, "rows")
    for name in ("Bolt", "Atom", "Cube", "Dart"):
        await alice.thing(name)
    by_name = await _card(alice, "", "rows", top_n=3)
    assert [row["thing"]["name"] for row in by_name["result"]["rows"]] == ["Atom", "Bolt", "Cube"]
    assert by_name["result"]["things"] == 4
    newest = await _card(alice, "sort:added:desc", "rows", top_n=2)
    assert [row["thing"]["name"] for row in newest["result"]["rows"]] == ["Dart", "Cube"]
    assert newest["result"]["rows"][0]["value"] is None


async def test_a_card_whose_list_is_gone_says_so_and_stays(api_database) -> None:
    alice = await member(api_database, "gone")
    await alice.thing("Lamp")
    lamps = await alice.ok("POST", "/api/lists", {"name": "Lamps", "q": "lamp"})
    card = await _card(alice, 'list:"Lamps"', "count", title="Lamps")
    assert card["result"]["things"] == 1
    await alice.ok("DELETE", f"/api/lists/{lamps['id']}")
    (shown,) = [item for item in (await _cards(alice))["cards"] if item["key"] == card["key"]]
    result = shown["result"]
    assert result["error"] == "query" and "Lamps" in result["message"]
    assert 'list:"Lamps"'[result["start"] : result["end"]] in ('"Lamps"', 'list:"Lamps"')
    assert shown["title"] == "Lamps"


async def test_a_search_that_does_not_read_is_refused_with_its_span(api_database) -> None:
    alice = await member(api_database, "badquery")
    home = await _home(alice)
    status, reply, _ = await alice.call(
        "POST", f"/api/dashboards/{home}/cards", {"query": 'name:"lamp', "aggregate": "count"}
    )
    assert status == 422 and reply["detail"]["code"] == "thing.query_invalid"
    assert {"start", "end"} <= set(reply["detail"]["params"])
    # A preview shows it on the card instead, so the box can underline it.
    preview = await alice.ok(
        "POST", "/api/dashboard-cards/preview", {"query": 'name:"lamp', "aggregate": "count"}
    )
    assert preview["result"]["error"] == "query" and preview["result"]["end"] > 0


async def test_a_card_takes_only_the_price_or_a_number_field_and_a_fitting_shape(
    api_database,
) -> None:
    alice = await member(api_database, "fields")
    await _servers(alice)
    home = await _home(alice)
    before = len((await _cards(alice))["cards"])
    for body in (
        {"aggregate": "sum", "field": "server.board"},  # text
        {"aggregate": "sum", "field": "server.nothing"},
        {"aggregate": "avg", "field": "name"},
    ):
        status, reply, _ = await alice.call(
            "POST", f"/api/dashboards/{home}/cards", {"query": "", **body}
        )
        assert status == 422 and reply["detail"]["code"] == "dashboard.field_invalid", body
    for body in (
        {"aggregate": "count", "field": "price"},
        {"aggregate": "sum"},
        {"aggregate": "top", "field": "price"},
        {"aggregate": "sum", "field": "price", "top_n": 3},
        {"aggregate": "top", "field": "price", "top_n": 21},
        {"aggregate": "rows"},
        {"aggregate": "rows", "field": "price", "top_n": 3},
        {"aggregate": "count", "column": "middle"},
    ):
        status, _reply, _ = await alice.call(
            "POST", f"/api/dashboards/{home}/cards", {"query": "", **body}
        )
        assert status == 422, body
    assert len((await _cards(alice))["cards"]) == before

    # A changed aggregate drops the field and top of the one before.
    card = await _card(alice, "class:server", "top", field="price", top_n=3)
    counted = await alice.ok("PATCH", f"/api/dashboard-cards/{card['id']}", {"aggregate": "count"})
    assert (counted["field"], counted["top_n"], counted["result"]["things"]) == (None, None, 5)
    status, reply, _ = await alice.call(
        "PATCH", f"/api/dashboard-cards/{card['id']}", {"aggregate": "sum"}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_shape"
    # The search and click-through change too.
    changed = await alice.ok(
        "PATCH",
        f"/api/dashboard-cards/{card['id']}",
        {"query": "lamp", "click_through": False},
    )
    assert (changed["query"], changed["click_through"], changed["result"]["things"]) == (
        "lamp",
        False,
        1,
    )


async def test_another_workspaces_dashboard_and_card_are_not_found(api_database) -> None:
    alice = await member(api_database, "mine")
    bob = await member(api_database, "theirs")
    theirs = await _home(bob)
    for method, path, body in (
        ("GET", f"/api/dashboards/{theirs}/cards", None),
        ("POST", f"/api/dashboards/{theirs}/cards", {"query": "", "aggregate": "count"}),
        ("PUT", f"/api/dashboards/{theirs}/layout", {"cards": []}),
    ):
        status, reply, _ = await alice.call(method, path, body)
        assert status == 404 and reply["detail"]["code"] == "dashboard.not_found", path
    card = await _card(alice, "", "count")
    for method, path, body in (
        ("DELETE", f"/api/dashboard-cards/{card['id']}", None),
        ("PATCH", f"/api/dashboard-cards/{card['id']}", {"title": "Mine"}),
        ("POST", f"/api/dashboard-cards/{card['id']}/duplicate", {}),
    ):
        status, _reply, _ = await bob.call(method, path, body)
        assert status == 404, path
    # Nor can a card be copied into another workspace's dashboard.
    status, reply, _ = await alice.call(
        "POST", f"/api/dashboard-cards/{card['id']}/duplicate", {"dashboard_id": theirs}
    )
    assert status == 404 and reply["detail"]["code"] == "dashboard.not_found"


async def test_a_preview_computes_a_card_without_adding_it(api_database) -> None:
    alice = await member(api_database, "preview")
    await _servers(alice)
    before = len((await _cards(alice))["cards"])
    preview = await alice.ok(
        "POST",
        "/api/dashboard-cards/preview",
        {"query": 'list:"Servers"', "aggregate": "sum", "field": "server.ram", "title": "RAM"},
    )
    assert (preview["title"], preview["unit"], preview["result"]["amount"]) == (
        "RAM",
        "GB",
        "217.5",
    )
    assert len((await _cards(alice))["cards"]) == before


async def test_a_dashboard_holds_twenty_four_cards(api_database) -> None:
    alice = await member(api_database, "cap")
    # Home starts with the Counts group and seven built-in cards.
    for _ in range(24 - 8):
        await _card(alice, "", "count")
    status, reply, _ = await alice.call(
        "POST", f"/api/dashboards/{await _home(alice)}/cards", {"query": "", "aggregate": "count"}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_limit"


async def test_a_layout_keeps_order_columns_spans_and_hidden_cards(api_database) -> None:
    alice = await member(api_database, "layout")
    card = await _card(alice, "", "count", column="wide")
    cards = (await _cards(alice))["cards"]
    # A new card comes at the end, in the column asked.
    assert cards[-1]["key"] == card["id"] and cards[-1]["column"] == "wide"

    layout = _layout([cards[-1], *cards[:-1]])
    layout[0].update(span="row")
    layout[1].update(column="narrow", span="column")
    layout[-1].update(hidden=True, column="wide")
    home = await _home(alice)
    saved = await alice.ok("PUT", f"/api/dashboards/{home}/layout", {"cards": layout})
    assert _layout(saved["cards"]) == layout
    assert _layout((await _cards(alice))["cards"]) == layout

    # A card goes.
    status, _reply, _ = await alice.call("DELETE", f"/api/dashboard-cards/{card['id']}")
    assert status == 204
    assert _layout((await _cards(alice))["cards"]) == layout[1:]


async def test_a_built_in_row_is_shown_and_edited_as_its_query_card(api_database) -> None:
    alice = await member(api_database, "legacy")
    await alice.thing("Drill", status="owned", price="120", currency="UAH")
    made = {card["title"]: card for card in (await _cards(alice))["cards"][1:]}
    ids = await legacy_builtins(api_database, alice)
    cards = (await _cards(alice))["cards"]
    legacy = cards[-len(BUILTINS) :]
    # As a page made before 0031 holds them: each the card a new Home has.
    keep = ("kind", "title", "query", "aggregate", "field", "top_n", "column", "result")
    assert [card["id"] for card in legacy] == [str(one) for one in ids]
    assert [{key: card[key] for key in keep} for card in legacy] == [
        {key: card[key] for key in keep} for card in made.values()
    ]
    assert all(card["key"] == card["id"] for card in legacy)

    # Its layout goes by its id; Edit makes it the query card, in its place.
    home = await _home(alice)
    layout = _layout(cards)
    layout[-5].update(hidden=True)
    await alice.ok("PUT", f"/api/dashboards/{home}/layout", {"cards": layout})
    paid = legacy[2]
    edited = await alice.ok(
        "PATCH", f"/api/dashboard-cards/{paid['id']}", {"query": "drill", "title": "Drills"}
    )
    assert (edited["id"], edited["title"], edited["query"]) == (paid["id"], "Drills", "drill")
    assert (edited["aggregate"], edited["field"]) == ("sum", "price")
    assert edited["result"]["lines"] == paid["result"]["lines"]
    assert _layout((await _cards(alice))["cards"]) == layout
    async with api_database.session_factory() as db:
        row = await db.get(DashboardCard, UUID(paid["id"]))
        assert (row.kind, row.builtin_key, row.query) == ("query", None, "drill")

    # A copy of one is its query card; the row stays as it was. It may go.
    places = legacy[1]
    copy = await alice.ok("POST", f"/api/dashboard-cards/{places['id']}/duplicate", {})
    assert (copy["kind"], copy["aggregate"], copy["query"]) == (
        "query",
        "places",
        "is:place !place sort:name",
    )
    async with api_database.session_factory() as db:
        assert (await db.get(DashboardCard, UUID(places["id"]))).kind == "builtin"
    status, _reply, _ = await alice.call("DELETE", f"/api/dashboard-cards/{places['id']}")
    assert status == 204
    assert places["id"] not in {card["id"] for card in (await _cards(alice))["cards"]}


async def test_a_layout_of_other_cards_than_the_dashboard_has_is_refused(api_database) -> None:
    alice = await member(api_database, "stale")
    home = await _home(alice)
    read = _layout((await _cards(alice))["cards"])
    # Another editor adds a card meanwhile: the layout read before misses it.
    added = await _card(alice, "", "count")
    mine = {"key": added["id"], "column": "narrow"}
    stranger = {"key": str(uuid4()), "column": "narrow"}
    for cards in (read, [*read, mine, stranger], [*read[1:], mine]):
        status, reply, _ = await alice.call(
            "PUT", f"/api/dashboards/{home}/layout", {"cards": cards}
        )
        assert status == 409 and reply["detail"]["code"] == "dashboard.layout_stale"
    assert [card["key"] for card in (await _cards(alice))["cards"]] == [
        *(card["key"] for card in read),
        added["id"],
    ]
    # Each card once; a key is a built-in card's name or a card's id.
    for cards in ([*read, read[0]], [{"key": "x" * 37, "column": "wide"}]):
        status, _reply, _ = await alice.call(
            "PUT", f"/api/dashboards/{home}/layout", {"cards": cards}
        )
        assert status == 422


async def test_a_duplicate_comes_right_after_its_card_with_its_tiles(api_database) -> None:
    alice = await member(api_database, "copy")
    cards = (await _cards(alice))["cards"]
    counts = cards[0]
    copy = await alice.ok("POST", f"/api/dashboard-cards/{counts['id']}/duplicate", {})
    assert copy["id"] != counts["id"]
    assert [tile["label"] for tile in copy["tiles"]] == [tile["label"] for tile in counts["tiles"]]
    assert {tile["id"] for tile in copy["tiles"]}.isdisjoint(tile["id"] for tile in counts["tiles"])
    assert (copy["column"], copy["span"]) == (counts["column"], counts["span"])
    keys = [card["key"] for card in (await _cards(alice))["cards"]]
    assert keys == [counts["key"], copy["key"], *(card["key"] for card in cards[1:])]

    # Into another dashboard the member may change: at its end.
    home = UUID(await _home(alice))
    async with api_database.session_factory() as db:
        workspace_id = (await db.get(Dashboard, home)).workspace_id
        other = Dashboard(workspace_id=workspace_id, name="Garage", position=1)
        db.add(other)
        await db.commit()
        other_id = other.id
    query = await _card(alice, "lamp", "count", title="Lamps")
    copied = await alice.ok(
        "POST",
        f"/api/dashboard-cards/{query['id']}/duplicate",
        {"dashboard_id": str(other_id)},
    )
    there = await alice.ok("GET", f"/api/dashboards/{other_id}/cards")
    assert [card["key"] for card in there["cards"]] == [copied["key"]]
    assert (copied["title"], copied["query"]) == ("Lamps", "lamp")


async def test_a_viewer_sees_the_shared_dashboard_and_cannot_change_it(api_database) -> None:
    alice = await member(api_database, "owner")
    card = await _card(alice, "", "count")
    home = await _home(alice)
    layout = _layout((await _cards(alice))["cards"])
    viewer = await _joined(api_database, alice, "viewer", "viewer")
    editor = await _joined(api_database, alice, "editor", "editor")

    status, body = await viewer("GET", "/api/dashboards")
    assert status == 200 and body["can_add_shared"] is False
    assert [item["can_edit"] for item in body["dashboards"]] == [False]
    status, body = await viewer("GET", f"/api/dashboards/{home}/cards")
    assert status == 200 and body["can_edit"] is False
    assert _layout(body["cards"]) == layout
    for method, path, payload in (
        ("POST", f"/api/dashboards/{home}/cards", {"query": "", "aggregate": "count"}),
        ("PATCH", f"/api/dashboard-cards/{card['id']}", {"title": "Mine"}),
        ("DELETE", f"/api/dashboard-cards/{card['id']}", None),
        ("POST", f"/api/dashboard-cards/{card['id']}/duplicate", {}),
        ("PUT", f"/api/dashboards/{home}/layout", {"cards": layout[::-1]}),
    ):
        status, reply = await viewer(method, path, payload)
        assert status == 403, (method, path, status)
        assert reply["detail"]["code"] == "workspace.editor_required"
    # A preview changes nothing: a viewer may try a search too.
    status, _body = await viewer(
        "POST", "/api/dashboard-cards/preview", {"query": "", "aggregate": "count"}
    )
    assert status == 200

    status, body = await editor("PUT", f"/api/dashboards/{home}/layout", {"cards": layout[::-1]})
    assert status == 200 and body["can_edit"] is True
    status, body = await viewer("GET", f"/api/dashboards/{home}/cards")
    assert _layout(body["cards"]) == layout[::-1]


async def test_a_converted_list_card_whose_search_changes_is_no_longer_its_list(
    api_database,
) -> None:
    alice = await member(api_database, "v1-edited")
    servers = await _servers(alice)
    from_list = await _card(alice, 'list:"Servers"', "count", title="Servers")
    kept = await _card(alice, 'list:"Servers"', "count", title="Kept")
    async with api_database.session_factory() as db:
        for card in (from_list, kept):
            (await db.get(DashboardCard, UUID(card["id"]))).list_id = UUID(servers["id"])
        await db.commit()
    await alice.ok("PATCH", f"/api/dashboard-cards/{from_list['id']}", {"query": "is:place"})
    # Its title alone changed, or its search sent as it was: still its list's card.
    await alice.ok(
        "PATCH", f"/api/dashboard-cards/{kept['id']}", {"title": "Still", "query": 'list:"Servers"'}
    )

    # 0030's downgrade makes a card with a list_id its list card again.
    async with api_database.session_factory() as db:
        assert (await db.get(DashboardCard, UUID(from_list["id"]))).list_id is None
        assert (await db.get(DashboardCard, UUID(kept["id"]))).list_id == UUID(servers["id"])


async def test_a_slow_card_says_so_and_the_others_still_come(api_database, monkeypatch) -> None:
    async with api_database.session_factory() as db:
        if db.get_bind().dialect.name != "postgresql":
            pytest.skip("a statement timeout is PostgreSQL's")
    from sqlalchemy import text

    from app.application.dashboard import aggregates, cards

    alice = await member(api_database, "slow")
    slow = await _card(alice, "slow", "count")
    real = aggregates.card_result

    async def sleepy(searches, query, *args, **kwargs):
        if query == "slow":
            await searches.db.execute(text("SELECT pg_sleep(1)"))
        return await real(searches, query, *args, **kwargs)

    monkeypatch.setattr(cards, "STATEMENT_TIMEOUT", "200ms")
    monkeypatch.setattr(aggregates, "card_result", sleepy)
    body = await _cards(alice)
    by_key = {card["key"]: card for card in body["cards"]}
    assert by_key[slow["key"]]["result"]["error"] == "slow"
    counts = next(card for card in body["cards"] if card["kind"] == "group")
    assert all(tile["result"]["error"] is None for tile in counts["tiles"])
