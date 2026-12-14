"""The fill sheet of a slot offers the stock first, as a client sees it: in
each group a Thing of several (a pack, one of which is split off) leads,
then Things in no slot, and Things in another Thing's slot come last, named
by the slot they fill. A group cut at its page size keeps that order.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database (the release gate's PostgreSQL leg).
"""

from __future__ import annotations

import pytest

from app.application.things import slot_queries
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _fans(alice) -> dict:
    """A Fan class; a Server whose Fans slot accepts it; EVA-07 to fill, EVA-04
    with one fan in its slot, and a box."""

    fan = await alice.ok("POST", "/api/classes", {"name": "Fan"})
    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [{"name": "Fans", "type": "item", "accepts_class_ids": [fan["id"]]}],
        },
    )
    slot = server["fields"][0]["id"]
    eva07 = await alice.thing("EVA-07", class_ids=[server["id"]])
    eva04 = await alice.thing("EVA-04", class_ids=[server["id"]])
    box = await alice.thing("Box 3")
    return {"fan": fan["id"], "slot": slot, "eva07": eva07, "eva04": eva04, "box": box}


def _p12(name: str, **fields) -> dict:
    return {"name": name, "manufacturer": "Arctic", "model": "P12 Pro", **fields}


async def _candidates(alice, c: dict, q: str | None = None) -> dict:
    path = f"/api/things/{c['eva07']['id']}/slots/{c['slot']}/candidates"
    return await alice.ok("GET", path + (f"?q={q}" if q else ""))


def _rows(group: list[dict]) -> list[tuple[str, int, str | None]]:
    return [(x["thing"]["name"], x["thing"]["quantity"], x["slot_name"]) for x in group]


async def test_the_pack_leads_and_a_fan_in_another_slot_comes_last(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _fans(alice)
    fan = [c["fan"]]
    # Names that sort the other way round: by name alone the installed fan
    # would lead and the pack would trail.
    await alice.ok(
        "POST",
        "/api/things",
        _p12("Arctic P12 A", class_ids=fan, parent_id=c["eva04"]["id"], slot_field_id=c["slot"]),
    )
    await alice.ok(
        "POST", "/api/things", _p12("Arctic P12 B", class_ids=fan, parent_id=c["box"]["id"])
    )
    await alice.ok("POST", "/api/things", _p12("Arctic P12 C", class_ids=fan))
    await alice.ok("POST", "/api/things", _p12("Arctic P12 Z pack", class_ids=fan, quantity=14))
    # Of no accepted class: the same order among the others.
    await alice.ok(
        "POST",
        "/api/things",
        _p12("Arctic P12 D", parent_id=c["eva04"]["id"], slot_field_id=c["slot"]),
    )
    await alice.ok("POST", "/api/things", _p12("Arctic P12 Y pair", quantity=2))
    await alice.thing("Noctua NF-A12", class_ids=fan)

    found = await _candidates(alice, c, "p12")
    assert _rows(found["accepted"]) == [
        ("Arctic P12 Z pack", 14, None),
        ("Arctic P12 B", 1, None),
        ("Arctic P12 C", 1, None),
        ("Arctic P12 A", 1, "Fans"),
    ]
    assert [x["will_move"] for x in found["accepted"]] == [False, True, False, True]
    assert _rows(found["others"]) == [("Arctic P12 Y pair", 2, None), ("Arctic P12 D", 1, "Fans")]

    # Without a search the filter does not change the order, only what is in it.
    unfiltered = await _candidates(alice, c)
    assert [x["thing"]["name"] for x in unfiltered["accepted"]] == [
        "Arctic P12 Z pack",
        "Arctic P12 B",
        "Arctic P12 C",
        "Noctua NF-A12",
        "Arctic P12 A",
    ]


async def test_already_inside_keeps_the_pack_first(api_database) -> None:
    alice = await member(api_database, "alice")
    c = await _fans(alice)
    inside = c["eva07"]["id"]
    await alice.ok("POST", "/api/things", _p12("Arctic P12 A", parent_id=inside))
    await alice.ok("POST", "/api/things", _p12("Arctic P12 Z pack", parent_id=inside, quantity=5))

    found = await _candidates(alice, c, "p12")
    assert _rows(found["inside"]) == [("Arctic P12 Z pack", 5, None), ("Arctic P12 A", 1, None)]


async def test_a_full_group_is_cut_after_the_stock(api_database, monkeypatch) -> None:
    alice = await member(api_database, "alice")
    c = await _fans(alice)
    fan = [c["fan"]]
    for name in ("Arctic P12 A", "Arctic P12 B", "Arctic P12 C"):
        await alice.ok(
            "POST",
            "/api/things",
            _p12(name, class_ids=fan, parent_id=c["eva04"]["id"], slot_field_id=c["slot"]),
        )
    await alice.ok("POST", "/api/things", _p12("Arctic P12 X", class_ids=fan))
    await alice.ok("POST", "/api/things", _p12("Arctic P12 Z pack", class_ids=fan, quantity=14))
    monkeypatch.setattr(slot_queries, "CANDIDATES_PER_GROUP", 2)

    found = await _candidates(alice, c, "p12")
    assert [x["thing"]["name"] for x in found["accepted"]] == ["Arctic P12 Z pack", "Arctic P12 X"]
