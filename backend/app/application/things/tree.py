"""Ancestors and descendants of Things: recursive CTEs that run on PostgreSQL and SQLite."""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import func, literal, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from db.models import Thing, Workspace

# Moves refuse cycles, so a walk never revisits a Thing. The bound only keeps
# a walk finite if a cycle ever got into the table some other way.
MAX_DEPTH = 1000


def descendants_cte(workspace_id: UUID, root_ids: Iterable[UUID], name: str = "descendants"):
    """``(root_id, id, depth)`` for every Thing below each of ``root_ids``."""

    start = select(
        Thing.parent_id.label("root_id"),
        Thing.id.label("id"),
        literal(1).label("depth"),
    ).where(Thing.workspace_id == workspace_id, Thing.parent_id.in_(list(root_ids)))
    walk = start.cte(name, recursive=True)
    child = aliased(Thing)
    return walk.union_all(
        select(walk.c.root_id, child.id, walk.c.depth + 1).where(
            child.workspace_id == workspace_id,
            child.parent_id == walk.c.id,
            walk.c.depth < MAX_DEPTH,
        )
    )


def ancestors_cte(workspace_id: UUID, start_ids: Iterable[UUID], name: str = "ancestors"):
    """``(start_id, id, depth)`` for every ancestor of each of ``start_ids``;
    depth 1 is the parent."""

    start = select(
        Thing.id.label("start_id"),
        Thing.parent_id.label("id"),
        literal(1).label("depth"),
    ).where(
        Thing.workspace_id == workspace_id,
        Thing.id.in_(list(start_ids)),
        Thing.parent_id.is_not(None),
    )
    walk = start.cte(name, recursive=True)
    parent = aliased(Thing)
    return walk.union_all(
        select(walk.c.start_id, parent.parent_id, walk.c.depth + 1).where(
            parent.workspace_id == workspace_id,
            parent.id == walk.c.id,
            parent.parent_id.is_not(None),
            walk.c.depth < MAX_DEPTH,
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
        select(walk.c.start_id, walk.c.depth, Thing)
        .join(Thing, Thing.id == walk.c.id)
        .where(Thing.workspace_id == workspace_id)
        .order_by(walk.c.start_id, walk.c.depth.desc())
    )
    for start_id, _depth, ancestor in rows:
        result[start_id].append(ancestor)
    return result


async def ancestor_ids(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> set[UUID]:
    walk = ancestors_cte(workspace_id, [thing_id])
    return set((await db.execute(select(walk.c.id))).scalars())


async def descendant_ids(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> list[UUID]:
    walk = descendants_cte(workspace_id, [thing_id])
    return list((await db.execute(select(walk.c.id))).scalars())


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
) -> dict[UUID, int]:
    ids = list(parent_ids)
    if not ids:
        return {}
    rows = await db.execute(
        select(Thing.parent_id, func.count())
        .where(Thing.workspace_id == workspace_id, Thing.parent_id.in_(ids))
        .group_by(Thing.parent_id)
    )
    counts = dict.fromkeys(ids, 0)
    counts.update({parent_id: count for parent_id, count in rows})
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
