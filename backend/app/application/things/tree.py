"""Ancestors and descendants of Things: recursive CTEs that run on PostgreSQL and SQLite."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.contracts.things import ThingStatus
from db.models import Thing, Workspace

# Moves refuse cycles, so a walk never revisits a Thing. Each walk still
# discards a row it has produced before (``UNION``, not ``UNION ALL``): a cycle
# that got into the table some other way ends the walk instead of running it
# forever. No depth bound: an import or a long run of creates may nest a tree
# deeper than any bound, and a walk cut short there lets a move close a loop and
# a subtree delete leave Things behind.


def descendants_cte(workspace_id: UUID, root_ids: Iterable[UUID], name: str = "descendants"):
    """``(root_id, id)`` for every Thing below each of ``root_ids``."""

    start = select(
        Thing.parent_id.label("root_id"),
        Thing.id.label("id"),
    ).where(Thing.workspace_id == workspace_id, Thing.parent_id.in_(list(root_ids)))
    walk = start.cte(name, recursive=True)
    child = aliased(Thing)
    return walk.union(
        select(walk.c.root_id, child.id).where(
            child.workspace_id == workspace_id,
            child.parent_id == walk.c.id,
        )
    )


def ancestors_cte(workspace_id: UUID, start_ids: Iterable[UUID], name: str = "ancestors"):
    """``(start_id, id)`` for every ancestor of each of ``start_ids``."""

    start = select(
        Thing.id.label("start_id"),
        Thing.parent_id.label("id"),
    ).where(
        Thing.workspace_id == workspace_id,
        Thing.id.in_(list(start_ids)),
        Thing.parent_id.is_not(None),
    )
    walk = start.cte(name, recursive=True)
    parent = aliased(Thing)
    return walk.union(
        select(walk.c.start_id, parent.parent_id).where(
            parent.workspace_id == workspace_id,
            parent.id == walk.c.id,
            parent.parent_id.is_not(None),
        )
    )


async def paths(
    db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID]
) -> dict[UUID, list[Thing]]:
    """Each Thing's ancestors, top level first."""

    ids = list(thing_ids)
    result: dict[UUID, list[Thing]] = {thing_id: [] for thing_id in ids}
    if not ids:
        return result
    walk = ancestors_cte(workspace_id, ids)
    rows = await db.execute(
        select(walk.c.start_id, Thing)
        .join(Thing, Thing.id == walk.c.id)
        .where(Thing.workspace_id == workspace_id)
    )
    # A Thing's ancestors are one chain: from the top level, each holds the next.
    below: dict[UUID, dict[UUID | None, Thing]] = {thing_id: {} for thing_id in ids}
    for start_id, ancestor in rows:
        below[start_id][ancestor.parent_id] = ancestor
    for start_id, chain in below.items():
        ancestor = chain.get(None)
        while ancestor is not None and len(result[start_id]) < len(chain):
            result[start_id].append(ancestor)
            ancestor = chain.get(ancestor.id)
    return result


async def ancestor_ids(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> set[UUID]:
    walk = ancestors_cte(workspace_id, [thing_id])
    return set((await db.execute(select(walk.c.id))).scalars())


async def descendants_counts(
    db: AsyncSession, workspace_id: UUID, root_ids: Iterable[UUID]
) -> dict[UUID, int]:
    ids = list(root_ids)
    if not ids:
        return {}
    walk = descendants_cte(workspace_id, ids)
    rows = await db.execute(select(walk.c.root_id, func.count()).group_by(walk.c.root_id))
    counts = dict.fromkeys(ids, 0)
    counts.update({root_id: count for root_id, count in rows})
    return counts


async def children_counts(
    db: AsyncSession, workspace_id: UUID, parent_ids: Iterable[UUID]
) -> dict[UUID, tuple[int, int]]:
    """How many Things each of ``parent_ids`` holds directly: all of them (what
    a delete or a move acts on), and those not gone (what its Inside lists)."""

    ids = list(parent_ids)
    if not ids:
        return {}
    rows = await db.execute(
        select(
            Thing.parent_id,
            func.count(),
            func.count().filter(Thing.status != ThingStatus.GONE.value),
        )
        .where(Thing.workspace_id == workspace_id, Thing.parent_id.in_(ids))
        .group_by(Thing.parent_id)
    )
    counts = dict.fromkeys(ids, (0, 0))
    counts.update({parent_id: (count, kept) for parent_id, count, kept in rows})
    return counts


async def lock_tree(db: AsyncSession, workspace_id: UUID) -> None:
    """Serialise changes to the shape of one workspace's tree.

    Two moves checked against each other's old state could close a cycle
    (A into B while B goes into A), and a subtree delete could miss a Thing
    moved or created inside it meanwhile. Asset ids are handed out under it
    too: two creates never take the same next number. On PostgreSQL this takes a row lock
    on the workspace that only these writers ask for (``FOR NO KEY UPDATE``
    leaves plain inserts referencing the workspace alone). It is a PostgreSQL
    guarantee only: SQLite (tests) renders no lock, and two concurrent moves
    there read before either writes.
    """

    await db.execute(
        select(Workspace.id).where(Workspace.id == workspace_id).with_for_update(key_share=True)
    )
