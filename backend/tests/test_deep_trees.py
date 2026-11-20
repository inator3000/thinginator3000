"""A tree nested deeper than a thousand levels.

An import may nest Things as deep as its archive says (and so may a long
series of creates): every walk over the tree has to reach the bottom, or a
move closes a loop, a subtree delete leaves orphans and an export or a count
quietly holds less. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from db.models import Thing
from tests.export_support import fetch_export, import_own, own_zip
from tests.things_support import member

pytestmark = pytest.mark.asyncio

DEPTH = 1100


async def _names(api_database) -> dict[str, str]:
    async with api_database.session_factory() as db:
        rows = (await db.execute(select(Thing.name, Thing.id))).all()
    return {name: str(thing_id) for name, thing_id in rows}


async def _chain(api_database, owner) -> dict[str, str]:
    """``level 1`` (a place) holding ``level 2`` holding … ``level 1100``, each priced 1 EUR."""

    things = [
        {
            "id": f"t{n}",
            "name": f"level {n}",
            "price": "1.00",
            "currency": "EUR",
            **({"parent": f"t{n - 1}"} if n > 1 else {"is_place": True}),
        }
        for n in range(1, DEPTH + 1)
    ]
    done = await import_own(api_database, owner, own_zip(things))
    assert done["status"] == "done", done
    assert done["result"]["places"] + done["result"]["things"] == DEPTH, done["result"]
    return await _names(api_database)


async def test_a_move_into_a_descendant_far_below_is_refused(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = await _chain(api_database, bob)
    top, bottom = things["level 1"], things[f"level {DEPTH}"]

    status, body, _ = await bob.call("POST", f"/api/things/{top}/move", {"parent_id": bottom})

    assert status == 409, body
    assert body["detail"]["code"] == "thing.move_cycle"
    assert (await bob.ok("GET", f"/api/things/{top}"))["parent_id"] is None


async def test_a_subtree_delete_removes_the_whole_chain(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = await _chain(api_database, bob)
    await bob.thing("Kept")

    deleted = await bob.ok("DELETE", f"/api/things/{things['level 1']}", children="delete_subtree")

    assert deleted["deleted_descendants"] == DEPTH - 1
    assert sorted(await _names(api_database)) == ["Kept"]


async def test_the_things_export_and_its_counts_reach_the_bottom(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = await _chain(api_database, bob)
    top = things["level 1"]

    detail = await bob.ok("GET", f"/api/things/{top}")
    export = await fetch_export(bob, f"/api/things/{top}/export")
    bottom = await bob.ok("GET", f"/api/things/{things[f'level {DEPTH}']}")

    assert detail["descendants_count"] == DEPTH - 1
    assert [
        (line["currency"], line["total"], line["things"])
        for line in detail["contents_value"]["inside"]
    ] == [("EUR", f"{DEPTH - 1}.00", DEPTH - 1)]
    assert len(export.things) == DEPTH
    assert len(bottom["path"]) == DEPTH - 1
    assert bottom["path"][0]["name"] == "level 1"


async def test_a_place_search_finds_what_lies_far_below(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    await _chain(api_database, bob)

    page = await bob.ok("GET", "/api/things", q=f'place:"level 1" "level {DEPTH}"', limit=5)

    assert [item["name"] for item in page["items"]] == [f"level {DEPTH}"]
