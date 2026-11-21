"""A dashboard card's own icon: a name of the app's icon set or one emoji,
kept with the card, changed and reset by an edit, copied with it, in a
page's JSON only when the card has one, and refused where it is when it is
neither.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.test_dashboard_cards import _card, _home
from tests.things_support import member

pytestmark = pytest.mark.asyncio

GROUP = {"title": "Lab", "tiles": [{"label": "Lab", "query": "tag:lab"}]}


async def _cards(who, home: str) -> dict[str, dict]:
    cards = (await who.ok("GET", f"/api/dashboards/{home}/cards"))["cards"]
    return {card["id"]: card for card in cards}


async def test_a_card_keeps_its_icon_and_an_edit_changes_or_resets_it(api_database) -> None:
    alice = await member(api_database, "icon-keep")
    home = await _home(alice)
    made = await _card(alice, "tag:bike", "count", title="Bikes", icon=" 🚲 ")
    assert made["icon"] == "🚲", "kept without the spaces round it"
    assert (await _cards(alice, home))[made["id"]]["icon"] == "🚲"

    # An edit that does not name it keeps it; one that does changes it; null resets it.
    renamed = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"title": "Rides"})
    assert (renamed["title"], renamed["icon"]) == ("Rides", "🚲")
    named = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": "maintenance"})
    assert named["icon"] == "maintenance"
    reset = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": None})
    assert reset["icon"] is None
    blank = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": "laptop"})
    assert blank["icon"] == "laptop"
    blank = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": "  "})
    assert blank["icon"] is None, "a blank one is none"


async def test_a_new_home_draws_its_built_in_cards_with_their_own_icons(api_database) -> None:
    """A new workspace's Home: What it cost with the ``price`` icon (the
    picker's Price), Places with ``storage`` and Classes with ``categories``
    (the menu's), Needs attention with ``warning``, each its own, so Edit
    card shows and keeps it; the other cards none, each drawing its kind's."""

    alice = await member(api_database, "icon-home")
    home = await _home(alice)
    icons = {
        card["title"]: card["icon"]
        for card in (await _cards(alice, home)).values()
        if card["kind"] == "query"
    }
    assert icons == {
        "Recently added": None,
        "Places": "storage",
        "What it cost": "price",
        "Warranties ending": None,
        "Maintenance due": None,
        "Needs attention": "warning",
        "Classes": "categories",
    }


async def test_a_chart_and_a_group_save_their_icon_with_the_rest(api_database) -> None:
    alice = await member(api_database, "icon-whole")
    home = await _home(alice)
    chart = await alice.ok("POST", f"/api/dashboards/{home}/charts", {"query": "", "icon": "stats"})
    group = await alice.ok("POST", f"/api/dashboards/{home}/groups", {**GROUP, "icon": "🔧"})
    assert (chart["icon"], group["icon"]) == ("stats", "🔧")

    # Saved whole: what is sent is what it has, and without it, none.
    chart = await alice.ok(
        "PUT", f"/api/dashboard-cards/{chart['id']}/chart", {"query": "", "icon": "🇺🇦"}
    )
    assert chart["icon"] == "🇺🇦"
    group = await alice.ok("PUT", f"/api/dashboard-cards/{group['id']}/group", GROUP)
    assert group["icon"] is None
    cards = await _cards(alice, home)
    assert (cards[chart["id"]]["icon"], cards[group["id"]]["icon"]) == ("🇺🇦", None)


async def test_a_copy_has_the_icon_of_its_card(api_database) -> None:
    alice = await member(api_database, "icon-copy")
    made = await _card(alice, "tag:car", "count", icon="car")
    copy = await alice.ok("POST", f"/api/dashboard-cards/{made['id']}/duplicate", {})
    assert copy["id"] != made["id"] and copy["icon"] == "car"


async def test_a_name_the_app_may_not_have_is_kept_and_only_its_shape_is_checked(
    api_database,
) -> None:
    """The icon set is the app's and can lose a name; the app draws the
    card's usual icon for one it does not have."""

    alice = await member(api_database, "icon-shape")
    made = await _card(alice, "", "count", icon="hoverboard")
    assert made["icon"] == "hoverboard"
    # Eleven wrenches joined are 32 UTF-16 units: the most there is room for.
    longest = "\u200d".join(["🔧"] * 11)
    for icon in ("rowsView", "👨‍👩‍👧", "1️⃣", "#⃣", "❤️", "©️", "👍🏽", "🏴󠁧󠁢󠁳󠁣󠁴󠁿", longest, "🏳️‍🌈"):
        changed = await alice.ok("PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": icon})
        assert changed["icon"] == icon

    home = await _home(alice)
    # Twelve wrenches joined: one emoji of 23 code points, 35 UTF-16 units, past the app's 32.
    joined = "\u200d".join(["🔧"] * 12)
    for icon in (
        "Camera",
        "two words",
        "🔧🔧",
        "🔧x",
        "1",
        "#",
        # Pictographs a font draws as text, a joiner after one, half a flag, a letter's keycap.
        "©",
        "™",
        "↔",
        "©‍",
        "©‍™",
        "🇺",
        "a⃣",
        "<b>",
        "x" * 33,
        joined,
        "a\nb",
        7,
    ):
        status, reply, _ = await alice.call(
            "POST",
            f"/api/dashboards/{home}/cards",
            {"query": "", "aggregate": "count", "icon": icon},
        )
        assert status == 422, (icon, reply)
        assert [tuple(one["loc"]) for one in reply["detail"]] == [("body", "icon")], icon
        status, reply, _ = await alice.call(
            "PATCH", f"/api/dashboard-cards/{made['id']}", {"icon": icon}
        )
        assert status == 422, (icon, reply)
    assert (await _cards(alice, home))[made["id"]]["icon"] == "🏳️‍🌈", "a refused one changes nothing"


async def test_a_page_s_json_has_an_icon_only_where_a_card_has_one_and_takes_it_back(
    api_database,
) -> None:
    alice = await member(api_database, "icon-json")
    home = await _home(alice)
    before = await alice.read(f"/api/dashboards/{home}/definition")
    # Only a card that has one says so: the built-in cards' own icons; the
    # rest as before cards had icons.
    own = {card.get("title"): card["icon"] for card in before["cards"] if "icon" in card}
    assert own == {
        "Places": "storage",
        "What it cost": "price",
        "Needs attention": "warning",
        "Classes": "categories",
    }

    await _card(alice, "tag:bike", "count", title="Bikes", icon="🚲")
    await alice.ok("POST", f"/api/dashboards/{home}/groups", {**GROUP, "icon": "tools"})
    exported = await alice.read(f"/api/dashboards/{home}/definition")
    assert [card.get("icon") for card in exported["cards"]][-2:] == ["🚲", "tools"]
    assert [card for card in exported["cards"][:-2] if "icon" in card] == [
        card for card in before["cards"] if "icon" in card
    ]

    made = await alice.ok(
        "POST", "/api/dashboards/import", {"scope": "personal", "definition": exported}
    )
    assert await alice.read(f"/api/dashboards/{made['id']}/definition") == exported
    assert [card["icon"] for card in (await _cards(alice, made["id"])).values()][-2:] == [
        "🚲",
        "tools",
    ]

    # Edit JSON takes it, and refuses one that is neither, where it is.
    cards = [dict(card) for card in exported["cards"]]
    cards[0]["icon"] = "📦"
    saved = await alice.ok(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {"read_digest": exported.digest, "definition": {**exported, "cards": cards}},
    )
    assert saved["cards"][0]["icon"] == "📦"
    now = await alice.read(f"/api/dashboards/{home}/definition")
    cards[2]["icon"] = "not one"
    status, reply, _ = await alice.call(
        "PUT",
        f"/api/dashboards/{home}/definition",
        {"read_digest": now.digest, "definition": {**now, "cards": cards}},
    )
    assert status == 422
    assert [tuple(one["loc"]) for one in reply["detail"]] == [
        ("body", "definition", "cards", 2, "query", "icon")
    ]
    assert await alice.read(f"/api/dashboards/{home}/definition") == now
