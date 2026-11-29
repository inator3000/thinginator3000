"""Tag tree writes sent at the same time, on PostgreSQL.

A tag made under B and B moved down to the fifth level are each valid
alone; together they would put the new tag at the sixth. Every writer that
places a tag takes the workspace's tag-tree lock before it reads the tree,
so the move, waiting for the new tag's request to finish, sees that tag and
is refused: no tag ever ends deeper than five levels. PostgreSQL only:
SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio
from itertools import pairwise

import pytest
from sqlalchemy import make_url

from app.application.things import tags
from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _depths(rows: list[dict]) -> dict[str, int]:
    parents = {tag["id"]: tag["parent_id"] for tag in rows}
    out = {}
    for tag in rows:
        depth, at = 1, tag["parent_id"]
        while at is not None:
            depth += 1
            at = parents.get(at)
        out[tag["name"]] = depth
    return out


async def test_a_branch_moved_while_a_tag_is_made_under_it_never_goes_past_five_levels(
    postgres_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(url.render_as_string(hide_password=False)) as database:
        alice = await member(database, "alice")
        # Level 1 to 4, each under the one before; a Thing on the lowest keeps
        # them listed. B sits at the top.
        await alice.thing("Probe", tags=["L4"])
        levels = [await alice.ok("POST", "/api/things/tags", {"name": f"L{n}"}) for n in (1, 2, 3)]
        levels.append(await alice.ok("POST", "/api/things/tags", {"name": "L4"}))
        for upper, lower in pairwise(levels):
            await alice.ok("PATCH", f"/api/things/tags/{lower['id']}", {"parent_id": upper["id"]})
        await alice.thing("Branch", tags=["B"])
        branch = await alice.ok("POST", "/api/things/tags", {"name": "B"})

        # Hold the request that makes C under B open once C is placed, until
        # the move has been sent: the move then runs while C is written but
        # not yet saved.
        placed, release = asyncio.Event(), asyncio.Event()
        count = tags._things_count

        async def held(db, workspace_id, tag_id):
            if not placed.is_set():
                placed.set()
                await release.wait()
            return await count(db, workspace_id, tag_id)

        monkeypatch.setattr(tags, "_things_count", held)

        async def move():
            await placed.wait()
            sent = asyncio.ensure_future(
                alice.call(
                    "PATCH", f"/api/things/tags/{branch['id']}", {"parent_id": levels[3]["id"]}
                )
            )
            await asyncio.sleep(0.5)
            release.set()
            return await sent

        (made, made_body, _), (moved, moved_body, _) = await asyncio.gather(
            alice.call("POST", "/api/things/tags", {"name": "C", "parent_id": branch["id"]}),
            move(),
        )
        monkeypatch.undo()

        assert (made, moved) == (200, 409), (made_body, moved_body)
        await alice.thing("Leaf", tags=["C"])
        depths = _depths(await alice.ok("GET", "/api/things/tags"))
        assert depths["C"] == 2
        assert max(depths.values()) <= 5, depths
