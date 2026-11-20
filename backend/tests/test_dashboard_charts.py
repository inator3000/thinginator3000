"""Chart cards: a search's Things counted or added up per week, month or year
by when they were bought or added, over the last N periods, the current one
last; a price per currency, never converted, the default currency first."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from tests.test_dashboard_cards import _cards, _home, _servers
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _months_ago(count: int) -> date:
    today = datetime.now(UTC).date()
    months = today.year * 12 + today.month - 1 - count
    return date(months // 12, months % 12 + 1, 1)


async def _chart(who, **body) -> dict:
    return await who.ok("POST", f"/api/dashboards/{await _home(who)}/charts", body)


async def test_spend_per_month_adds_up_what_was_bought_each_month_per_currency(
    api_database,
) -> None:
    alice = await member(api_database, "chart")
    this_month, two_ago = _months_ago(0), _months_ago(2)
    for name, bought, price, currency, quantity in (
        ("Drill", this_month, "120.00", "EUR", 1),
        ("Bits", this_month, "5.00", "EUR", 3),
        ("Saw", two_ago, "30.00", "EUR", 1),
        ("Lathe", two_ago, "900.00", "UAH", 1),
        # A year ago: before the twelve months shown.
        ("Vise", _months_ago(12), "40.00", "EUR", 1),
    ):
        await alice.thing(
            name,
            tags=["tools"],
            purchased_at=bought.isoformat(),
            price=price,
            currency=currency,
            quantity=quantity,
        )
    # Bought this month without a price: in no currency's series.
    await alice.thing("Pencil", tags=["tools"], purchased_at=this_month.isoformat())
    # Not bought on any day: on no month.
    await alice.thing("Gift", tags=["tools"], price="10.00", currency="EUR")
    await alice.thing("Lamp", purchased_at=this_month.isoformat(), price="9.00", currency="EUR")

    card = await _chart(alice, query="tag:tools", aggregate="sum", field="price", title="Spend")
    assert (card["kind"], card["column"], card["field_label"]) == ("chart", "wide", "Price")
    assert (card["chart_by"], card["chart_step"], card["chart_steps"]) == ("bought", "month", 12)
    chart = card["chart"]
    assert chart["periods"] == [_months_ago(count).isoformat() for count in range(11, -1, -1)]
    eur, uah = chart["series"]
    assert (eur["currency"], eur["total"], eur["things"]) == ("EUR", "165.00", 3)
    assert eur["values"][-1] == "135.00" and eur["values"][-3] == "30.00"
    assert {value for i, value in enumerate(eur["values"]) if i not in (9, 11)} == {"0.00"}
    assert (uah["currency"], uah["values"][-3], uah["total"]) == ("UAH", "900.00", "900.00")
    assert chart["things"] == 4
    # The dashboard reads it back as it was added.
    assert (await _cards(alice))["cards"][-1]["chart"] == chart


async def test_a_count_per_week_by_added_puts_todays_things_in_the_last_week(
    api_database,
) -> None:
    alice = await member(api_database, "chartw")
    await alice.thing("Lens")
    await alice.thing("Tripod")
    card = await _chart(alice, by="added", step="week", steps=8)
    today = datetime.now(UTC).date()
    monday = today - timedelta(days=today.weekday())
    chart = card["chart"]
    assert chart["periods"][-1] == monday.isoformat()
    assert chart["periods"][0] == (monday - timedelta(weeks=7)).isoformat()
    (series,) = chart["series"]
    assert series["currency"] is None
    assert [int(value) for value in series["values"]] == [0] * 7 + [2]
    assert (int(series["total"]), chart["things"]) == (2, 2)


async def test_a_number_field_adds_up_per_year(api_database) -> None:
    alice = await member(api_database, "charty")
    await _servers(alice)
    card = await _chart(
        alice,
        query="class:server",
        aggregate="sum",
        field="server.ram",
        by="added",
        step="year",
        steps=3,
    )
    (series,) = card["chart"]["series"]
    # Hulk, Bolt, Cube and Atom have RAM; Zed has none.
    assert (series["unit"], series["values"][-1], series["things"]) == ("GB", "217.5", 4)
    assert card["chart"]["periods"][-1] == date(datetime.now(UTC).year, 1, 1).isoformat()


async def test_a_chart_is_saved_at_once_and_refuses_what_does_not_fit(api_database) -> None:
    alice = await member(api_database, "charts")
    card = await _chart(alice, title="Bought")
    saved = await alice.ok(
        "PUT",
        f"/api/dashboard-cards/{card['id']}/chart",
        {
            "query": "status:wanted",
            "by": "added",
            "step": "year",
            "steps": 5,
            "title": None,
            "click_through": False,
        },
    )
    assert (saved["title"], saved["query"], saved["click_through"]) == (
        "Things",
        "status:wanted",
        False,
    )
    assert (saved["chart_by"], saved["chart_step"], len(saved["chart"]["periods"])) == (
        "added",
        "year",
        5,
    )

    for body, code in (
        ({"steps": 61}, "less_than_equal"),
        ({"aggregate": "sum"}, "a sum takes one"),
        ({"aggregate": "count", "field": "price"}, "a sum takes one"),
        ({"aggregate": "sum", "field": "name"}, "dashboard.field_invalid"),
        ({"query": "tag:"}, "thing.query_invalid"),
    ):
        status, reply, _ = await alice.call("PUT", f"/api/dashboard-cards/{card['id']}/chart", body)
        assert status == 422, body
        assert code in str(reply), (body, reply)
    # Only a chart has periods.
    counts = next(one for one in (await _cards(alice))["cards"] if one["kind"] == "group")
    status, reply, _ = await alice.call("PUT", f"/api/dashboard-cards/{counts['id']}/chart", {})
    assert status == 422 and reply["detail"]["code"] == "dashboard.card_shape"


async def test_a_card_edit_refuses_a_search_for_a_chart_or_a_group(api_database) -> None:
    alice = await member(api_database, "chart-patch")
    chart = await _chart(alice, title="Bought", query="status:owned")
    group = next(one for one in (await _cards(alice))["cards"] if one["kind"] == "group")

    for card in (chart, group):
        for body in (
            {"query": "status:wanted"},
            {"aggregate": "sum", "field": "price"},
            {"top_n": 3},
            {"title": "Renamed", "query": "status:wanted"},
        ):
            status, reply, _ = await alice.call("PATCH", f"/api/dashboard-cards/{card['id']}", body)
            assert status == 422, (card["kind"], body, reply)
            assert reply["detail"]["code"] == "dashboard.card_shape", reply
    after = {one["id"]: one for one in (await _cards(alice))["cards"]}
    assert (after[chart["id"]]["title"], after[chart["id"]]["query"]) == ("Bought", "status:owned")
    # Its title and click-through are a card's own: a PATCH still changes them.
    renamed = await alice.ok("PATCH", f"/api/dashboard-cards/{chart['id']}", {"title": "Spend"})
    assert renamed["title"] == "Spend"


async def test_a_preview_shows_a_search_that_does_not_read_with_its_span(api_database) -> None:
    alice = await member(api_database, "chartp")
    held = len((await _cards(alice))["cards"])
    preview = await alice.ok("POST", "/api/dashboard-charts/preview", {"query": "tag:"})
    assert preview["chart"]["error"] == "query" and preview["chart"]["start"] == 0
    assert preview["title"] == "Things"
    # Nothing was added.
    assert len((await _cards(alice))["cards"]) == held


async def test_a_viewer_previews_but_does_not_add_or_change_a_chart(api_database) -> None:
    alice = await member(api_database, "chartv")
    card = await _chart(alice)
    home = await _home(alice)
    viewer = await _joined(api_database, alice, "chartviewer", "viewer")
    for method, path in (
        ("POST", f"/api/dashboards/{home}/charts"),
        ("PUT", f"/api/dashboard-cards/{card['id']}/chart"),
    ):
        status, reply = await viewer(method, path, {})
        assert status == 403, (method, path, status)
        assert reply["detail"]["code"] == "workspace.editor_required"
    status, _body = await viewer("POST", "/api/dashboard-charts/preview", {})
    assert status == 200
    # Another workspace's member does not find it.
    bob = await member(api_database, "chartbob")
    status, _reply, _ = await bob.call("PUT", f"/api/dashboard-cards/{card['id']}/chart", {})
    assert status == 404


async def test_a_duplicated_chart_keeps_its_periods(api_database) -> None:
    alice = await member(api_database, "chartd")
    card = await _chart(alice, by="added", step="week", steps=4, title="Weekly")
    copy = await alice.ok("POST", f"/api/dashboard-cards/{card['id']}/duplicate", {})
    assert (copy["kind"], copy["title"], copy["chart_steps"]) == ("chart", "Weekly", 4)
    assert copy["chart"] == card["chart"]
