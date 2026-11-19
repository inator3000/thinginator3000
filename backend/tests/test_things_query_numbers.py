"""A number in a search is compared as written, whatever the column keeps.

The price keeps cents, a number field six decimals and the quantity whole
numbers; a search may name a number with more decimals or more digits than
that. Before the comparison was made on the number as written, PostgreSQL
rounded it to the column first (``price>9.999`` missed 10.00) or failed on it
(``price<1000000000000``, ``price>1e-99999``: 500), and SQLite read a tiny one
as 0 (``price>=1e-99999`` found the free ones). Every test runs on SQLite and
PostgreSQL.
"""

from __future__ import annotations

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _found(alice, q: str) -> list[str]:
    status, body, _ = await alice.call("GET", "/api/things", q=q)
    assert status == 200, (q, status, body)
    return sorted(t["name"] for t in body["items"])


async def _things(alice) -> None:
    gpu = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "GPU", "fields": [{"name": "VRAM", "type": "number", "unit": "GB"}]},
    )
    vram = gpu["fields"][0]["id"]
    await alice.thing("ten", price="10.00", currency="EUR", quantity=2)
    await alice.thing("free", price="0", currency="EUR")
    await alice.thing(
        "card", class_ids=[gpu["id"]], field_values=[{"field_id": vram, "value": "10"}]
    )


@pytest.mark.parametrize(
    ("q", "want"),
    [
        # More decimals than the column keeps.
        ("price>9.999", ["ten"]),
        ("price<10.001", ["free", "ten"]),
        ("price:0.001", []),
        ("price=9.999", []),
        ("price:9.995..9.999", []),
        ("price:9.999..10.001", ["ten"]),
        ("gpu.vram>9.9999999", ["card"]),
        ("gpu.vram:10.0000001", []),
        ("gpu.vram>=10.0000001", []),
        ("qty>1.5", ["ten"]),
        ("qty<1.5", ["card", "free"]),
        ("10.0000001", []),
        # More digits than the column holds.
        ("price<1000000000000", ["free", "ten"]),
        ("price>1000000000000", []),
        ("gpu.vram<100000000000000000", ["card"]),
        ("qty<100000000000000000", ["card", "free", "ten"]),
        ("qty>100000000000", []),
    ],
)
async def test_a_number_is_compared_as_written(api_database, q: str, want: list[str]) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)

    assert await _found(alice, q) == want, q


@pytest.mark.parametrize(
    ("q", "want"),
    [
        # Finer than anything a database binds: still between 0 and 0.000001.
        ("price>1e-99999", ["ten"]),
        ("price>=1e-99999", ["ten"]),
        ("price<=1e-99999", ["free"]),
        ("price:-1..1e-99999", ["free"]),
        ("gpu.vram>1e-99999", ["card"]),
        ("gpu.vram=1e-99999", []),
        ("price>-1e-99999", ["free", "ten"]),
        ("price<-1e-99999", []),
    ],
)
async def test_a_number_finer_than_any_value_is_compared_as_written(
    api_database, q: str, want: list[str]
) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)

    assert await _found(alice, q) == want, q


async def test_a_word_too_small_for_any_value_still_finds_its_text(api_database) -> None:
    alice = await member(api_database, "alice")
    await _things(alice)
    await alice.thing("note 1e-99999")

    assert await _found(alice, "1e-99999") == ["note 1e-99999"]
