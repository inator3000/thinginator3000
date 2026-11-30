"""Tag tree writes sent at the same time, on PostgreSQL.

A tag placed under B and B moved down to the fifth level are each valid
alone; together they would put the tag at the sixth. Every writer that
places a tag takes the workspace's tag-tree lock before it reads the tree,
so the move, waiting for the other write to finish, sees the tag under B
and is refused: no tag ever ends deeper than five levels. The other write is
a tag made under B (``POST``) or an import's tags filled in under B.
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio
from itertools import pairwise
from uuid import UUID

import pytest
from sqlalchemy import make_url

from app.application.things import tags
from db.models import Tag
from tests.databases import database_bundle
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

# How long the move runs before the other write is let go: it is waiting on
# the lock (or, without one, has read the tree) well before that.
HOLD_SECONDS = 0.5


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


async def _four_levels_and_a_branch(alice: Member) -> tuple[dict, dict]:
    """L1 to L4, each under the one before, and B at the top; a Thing on L4
    and one on B keep them listed. The lowest level and B."""

    await alice.thing("Probe", tags=["L4"])
    levels = [await alice.ok("POST", "/api/things/tags", {"name": f"L{n}"}) for n in (1, 2, 3)]
    levels.append(await alice.ok("POST", "/api/things/tags", {"name": "L4"}))
    for upper, lower in pairwise(levels):
        await alice.ok("PATCH", f"/api/things/tags/{lower['id']}", {"parent_id": upper["id"]})
    await alice.thing("Branch", tags=["B"])
    branch = await alice.ok("POST", "/api/things/tags", {"name": "B"})
    return levels[3], branch


async def _move_while_held(alice: Member, branch: dict, lowest: dict, placed, release):
    """Move B under the lowest level once the other write has placed its tag,
    and let that write go while the move runs."""

    await placed.wait()
    sent = asyncio.ensure_future(
        alice.call("PATCH", f"/api/things/tags/{branch['id']}", {"parent_id": lowest["id"]})
    )
    await asyncio.sleep(HOLD_SECONDS)
    release.set()
    return await sent


async def _assert_within_five_levels(alice: Member, leaf: str) -> None:
    await alice.thing("Leaf", tags=[leaf])
    depths = _depths(await alice.ok("GET", "/api/things/tags"))
    assert depths[leaf] == 2
    assert max(depths.values()) <= 5, depths


async def test_a_branch_moved_while_a_tag_is_made_under_it_never_goes_past_five_levels(
    postgres_schema_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        lowest, branch = await _four_levels_and_a_branch(alice)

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
        (made, made_body, _), (moved, moved_body, _) = await asyncio.gather(
            alice.call("POST", "/api/things/tags", {"name": "C", "parent_id": branch["id"]}),
            _move_while_held(alice, branch, lowest, placed, release),
        )
        monkeypatch.undo()

        assert (made, moved) == (200, 409), (made_body, moved_body)
        await _assert_within_five_levels(alice, "C")


async def test_a_branch_moved_while_an_import_fills_a_tag_in_under_it_never_goes_past_five_levels(
    postgres_schema_database: str,
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        lowest, branch = await _four_levels_and_a_branch(alice)
        async with database.session_factory() as db:
            workspace_id: UUID = (await db.get(Tag, UUID(branch["id"]))).workspace_id

        # An import's last step, in its own transaction as the import runs
        # it: D is made under B, then the transaction stays open until the
        # move has been sent.
        placed, release = asyncio.Event(), asyncio.Event()

        async def fill() -> int:
            async with database.session_factory() as db:
                made = await tags.fill_tag_tree(
                    db, workspace_id, [tags.TagSpec(name="D", parent="B")]
                )
                placed.set()
                await release.wait()
                await db.commit()
                return made

        made, (moved, moved_body, _) = await asyncio.gather(
            fill(), _move_while_held(alice, branch, lowest, placed, release)
        )

        assert made == 1
        assert moved == 409, moved_body
        await _assert_within_five_levels(alice, "D")
