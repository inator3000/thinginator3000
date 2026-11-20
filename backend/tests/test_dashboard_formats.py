"""A query card in a built-in card's format shows, for the search a new Home
makes it with, what the built-in card showed (``GET /api/dashboard``, ``GET
/api/places``) of the same Things; and for another search, the Things that
search finds. A page made before 0031 shows its built-in rows the same way.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import Thing
from tests.test_builtin_fields import _set
from tests.test_dashboard_cards import _cards, _home
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _day(offset: int) -> str:
    return (datetime.now(UTC).date() + timedelta(days=offset)).isoformat()


async def _aged(api_database, thing: dict, hours: int) -> None:
    async with api_database.session_factory() as db:
        await db.execute(
            update(Thing)
            .where(Thing.id == UUID(thing["id"]))
            .values(created_at=datetime.now(UTC) - timedelta(hours=hours))
        )
        await db.commit()


async def _furnished(api_database, alice) -> dict:
    """Places, more Things than a card shows, warranties, maintenance, classes."""

    garage = await alice.thing("Garage", is_place=True)
    shelf = await alice.thing("Shelf", is_place=True, parent_id=garage["id"])
    await alice.thing("Attic", is_place=True)
    server = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Serial", "type": "text", "required": True}]},
    )
    lamp = await alice.ok("POST", "/api/classes", {"name": "Lamp", "fields": []})
    await alice.ok("POST", "/api/classes", {"name": "Unused", "fields": []})
    things = {}
    for age, (name, extra) in enumerate(
        {
            "Hulk": {"class_ids": [server["id"]], "parent_id": shelf["id"]},
            "Bolt": {"class_ids": [server["id"]], "status": "wanted"},
            "Desk lamp": {"class_ids": [lamp["id"]], "parent_id": garage["id"]},
            "Drill": {"price": "100.25", "currency": "EUR", "quantity": 2},
            "Cable": {"price": "4.20", "currency": "USD", "parent_id": garage["id"]},
            "Sold": {"status": "gone", "price": "999", "currency": "EUR"},
            "Phone": {"warranty_until": _day(3)},
            "Kettle": {"warranty_until": _day(-7)},
            "Old TV": {"warranty_until": _day(-8)},
            "Fridge": {"warranty_until": _day(30)},
            "Boiler": {},
            "Car": {},
            "Bike": {},
        }.items()
    ):
        things[name] = await alice.thing(name, **extra)
        await _aged(api_database, things[name], age + 1)
    for thing, title, day in (
        ("Car", "Long overdue", -400),
        ("Car", "Today", 0),
        ("Boiler", "In 30 days", 30),
        ("Boiler", "In 31 days", 31),
        ("Bike", "Chain", 5),
        ("Sold", "Of a gone thing", -2),
    ):
        await alice.ok(
            "POST",
            f"/api/things/{things[thing]['id']}/maintenance",
            {"title": title, "scheduled_on": _day(day), "cost": "80", "currency": "USD"},
        )
    return things


def _names(rows: list[dict]) -> list[str]:
    return [row["thing"]["name"] for row in rows]


async def _same_as_the_built_in_cards(alice, cards: list[dict]) -> None:
    board = await alice.ok("GET", "/api/dashboard")
    places = (await alice.ok("GET", "/api/places"))["items"]
    by = {card["title"]: card["result"] for card in cards}

    assert _names(by["Recently added"]["rows"]) == [
        thing["name"] for thing in board["recently_added"]
    ]
    assert [
        (row["thing"]["name"], row["preview"], row["descendants"]) for row in by["Places"]["rows"]
    ] == [(place["name"], place["preview"], place["descendants_count"]) for place in places]
    assert [
        (line["currency"], Decimal(line["amount"])) for line in by["What it cost"]["lines"]
    ] == [(line["currency"], Decimal(line["total"])) for line in board["paid_by_currency"]]
    assert by["What it cost"]["valued"] == sum(line["things"] for line in board["paid_by_currency"])
    warranty = by["Warranties ending"]
    assert _names(warranty["rows"]) == _names(board["warranties_ending"])
    assert warranty["soon_days"] == board["warranty_soon_days"]
    due = by["Maintenance due"]
    assert [
        (entry["id"], entry["title"], entry["scheduled_on"], entry["cost"], entry["thing"]["name"])
        for entry in due["entries"]
    ] == [
        (item["id"], item["title"], item["scheduled_on"], item["cost"], item["thing"]["name"])
        for item in board["maintenance_due"]
    ]
    assert (due["due"], due["overdue"]) == (
        board["maintenance_due_count"],
        board["maintenance_overdue_count"],
    )
    missing = by["Needs attention"]
    assert [
        (row["thing"]["name"], row["thing"]["missing_required"]) for row in missing["rows"]
    ] == [(thing["name"], thing["missing_required"]) for thing in board["needs_attention"]]
    assert missing["things"] == board["needs_attention_count"]
    assert missing["has_classes"] is True
    classes = by["Classes"]
    assert [(one["name"], one["things"]) for one in classes["classes"]] == [
        (one["name"], one["things_count"]) for one in board["classes"][:6]
    ]
    assert classes["class_count"] == len(board["classes"])


async def test_a_new_home_shows_what_the_built_in_cards_showed(api_database) -> None:
    alice = await member(api_database, "formats-home")
    await _furnished(api_database, alice)
    cards = (await _cards(alice))["cards"][1:]
    await _same_as_the_built_in_cards(alice, cards)
    # Not empty: the fixture has some of each.
    assert all(
        card["result"].get("rows")
        or card["result"].get("entries")
        or card["result"].get("lines")
        or card["result"].get("classes")
        for card in cards
    )


async def test_needs_attention_lists_owned_things_only(api_database) -> None:
    """A wanted or gone Thing missing what its class requires is no Thing to
    see to: Home's Needs attention (and its preset, the same search) lists
    the owned ones. The format itself goes by the search alone."""

    alice = await member(api_database, "formats-attention")
    server = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Serial", "type": "text", "required": True}]},
    )
    for name, status in (("Owned box", "owned"), ("Wanted box", "wanted"), ("Gone box", "gone")):
        await alice.thing(name, status=status, class_ids=[server["id"]])
    cards = (await _cards(alice))["cards"]
    (attention,) = [card for card in cards if card["title"] == "Needs attention"]
    assert (attention["query"], attention["aggregate"]) == ("status:owned", "missing")
    assert _names(attention["result"]["rows"]) == ["Owned box"]
    assert attention["result"]["things"] == 1

    async def preview(query: str) -> dict:
        body = {"query": query, "aggregate": "missing", "top_n": 5}
        return (await alice.ok("POST", "/api/dashboard-cards/preview", body))["result"]

    assert sorted(_names((await preview(""))["rows"])) == ["Gone box", "Owned box", "Wanted box"]
    assert _names((await preview("status:wanted"))["rows"]) == ["Wanted box"]


async def test_warranties_ending_follows_the_workspace_s_windows_after_it_is_made(
    api_database,
) -> None:
    alice = await member(api_database, "formats-window")
    await _furnished(api_database, alice)
    # Home and a copy of its card, made at the default windows (30 ahead, 7 back).
    home = await _home(alice)
    made = (await _cards(alice))["cards"][4]
    assert made["query"] == "status:owned sort:warranty"
    assert _names(made["result"]["rows"]) == ["Kettle", "Phone", "Fridge"]
    assert made["result"]["window"] == "warranty:-7d..+30d"
    copy = await alice.ok("POST", f"/api/dashboard-cards/{made['id']}/duplicate", {})
    settings = await alice.ok("GET", "/api/settings")
    await alice.ok(
        "PUT",
        "/api/settings",
        {
            "default_currency": settings["default_currency"],
            "warranty_soon_days": 3,
            "warranty_ended_days": 0,
        },
    )
    # The setting reaches the cards made before it, as it does the board.
    board = await alice.ok("GET", "/api/dashboard")
    assert _names(board["warranties_ending"]) == ["Phone"]
    by_id = {card["id"]: card for card in (await _cards(alice))["cards"]}
    for card in (by_id[made["id"]], by_id[copy["id"]]):
        assert _names(card["result"]["rows"]) == ["Phone"], card["title"]
        assert card["result"]["things"] == 1
        assert card["result"]["soon_days"] == 3
        assert card["result"]["window"] == "warranty:-0d..+3d"
    # A search with a window of its own keeps it.
    own = await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": "warranty:-8d..+0d sort:warranty", "aggregate": "warranty", "top_n": 8},
    )
    assert _names(own["result"]["rows"]) == ["Old TV", "Kettle"]
    assert own["result"]["window"] is None
    # However the term is written: the field's full name, any case.
    for term in ("purchase.warranty_until", "Purchase.Warranty_until", "purchase.warranty"):
        spelled = await alice.ok(
            "POST",
            "/api/dashboard-cards/preview",
            {"query": f"{term}:-8d..-8d", "aggregate": "warranty", "top_n": 8},
        )
        assert _names(spelled["result"]["rows"]) == ["Old TV"], term
        assert spelled["result"]["window"] is None, term


async def test_a_format_shows_what_its_search_finds(api_database) -> None:
    alice = await member(api_database, "formats-search")
    await _furnished(api_database, alice)
    home = await _home(alice)

    async def card(query: str, aggregate: str, top_n: int = 10) -> dict:
        made = await alice.ok(
            "POST",
            f"/api/dashboards/{home}/cards",
            {"query": query, "aggregate": aggregate, "top_n": top_n},
        )
        return made["result"]

    # Maintenance of one Thing, a gone one's too when the search finds it.
    due = await card("boiler", "due")
    assert [entry["title"] for entry in due["entries"]] == ["In 30 days"]
    assert (due["due"], due["overdue"]) == (1, 0)
    due = await card("", "due", top_n=2)
    assert [entry["title"] for entry in due["entries"]] == ["Long overdue", "Of a gone thing"]
    assert (due["due"], due["overdue"]) == (5, 2)
    # Classes count the search's Things only: a wanted server is not owned.
    classes = await card("status:owned", "classes", top_n=2)
    assert [(one["name"], one["things"]) for one in classes["classes"]] == [
        ("Lamp", 1),
        ("Server", 1),
    ]
    assert classes["class_count"] == 3
    # What their classes miss, newest first, of the wanted ones too; places, of any search.
    assert _names((await card("", "missing"))["rows"]) == ["Hulk", "Bolt"]
    places = await card("name:shelf", "places")
    assert [(row["preview"], row["descendants"]) for row in places["rows"]] == [(["Hulk"], 1)]
    tiles = await card("place:garage sort:name", "tiles", top_n=2)
    assert _names(tiles["rows"]) == ["Cable", "Desk lamp"]
    # Of the workspace's window where the search names none: a gone Thing has no warranty.
    assert (await card("status:gone", "warranty"))["rows"] == []
    assert _names((await card("purchase.warranty:-8d..-7d", "warranty"))["rows"]) == [
        "Kettle",
        "Old TV",
    ]


async def test_editing_a_format_card_s_search_changes_what_it_shows(api_database) -> None:
    alice = await member(api_database, "formats-edit")
    await _furnished(api_database, alice)
    due = next(card for card in (await _cards(alice))["cards"] if card["aggregate"] == "due")
    assert [entry["title"] for entry in due["result"]["entries"]] == [
        "Long overdue",
        "Today",
        "Chain",
        "In 30 days",
    ]
    edited = await alice.ok("PATCH", f"/api/dashboard-cards/{due['id']}", {"query": "car"})
    assert [entry["title"] for entry in edited["result"]["entries"]] == ["Long overdue", "Today"]
    shown = next(card for card in (await _cards(alice))["cards"] if card["id"] == due["id"])
    assert shown["result"] == edited["result"]
    # Another format, of the same search.
    edited = await alice.ok(
        "PATCH",
        f"/api/dashboard-cards/{due['id']}",
        {"aggregate": "tiles", "top_n": 3, "query": "car"},
    )
    assert _names(edited["result"]["rows"]) == ["Car"]


async def test_a_format_takes_how_many_it_shows_and_no_field(api_database) -> None:
    alice = await member(api_database, "formats-shape")
    home = await _home(alice)
    for body in (
        {"aggregate": "tiles"},
        {"aggregate": "places", "top_n": 5, "field": "price"},
        {"aggregate": "due", "top_n": 21},
    ):
        status, _reply, _ = await alice.call(
            "POST", f"/api/dashboards/{home}/cards", {"query": "", **body}
        )
        assert status == 422, body


async def test_a_hidden_warranty_column_shows_no_warranty(api_database) -> None:
    alice = await member(api_database, "formats-hidden")
    await _furnished(api_database, alice)
    await _set(alice, "purchase", ["warranty_until"])
    warranty = next(
        card for card in (await _cards(alice))["cards"] if card["aggregate"] == "warranty"
    )
    board = await alice.ok("GET", "/api/dashboard")
    assert warranty["result"]["rows"] == board["warranties_ending"] == []


async def test_maintenance_due_counts_from_the_reader_s_day(api_database) -> None:
    alice = await member(api_database, "formats-today")
    boiler = await alice.thing("Boiler")
    await alice.ok(
        "POST",
        f"/api/things/{boiler['id']}/maintenance",
        {"title": "Today", "scheduled_on": _day(0)},
    )
    home = await _home(alice)

    async def overdue(today: str | None) -> int:
        query = f"?today={today}" if today else ""
        cards = (await alice.ok("GET", f"/api/dashboards/{home}/cards{query}"))["cards"]
        return next(card for card in cards if card["aggregate"] == "due")["result"]["overdue"]

    # A reader already on tomorrow sees today's entry overdue, as the board does.
    assert await overdue(None) == 0
    assert await overdue(_day(1)) == 1
    board = await alice.ok("GET", f"/api/dashboard?today={_day(1)}")
    assert board["maintenance_overdue_count"] == 1


async def test_a_dashboard_write_answers_as_of_the_reader_s_day(api_database) -> None:
    """Customize's Done and a card edit put the card they answer on the board:
    east of UTC after local midnight, it counts from the reader's day as the
    read before it did, not from the server's."""

    alice = await member(api_database, "formats-today-writes")
    boiler = await alice.thing("Boiler")
    await alice.ok(
        "POST",
        f"/api/things/{boiler['id']}/maintenance",
        {"title": "Today", "scheduled_on": _day(0)},
    )
    home = await _home(alice)
    reader = _day(1)
    read = (await alice.ok("GET", f"/api/dashboards/{home}/cards", today=reader))["cards"]
    due = next(card for card in read if card["aggregate"] == "due")
    assert due["result"]["overdue"] == 1

    layout = {
        "cards": [{key: card[key] for key in ("key", "column", "span", "hidden")} for card in read]
    }
    saved = await alice.ok("PUT", f"/api/dashboards/{home}/layout", layout, today=reader)
    edited = await alice.ok(
        "PATCH", f"/api/dashboard-cards/{due['id']}", {"title": "Due"}, today=reader
    )
    copied = await alice.ok("POST", f"/api/dashboard-cards/{due['id']}/duplicate", {}, today=reader)
    added = await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": "", "aggregate": "due", "top_n": 5},
        today=reader,
    )

    after_layout = next(card for card in saved["cards"] if card["aggregate"] == "due")
    assert [card["result"]["overdue"] for card in (after_layout, edited, copied, added)] == [
        1,
        1,
        1,
        1,
    ]


async def test_every_format_shows_as_many_as_its_card_says(api_database) -> None:
    """A card shows its N, however many more its search finds: once a card of
    Photo tiles set to 15 showed 8 (Misaka)."""

    alice = await member(api_database, "formats-how-many")
    server = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Server", "fields": [{"name": "Serial", "type": "text", "required": True}]},
    )
    for n in range(1, 18):
        thing = await alice.thing(
            f"Thing {n:02}",
            class_ids=[server["id"]],
            price=str(n),
            currency="EUR",
            warranty_until=_day(n),
        )
        await alice.ok(
            "POST",
            f"/api/things/{thing['id']}/maintenance",
            {"title": f"Check {n:02}", "scheduled_on": _day(n)},
        )
        await alice.thing(f"Place {n:02}", is_place=True)
        await alice.ok("POST", "/api/classes", {"name": f"Class {n:02}", "fields": []})

    shown = {
        "rows": lambda result: result["rows"],
        "top": lambda result: result["rows"],
        "tiles": lambda result: result["rows"],
        "places": lambda result: result["rows"],
        "warranty": lambda result: result["rows"],
        "due": lambda result: result["entries"],
        "missing": lambda result: result["rows"],
        "classes": lambda result: result["classes"],
    }
    searches = {"places": "is:place", "warranty": "sort:warranty", "classes": ""}
    for aggregate, items in shown.items():
        for top_n in (3, 15):
            body = {
                "query": searches.get(aggregate, "-is:place"),
                "aggregate": aggregate,
                "top_n": top_n,
                "field": "price" if aggregate == "top" else None,
            }
            preview = await alice.ok("POST", "/api/dashboard-cards/preview", body)
            assert len(items(preview["result"])) == top_n, (aggregate, top_n)

    # A saved card as the dashboard reads it.
    home = await _home(alice)
    made = await alice.ok(
        "POST",
        f"/api/dashboards/{home}/cards",
        {"query": "-is:place sort:added:desc", "aggregate": "tiles", "top_n": 15},
    )
    card = next(card for card in (await _cards(alice))["cards"] if card["id"] == made["id"])
    assert len(card["result"]["rows"]) == 15
