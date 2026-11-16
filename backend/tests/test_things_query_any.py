"""``key:any`` in a Things search: no filter on that key, for every key the
language has. It lets go of the terms before it about that key alone
(``status:wanted status:any`` finds every status), so a search laid over the
workspace's default search can undo the default's term. ``key:"any"`` is the
value "any"; ``-key:any`` and ``key=any`` are refused, as ``key:*`` is with
another operator.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.test_things_query_api import EVERYTHING, _homelab, _invalid, _names
from tests.things_support import member

pytestmark = pytest.mark.asyncio

# Every key of one part, and a class field of each kind (text, url, number, slot).
KEYS = ["status", "is", "class", "tag", "place", "name", "maker", "manufacturer", "model", "serial"]
FIELDS = ["server.motherboard", "server.manual", "gpu.vram", "server.gpu"]


async def _with_rack(alice, api_database) -> list[str]:
    await _homelab(alice, api_database)
    rack = await alice.thing("Rack", is_place=True)
    await alice.thing("Company laptop", status="gone", parent_id=rack["id"], model="X1")
    return sorted([*EVERYTHING, "Rack", "Company laptop"])


@pytest.mark.parametrize("key", [*KEYS, *FIELDS])
async def test_key_any_alone_filters_nothing(api_database, key) -> None:
    alice = await member(api_database, "alice")
    everything = await _with_rack(alice, api_database)

    assert await _names(alice, f"{key}:any") == everything
    assert await _names(alice, f"{key.upper()}:ANY") == everything


@pytest.mark.parametrize(
    ("narrowed", "key"),
    [
        ("status:wanted", "status"),
        ("is:place", "is"),
        ("-is:place", "is"),
        ("class:gpu", "class"),
        ("tag:boxes", "tag"),
        ("place=rack", "place"),
        ("name:eva", "name"),
        ("maker:asus", "maker"),
        ("maker:asus", "manufacturer"),
        ("model:x1", "model"),
        ("serial:*", "serial"),
        ("server.motherboard:asus", "server.motherboard"),
        ("server.manual:*", "server.manual"),
        ("gpu.vram>=20", "gpu.vram"),
        ("server.gpu:*", "server.gpu"),
    ],
)
async def test_key_any_lets_go_of_the_terms_before_it_about_that_key(
    api_database, narrowed, key
) -> None:
    alice = await member(api_database, "alice")
    everything = await _with_rack(alice, api_database)
    alone = await _names(alice, narrowed)
    assert alone != everything

    assert await _names(alice, f"{narrowed} {key}:any") == everything
    # After it, a term narrows again: the last word on the key counts.
    assert await _names(alice, f"{key}:any {narrowed}") == alone


async def test_key_any_keeps_the_rest_of_the_search(api_database) -> None:
    alice = await member(api_database, "alice")
    await _with_rack(alice, api_database)

    assert await _names(alice, "status:owned class:gpu status:any") == [
        "Arc A380",
        "RTX 3060",
        "RTX 4090",
    ]
    # A term about another key too is not the key's alone: it stays.
    assert await _names(alice, "(status:wanted OR tag:boxes) status:any") == [
        "Motherboard box",
        "RTX 3060",
    ]
    assert await _names(alice, "status:wanted OR status:any") == await _names(alice, "")


async def test_quoted_any_is_the_value_any(api_database) -> None:
    alice = await member(api_database, "alice")
    await _with_rack(alice, api_database)

    assert await _names(alice, 'name:"any"') == ["Company laptop"]
    assert await _names(alice, 'tag:"any"') == []


@pytest.mark.parametrize("key", [*KEYS, *FIELDS])
async def test_leaving_out_key_any_is_refused(api_database, key) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    message, pointed = await _invalid(alice, f"name:eva -{key}:any")
    assert pointed == f"-{key}:any"
    assert "without -" in message


async def test_any_goes_after_a_colon_and_after_a_key_there_is(api_database) -> None:
    alice = await member(api_database, "alice")
    await _homelab(alice, api_database)

    message, pointed = await _invalid(alice, "status=any")
    assert (pointed, "key:any" in message) == ("status=any", True)
    _message, pointed = await _invalid(alice, "colour:any")
    assert pointed == "colour"
    _message, pointed = await _invalid(alice, "server.colour:any")
    assert pointed == "colour"
    _message, pointed = await _invalid(alice, "router.motherboard:any")
    assert pointed == "router"
