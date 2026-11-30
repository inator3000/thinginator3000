"""A subtree larger than one statement's parameters (PostgreSQL only).

asyncpg sends at most 32,767 parameters per statement; two Homebox imports
(20,000 Things each) into one place pass that.
"""

from __future__ import annotations

import pytest
from sqlalchemy import make_url, text

from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

COUNT = 33_000


async def test_deleting_a_subtree_of_33000_things_works(postgres_schema_database: str) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        garage = await alice.thing("Garage", is_place=True)
        box = await alice.thing("Box", parent_id=garage["id"])
        await alice.thing("Kept", parent_id=garage["id"])
        async with database.engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO things (id, workspace_id, parent_id, name, name_key,"
                    " is_place, status, quantity, details_shown, purchase_shown,"
                    " created_at, updated_at)"
                    " SELECT gen_random_uuid(), parent.workspace_id, parent.id,"
                    " 'Screw ' || n, 'screw ' || n, false, 'owned', 1, true, true,"
                    " now(), now()"
                    " FROM generate_series(1, :count) AS n,"
                    " (SELECT id, workspace_id FROM things WHERE id = :box) AS parent"
                ),
                {"count": COUNT, "box": box["id"]},
            )

        result = await alice.ok("DELETE", f"/api/things/{garage['id']}", children="delete_subtree")

        assert result == {"ok": True, "deleted_descendants": COUNT + 2, "moved_children": 0}
        assert (await alice.ok("GET", "/api/things"))["total"] == 0
