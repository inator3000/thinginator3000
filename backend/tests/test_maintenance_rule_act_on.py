"""A rule's bound counted from today is a lead time: ``sim.expiry<+80d``
finds a SIM card from the first day the search would, and that day is the
card's ``act_on``, before today when the rule should have been acted on
already. A written bound has none; a search comparing no date acts today.

Every API test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``,
on its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from app.application.thing_query.compiler import first_day
from app.application.thing_query.syntax import Condition, parse
from tests.test_maintenance_rules import _rule, _sims, _things, _today
from tests.things_support import member


def _term(text: str) -> Condition:
    node = parse(text)
    assert isinstance(node, Condition)
    return node


def _ago(days: int) -> str:
    return (_today() - timedelta(days=days)).isoformat()


@pytest.mark.asyncio
async def test_a_card_72_days_from_expiry_under_less_than_80_days_is_7_days_late(
    api_database,
) -> None:
    alice = await member(api_database, "rules-act-on")
    sims = await _sims(alice)
    await sims.add("Late", 72)
    await sims.add("Fresh", 79)
    await sims.add("Expired", -3)
    await sims.add("Far", 80)

    rule = await _rule(alice, "sim.expiry<+80d")
    got = {i["thing"]["name"]: i["act_on"] for i in await _things(alice, rule)}

    # A search on the day 80 days before 72 days out would not find it yet
    # (72 days is not less than 72), the day after would.
    assert got == {"Expired": _ago(82), "Late": _ago(7), "Fresh": _ago(0)}


@pytest.mark.asyncio
async def test_up_to_80_days_finds_it_a_day_sooner(api_database) -> None:
    alice = await member(api_database, "rules-act-on-le")
    sims = await _sims(alice)
    await sims.add("Late", 72)
    await sims.add("Edge", 80)

    rule = await _rule(alice, "sim.expiry<=+80d")
    got = {i["thing"]["name"]: i["act_on"] for i in await _things(alice, rule)}

    assert got == {"Late": _ago(8), "Edge": _ago(0)}


@pytest.mark.asyncio
async def test_a_written_bound_has_no_day_to_act_on_and_no_date_acts_today(
    api_database,
) -> None:
    alice = await member(api_database, "rules-act-on-fixed")
    sims = await _sims(alice)
    await sims.add("Card", 30)

    fixed = await _rule(alice, "sim.expiry<2999-01-01", name="Before 2999")
    [item] = await _things(alice, fixed)
    assert (item["due_on"], item["act_on"]) == ((_today() + timedelta(days=30)).isoformat(), None)

    undated = await _rule(alice, "class:sim", name="Every SIM")
    [item] = await _things(alice, undated)
    assert item["act_on"] == _today().isoformat()


@pytest.mark.asyncio
async def test_every_term_on_the_date_counts_whatever_their_order(api_database) -> None:
    alice = await member(api_database, "rules-act-on-order")
    sims = await _sims(alice)
    await sims.add("Card", 20)

    got = {}
    for name, q in (
        ("upper first", "sim.expiry<+30d sim.expiry>today"),
        ("lower first", "sim.expiry>today sim.expiry<+30d"),
        # Both must find it: the later of their first days.
        ("two leads", "sim.expiry<+60d sim.expiry<+30d"),
        # The date under an OR is not the one every find needs.
        ("or first", "(sim.expiry<+5d OR status:owned) sim.expiry<+30d"),
        # Only under an OR: either side may be why it is found, so no day to act on.
        ("only or", "sim.expiry<+5d OR sim.expiry<+30d"),
    ):
        [item] = await _things(alice, await _rule(alice, q, name=name))
        got[name] = item["act_on"]

    assert got == {
        "upper first": _ago(9),
        "lower first": _ago(9),
        "two leads": _ago(9),
        "or first": _ago(9),
        "only or": None,
    }


def test_months_step_as_the_search_steps_them() -> None:
    today = date(2026, 11, 30)
    # On 2027-02-28 three months on is 2027-05-28; on 2027-03-01, 2027-06-01.
    assert first_day(_term("sim.expiry<+3m"), date(2027, 5, 31), today) == date(2027, 3, 1)
    assert first_day(_term("sim.expiry<+1m"), date(2027, 3, 15), today) == date(2027, 2, 16)
    assert first_day(_term("sim.expiry<=+1m"), date(2027, 2, 28), today) == date(2027, 1, 28)


def test_terms_without_a_lead_time_have_no_first_day() -> None:
    today = date(2026, 11, 30)
    value = date(2027, 1, 10)
    assert first_day(_term("sim.expiry<2027-06"), value, today) is None
    assert first_day(_term("sim.expiry>-30d"), value, today) is None
    assert first_day(_term("sim.expiry!=today"), value, today) is None
    # Past its day: ``expiry<today`` finds it from the day after.
    assert first_day(_term("sim.expiry<today"), value, today) == date(2027, 1, 11)
    assert first_day(_term("sim.expiry:today..+30d"), value, today) == date(2026, 12, 11)
