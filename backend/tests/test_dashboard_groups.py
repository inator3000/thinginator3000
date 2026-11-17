"""Group cards on a dashboard: added with their tiles, the tiles replaced
all at once, previewed while they are being edited."""

from __future__ import annotations

import pytest

from tests.test_dashboard_cards import _cards, _home, _servers
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _tile(label: str, query: str = "", **body) -> dict:
    return {"label": label, "query": query, **body}


async def _group(who, *tiles: dict, **body) -> dict:
    return await who.ok(
        "POST", f"/api/dashboards/{await _home(who)}/groups", {"tiles": list(tiles), **body}
    )


async def _things(alice) -> None:
    await alice.thing("Drill", tags=["tools"], price="120.00", currency="EUR")
    await alice.thing("Saw", tags=["tools"], price="30.00", currency="EUR")
    await alice.thing("Lens", status="wanted")


async def test_a_group_is_added_at_the_end_with_its_tiles_in_order(api_database) -> None:
    alice = await member(api_database, "group")
    await _things(alice)
    group = await _group(
        alice,
        _tile("Tools", "tag:tools", note="{n} wanted", note_query="status:wanted"),
        _tile("Spent", "tag:tools", aggregate="sum", field="price", tone="brand"),
        title="Workshop",
    )
    assert (group["kind"], group["title"], group["column"], group["span"]) == (
        "group",
        "Workshop",
        "wide",
        "row",
    )
    tools, spent = group["tiles"]
    assert (tools["label"], tools["result"]["things"], tools["note_count"]) == ("Tools", 2, 1)
    assert (spent["tone"], spent["field_label"]) == ("brand", "Price")
    assert spent["result"]["lines"] == [{"currency": "EUR", "amount": "150.00", "things": 2}]
    # It stays: the dashboard reads it back last, as it was added.
    cards = (await _cards(alice))["cards"]
    assert cards[-1]["key"] == group["key"]
    assert [tile["label"] for tile in cards[-1]["tiles"]] == ["Tools", "Spent"]


async def test_a_groups_title_click_through_and_tiles_are_saved_at_once(api_database) -> None:
    alice = await member(api_database, "retile")
    await _things(alice)
    (counts,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    tiles = [
        _tile("Wanted", "status:wanted"),
        _tile("Things", "-is:place", note="+{n} this week", note_query="-is:place added>-7d"),
    ]
    saved = await alice.ok(
        "PUT",
        f"/api/dashboard-cards/{counts['id']}/group",
        {"title": "Mine", "tiles": tiles, "click_through": False},
    )
    assert [(tile["label"], tile["result"]["things"]) for tile in saved["tiles"]] == [
        ("Wanted", 1),
        ("Things", 3),
    ]
    assert saved["tiles"][1]["note_count"] == 3
    assert (saved["title"], saved["click_through"]) == ("Mine", False)
    (reread,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    assert [tile["label"] for tile in reread["tiles"]] == ["Wanted", "Things"]
    assert (reread["title"], reread["click_through"]) == ("Mine", False)
    # Its place stays: a group's content is not its layout.
    assert (reread["column"], reread["span"]) == (counts["column"], counts["span"])


async def test_a_tile_that_does_not_check_leaves_the_group_as_it_was(api_database) -> None:
    alice = await member(api_database, "badtile")
    (counts,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    before = [tile["label"] for tile in counts["tiles"]]
    tiles = [_tile("Fine", "lamp"), _tile("Broken", "x", note="{n}", note_query='name:"lamp')]
    status, reply, _ = await alice.call(
        "PUT", f"/api/dashboard-cards/{counts['id']}/group", {"title": "New", "tiles": tiles}
    )
    assert status == 422 and reply["detail"]["code"] == "thing.query_invalid"
    params = reply["detail"]["params"]
    assert (params["tile"], params["part"]) == (1, "note_query") and params["end"] > 0
    assert reply["detail"]["message"].startswith("Broken: ")
    (after,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    assert [tile["label"] for tile in after["tiles"]] == before
    assert after["title"] is None


@pytest.mark.parametrize(
    ("tiles", "where"),
    [
        ([], "tiles"),
        ([_tile(f"T{n}") for n in range(9)], "tiles"),
        ([_tile("")], "label"),
        ([_tile("x" * 41)], "label"),
        ([_tile("Sum", aggregate="sum")], "field"),
        ([_tile("Count", field="price")], "field"),
        ([_tile("Top", aggregate="top", field="price")], "aggregate"),
        ([_tile("Note", note="this week", note_query="added>-7d")], "{n}"),
        ([_tile("Note", note="{n} this week")], "{n}"),
        ([_tile("Tone", tone="red")], "tone"),
        ([_tile("Note", note="y" * 61)], "note"),
    ],
)
async def test_a_group_takes_one_to_eight_tiles_of_a_fitting_shape(
    api_database, tiles: list[dict], where: str
) -> None:
    alice = await member(api_database, "shape")
    status, reply, _ = await alice.call(
        "POST", f"/api/dashboards/{await _home(alice)}/groups", {"tiles": tiles}
    )
    assert status == 422, reply
    assert where in str(reply), reply


async def test_a_tile_sums_a_number_field_and_refuses_one_that_is_not(api_database) -> None:
    alice = await member(api_database, "fields")
    await _servers(alice)
    group = await _group(alice, _tile("RAM", "class:server", aggregate="avg", field="server.ram"))
    (ram,) = group["tiles"]
    assert (ram["field_label"], ram["result"]["things"]) == ("RAM", 5)
    assert ram["result"]["unit"] == "GB"
    status, reply, _ = await alice.call(
        "POST",
        f"/api/dashboards/{await _home(alice)}/groups",
        {"tiles": [_tile("Board", aggregate="sum", field="server.board")]},
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.field_invalid"


async def test_only_a_group_has_tiles(api_database) -> None:
    alice = await member(api_database, "notgroup")
    cards = (await _cards(alice))["cards"]
    builtin = next(card for card in cards if card["kind"] == "builtin")
    query = await alice.ok(
        "POST", f"/api/dashboards/{await _home(alice)}/cards", {"query": "", "aggregate": "count"}
    )
    status, reply, _ = await alice.call(
        "PUT", f"/api/dashboard-cards/{query['id']}/group", {"tiles": [_tile("A")]}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_shape"
    # A built-in card has no id to send: its key is not a card's.
    status, _reply, _ = await alice.call(
        "PUT", f"/api/dashboard-cards/{builtin['key']}/group", {"tiles": [_tile("A")]}
    )
    assert status == 422


async def test_a_preview_computes_the_tiles_without_saving_them(api_database) -> None:
    alice = await member(api_database, "gpreview")
    await _things(alice)
    keys = [card["key"] for card in (await _cards(alice))["cards"]]
    preview = await alice.ok(
        "POST",
        "/api/dashboard-groups/preview",
        {
            "title": "Try",
            "tiles": [
                _tile("Tools", "tag:tools"),
                _tile("Bad", 'name:"lamp'),
                _tile("Wanted", "status:wanted", note="in all", note_query=""),
            ],
        },
    )
    assert preview["title"] == "Try"
    tools, bad, wanted = preview["tiles"]
    assert tools["result"]["things"] == 2 and "id" not in tools
    # A search that does not read: on its tile, with the span to underline.
    assert bad["result"]["error"] == "query" and bad["result"]["end"] > 0
    # A blank note search is none: no count.
    assert (wanted["note_query"], wanted["note_count"]) == (None, None)
    assert [card["key"] for card in (await _cards(alice))["cards"]] == keys


async def test_a_viewer_previews_but_does_not_add_or_change_a_group(api_database) -> None:
    alice = await member(api_database, "gowner")
    (counts,) = [card for card in (await _cards(alice))["cards"] if card["kind"] == "group"]
    home = await _home(alice)
    viewer = await _joined(api_database, alice, "gviewer", "viewer")
    tiles = {"tiles": [_tile("A")]}
    for method, path in (
        ("POST", f"/api/dashboards/{home}/groups"),
        ("PUT", f"/api/dashboard-cards/{counts['id']}/group"),
    ):
        status, reply = await viewer(method, path, tiles)
        assert status == 403, (method, path, status)
        assert reply["detail"]["code"] == "workspace.editor_required"
    status, _body = await viewer("POST", "/api/dashboard-groups/preview", tiles)
    assert status == 200


async def test_a_group_counts_toward_the_dashboards_twenty_four_cards(api_database) -> None:
    alice = await member(api_database, "glimit")
    home = await _home(alice)
    held = len((await _cards(alice))["cards"])
    for _ in range(24 - held):
        await alice.ok("POST", f"/api/dashboards/{home}/cards", {"query": "", "aggregate": "count"})
    status, reply, _ = await alice.call(
        "POST", f"/api/dashboards/{home}/groups", {"tiles": [_tile("A")]}
    )
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_limit"
