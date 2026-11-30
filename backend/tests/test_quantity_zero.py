"""A Thing may be out of stock: quantity 0. It stays where it is, with its
status, and the search finds it; History says it went to 0. A move still
takes at least one, and an import keeps a 0 as it came.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import pytest

from tests.export_support import import_own, own_zip, things_by_name, warning_counts
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _names(who, q: str) -> list[str]:
    return sorted(item["name"] for item in (await who.ok("GET", "/api/things", q=q))["items"])


async def test_a_thing_used_up_stays_where_it_is_at_zero(api_database) -> None:
    alice = await member(api_database, "alice")
    drawer = await alice.thing("Drawer")
    atom = await alice.thing("M5 Atom Lite", quantity=1, parent_id=drawer["id"])
    await alice.thing("Cable", quantity=4)

    used_up = await alice.ok("PATCH", f"/api/things/{atom['id']}", {"quantity": 0})

    assert used_up["quantity"] == 0
    got = await alice.ok("GET", f"/api/things/{atom['id']}")
    assert (got["quantity"], got["parent_id"], got["status"]) == (0, drawer["id"], "owned")
    assert await _names(alice, "quantity:0") == ["M5 Atom Lite"]
    assert await _names(alice, "quantity<1") == ["M5 Atom Lite"]
    assert "M5 Atom Lite" in await _names(alice, "")
    events = (await alice.ok("GET", f"/api/things/{atom['id']}/events"))["items"]
    assert events[0]["payload"]["changes"]["quantity"] == {"from": 1, "to": 0}
    # And back in stock.
    restocked = await alice.ok("PATCH", f"/api/things/{atom['id']}", {"quantity": 1})
    assert restocked["quantity"] == 1


async def test_a_thing_is_made_out_of_stock_but_never_below(api_database) -> None:
    alice = await member(api_database, "alice")

    wanted = await alice.thing("Spare fuse", quantity=0)

    assert wanted["quantity"] == 0
    for path, method, body in (
        ("/api/things", "POST", {"name": "Less", "quantity": -1}),
        (f"/api/things/{wanted['id']}", "PATCH", {"quantity": -1}),
    ):
        status, answer, _ = await alice.call(method, path, body)
        assert status == 422, (path, answer)
    assert (await alice.ok("GET", f"/api/things/{wanted['id']}"))["quantity"] == 0


async def test_a_move_takes_at_least_one(api_database) -> None:
    alice = await member(api_database, "alice")
    box = await alice.thing("Box")
    screws = await alice.thing("Screws", quantity=10)

    status, body, _ = await alice.call(
        "POST", f"/api/things/{screws['id']}/move", {"parent_id": box["id"], "quantity": 0}
    )

    assert status == 422, body
    assert (await alice.ok("GET", f"/api/things/{screws['id']}"))["parent_id"] is None


async def test_an_import_keeps_an_out_of_stock_thing_at_zero(api_database) -> None:
    bob = await member(api_database, "bob")
    data = own_zip(
        [
            {"id": "t1", "name": "Used up", "quantity": 0},
            {"id": "t2", "name": "Less than none", "quantity": -2},
        ]
    )

    done = await import_own(api_database, bob, data)

    things = await things_by_name(bob)
    assert (things["Used up"]["quantity"], things["Less than none"]["quantity"]) == (0, 0)
    assert warning_counts(done["preview"]["warnings"]).get("quantity_rounded") == 1
