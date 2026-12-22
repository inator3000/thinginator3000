"""A workspace's tags, created on first use whatever the case of their name.

Tags form a tree: a tag may sit under another of the same workspace, at most
``TAG_DEPTH_MAX`` levels deep (a tag at the top is level 1, as Homebox counts),
and never under itself or a tag below it. Filtering by a tag finds the Things
that carry it or any tag below it (``tagged_things``), as Homebox does.

A tag's icon and colour are only how it is drawn; a tag without them looks as
it always did.

A tag is made on first use or on its own (``create_tag``), and stays until it
is deleted (``delete_tag``): deleting one takes it off every Thing that has it,
each with a History entry as a bulk edit's tag removal writes, and the tags
under it move up to the tag it sat under.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit import uuid7
from inator_backend_kit.context import OperationContext
from sqlalchemy import Select, delete, func, insert, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.application import errors
from app.application.things import tree
from app.contracts.tags import TAG_DEPTH_MAX, TagCreate, TagPatch
from app.ports.persistence import UnitOfWorkFactory
from db.models import Tag, Thing, ThingEvent, ThingTag, name_key, utc_now


@dataclass(frozen=True, slots=True)
class TagSpec:
    """What an export says of one tag: the tag it sits under by name, its icon
    and colour (already in the shapes the contracts take, or ``None``)."""

    name: str
    parent: str | None = None
    icon: str | None = None
    color: str | None = None


async def tag_ids_for(db: AsyncSession, workspace_id: UUID, names: list[str]) -> list[UUID]:
    """The workspace's tag for each name, created on first use."""

    ids = []
    for name in names:
        key = name_key(name)
        existing = select(Tag.id).where(Tag.workspace_id == workspace_id, Tag.name_key == key)
        tag_id = (await db.execute(existing)).scalar_one_or_none()
        if tag_id is None:
            try:
                async with db.begin_nested():
                    tag = Tag(workspace_id=workspace_id, name=name)
                    db.add(tag)
                    await db.flush()
                    tag_id = tag.id
            except IntegrityError:
                # Another request created it first.
                tag_id = (await db.execute(existing)).scalar_one()
        ids.append(tag_id)
    return ids


async def places_of(db: AsyncSession, workspace_id: UUID, tag_ids: Iterable[UUID]) -> list[dict]:
    """Each of these tags as ``make_again`` makes it (JSON): its id, its
    name, the tag it sits under, its icon and colour."""

    rows = await db.execute(
        select(Tag)
        .where(Tag.workspace_id == workspace_id, Tag.id.in_(list(tag_ids)))
        .order_by(Tag.name_key)
    )
    return [
        {
            "id": str(tag.id),
            "name": tag.name,
            "parent_id": None if tag.parent_id is None else str(tag.parent_id),
            "icon": tag.icon,
            "color": tag.color,
        }
        for tag in rows.scalars()
    ]


async def make_again(db: AsyncSession, workspace_id: UUID, places: Sequence[dict]) -> None:
    """The tags of ``places`` deleted since, made again where they were, each
    with its icon and colour; at the top level when the tag it sat under is
    gone too, or moved so deep that it no longer fits. A tag that is there
    still (under another name too), or whose name another has, is left alone."""

    if not places:
        return
    await lock_tag_tree(db, workspace_id)
    parents = await _tree(db, workspace_id)
    keys = [name_key(place["name"]) for place in places]
    taken = set(
        (
            await db.execute(
                select(Tag.name_key).where(Tag.workspace_id == workspace_id, Tag.name_key.in_(keys))
            )
        ).scalars()
    )
    gone = {
        UUID(place["id"]): place
        for place in places
        if UUID(place["id"]) not in parents and name_key(place["name"]) not in taken
    }
    while gone:
        # One that sat under another of them after it.
        tag_id = next((one for one in gone if _uuid(gone[one]["parent_id"]) not in gone), None)
        place = gone.pop(tag_id if tag_id is not None else next(iter(gone)))
        tag_id, parent_id = UUID(place["id"]), _uuid(place["parent_id"])
        parents[tag_id] = None
        if parent_id not in parents or placement_problem(parents, tag_id, parent_id):
            parent_id = None
        parents[tag_id] = parent_id
        db.add(
            Tag(
                id=tag_id,
                workspace_id=workspace_id,
                name=place["name"],
                parent_id=parent_id,
                icon=place["icon"],
                color=place["color"],
            )
        )
        await db.flush()


def _uuid(text: str | None) -> UUID | None:
    return None if text is None else UUID(text)


def tagged_things(workspace_id: UUID, keys: Iterable[str], name: str = "tag_tree") -> Select:
    """The ids of the Things that carry a tag of one of these name keys
    (``name_key``) or any tag below one. ``name``: the walk's CTE, one per
    use in a statement."""

    start = select(Tag.id.label("id")).where(
        Tag.workspace_id == workspace_id, Tag.name_key.in_(list(keys))
    )
    walk = start.cte(name, recursive=True)
    child = aliased(Tag)
    # ``UNION``: a cycle in the table (never written by the app) ends the walk.
    walk = walk.union(
        select(child.id).where(child.workspace_id == workspace_id, child.parent_id == walk.c.id)
    )
    return select(ThingTag.thing_id).where(
        ThingTag.workspace_id == workspace_id, ThingTag.tag_id.in_(select(walk.c.id))
    )


# -- the tree -----------------------------------------------------------------


def _depth(parents: dict[UUID, UUID | None], tag_id: UUID) -> int:
    """The level ``tag_id`` sits at: 1 at the top."""

    depth, seen, at = 1, {tag_id}, parents.get(tag_id)
    while at is not None and at not in seen:
        seen.add(at)
        depth += 1
        at = parents.get(at)
    return depth


def _height(parents: dict[UUID, UUID | None], tag_id: UUID) -> int:
    """How many levels ``tag_id`` and the tags below it take: 1 for a leaf."""

    children: dict[UUID | None, list[UUID]] = {}
    for child, parent in parents.items():
        children.setdefault(parent, []).append(child)
    height, level, seen = 0, [tag_id], {tag_id}
    while level:
        height += 1
        level = [c for at in level for c in children.get(at, []) if c not in seen]
        seen.update(level)
    return height


def _under(parents: dict[UUID, UUID | None], tag_id: UUID, ancestor: UUID) -> bool:
    """Whether ``tag_id`` is ``ancestor`` or sits somewhere below it."""

    seen: set[UUID] = set()
    at: UUID | None = tag_id
    while at is not None and at not in seen:
        if at == ancestor:
            return True
        seen.add(at)
        at = parents.get(at)
    return False


def placement_problem(
    parents: dict[UUID, UUID | None], tag_id: UUID, parent_id: UUID
) -> errors.ApplicationError | None:
    """Why ``tag_id`` cannot go under ``parent_id`` (both in ``parents``,
    every tag of the workspace by its parent), or ``None`` when it can."""

    if _under(parents, parent_id, tag_id):
        return errors.tag_cycle()
    if _depth(parents, parent_id) + _height(parents, tag_id) > TAG_DEPTH_MAX:
        return errors.tag_too_deep(TAG_DEPTH_MAX)
    return None


async def lock_tag_tree(db: AsyncSession, workspace_id: UUID) -> None:
    """Serialise changes to one workspace's tag tree, until the transaction ends.

    Every writer that places a tag takes it before it reads the tree: two
    moves checked against each other's old tree could close a cycle (A under
    B while B goes under A), and a tag made under another meanwhile could take
    a moved branch past the depth limit. A lock on the tags' rows would miss
    a tag inserted meanwhile; this one key does not. On PostgreSQL it is an
    advisory lock only these writers ask for: saving a Thing with its tags
    never waits for it. SQLite (tests) takes none.
    """

    if db.get_bind().dialect.name == "postgresql":
        key = func.hashtextextended(f"thinginator.tag_tree:{workspace_id}", 0)
        await db.execute(select(func.pg_advisory_xact_lock(key)))


async def _tree(db: AsyncSession, workspace_id: UUID) -> dict[UUID, UUID | None]:
    """Every tag of the workspace by its parent; read under ``lock_tag_tree``."""

    rows = await db.execute(select(Tag.id, Tag.parent_id).where(Tag.workspace_id == workspace_id))
    return dict(rows.tuples().all())


# -- the API ------------------------------------------------------------------


def _out(tag: Tag, things_count: int) -> dict:
    return {
        "id": tag.id,
        "name": tag.name,
        "things_count": things_count,
        "parent_id": tag.parent_id,
        "icon": tag.icon,
        "color": tag.color,
    }


async def list_tags(workspace: OperationContext, db: AsyncSession) -> list[dict]:
    """Every tag of the workspace, by name, with the Things that carry it."""

    counts = (
        select(ThingTag.tag_id, func.count(ThingTag.thing_id).label("count"))
        .where(ThingTag.workspace_id == workspace.workspace_id)
        .group_by(ThingTag.tag_id)
        .subquery()
    )
    rows = (
        await db.execute(
            select(Tag, func.coalesce(counts.c.count, 0))
            .outerjoin(counts, counts.c.tag_id == Tag.id)
            .where(Tag.workspace_id == workspace.workspace_id)
            .order_by(Tag.name_key, Tag.id)
        )
    ).all()
    return [_out(tag, count) for tag, count in rows]


async def _things_count(db: AsyncSession, workspace_id: UUID, tag_id: UUID) -> int:
    return await db.scalar(
        select(func.count(ThingTag.thing_id)).where(
            ThingTag.workspace_id == workspace_id, ThingTag.tag_id == tag_id
        )
    )


async def _apply(
    db: AsyncSession, workspace_id: UUID, tag: Tag, values: dict, given: Sequence[str]
) -> None:
    if "parent_id" in given and values["parent_id"] != tag.parent_id:
        parent_id = values["parent_id"]
        if parent_id is not None:
            parents = await _tree(db, workspace_id)
            if parent_id not in parents:
                raise errors.tag_parent_not_found()
            problem = placement_problem(parents, tag.id, parent_id)
            if problem is not None:
                raise problem
        tag.parent_id = parent_id
    if "icon" in given:
        tag.icon = values["icon"]
    if "color" in given:
        tag.color = None if values["color"] is None else str(values["color"])
    await db.flush()


async def create_tag(
    payload: TagCreate,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> dict:
    """The workspace's tag of ``payload.name`` (made when there is none), with
    what else the payload gives set on it."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_tag_tree(db, workspace_id)
        if payload.create_only:
            tag = await _made(db, workspace_id, payload.name)
        else:
            (tag_id,) = await tag_ids_for(db, workspace_id, [payload.name])
            tag = await db.get(Tag, tag_id)
        given = sorted(payload.model_fields_set - {"name", "create_only"})
        await _apply(db, workspace_id, tag, payload.model_dump(), given)
        out = _out(tag, await _things_count(db, workspace_id, tag.id))
        await uow.commit()
        return out


async def _made(db: AsyncSession, workspace_id: UUID, name: str) -> Tag:
    """A new tag of this name, or ``tag.name_taken`` when the workspace has
    one, whatever its case (made meanwhile by a save of a Thing's tags too:
    the unique name refuses the insert)."""

    existing = await _name_had(db, workspace_id, name)
    if existing is not None:
        raise errors.tag_name_taken(existing)
    try:
        async with db.begin_nested():
            tag = Tag(workspace_id=workspace_id, name=name)
            db.add(tag)
            await db.flush()
    except IntegrityError:
        raise errors.tag_name_taken(await _name_had(db, workspace_id, name) or name) from None
    return tag


async def _name_had(db: AsyncSession, workspace_id: UUID, name: str) -> str | None:
    """The name of the workspace's tag that ``name`` names, whatever its case."""

    return await db.scalar(
        select(Tag.name).where(Tag.workspace_id == workspace_id, Tag.name_key == name_key(name))
    )


async def update_tag(
    tag_id: UUID,
    payload: TagPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> dict:
    """Set what ``payload`` gives on the tag; what it leaves out stays."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await lock_tag_tree(db, workspace_id)
        tag = await db.scalar(select(Tag).where(Tag.workspace_id == workspace_id, Tag.id == tag_id))
        if tag is None:
            raise errors.tag_not_found()
        await _apply(db, workspace_id, tag, payload.model_dump(), sorted(payload.model_fields_set))
        out = _out(tag, await _things_count(db, workspace_id, tag.id))
        await uow.commit()
        return out


async def _carriers(db: AsyncSession, workspace_id: UUID, tag_id: UUID) -> list[UUID]:
    """The Things that have the tag, read under its row's lock."""

    rows = await db.scalars(
        select(ThingTag.thing_id)
        .where(ThingTag.workspace_id == workspace_id, ThingTag.tag_id == tag_id)
        .order_by(ThingTag.thing_id)
    )
    return list(rows.all())


async def delete_tag(
    tag_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    expected_things: int | None = None,
) -> dict:
    """Delete the tag: off every Thing that has it, then gone; the tags under
    it move up to the tag it sat under (or to the top). All of it or nothing.

    Each Thing it is taken off is stamped as changed and gets the History
    entry a bulk edit's tag removal writes (``updated``, ``tags.removed``).
    The tag's row is locked before its Things are read: a save that gives a
    Thing the tag meanwhile either lands first and is read here, or waits and
    then finds no tag: every save that writes a Thing's tags takes the Things'
    tree lock, which this takes first. ``expected_things``: how many Things
    the confirm said have the tag; another number now deletes nothing
    (``tag.things_changed``, with the number now)."""

    workspace_id = workspace.workspace_id
    actor = workspace.actor_id
    async with uow_factory() as uow:
        # The Things' tree lock before the tags' one, as an import takes them.
        await tree.lock_tree(db, workspace_id)
        await lock_tag_tree(db, workspace_id)
        tag = await db.scalar(
            select(Tag).where(Tag.workspace_id == workspace_id, Tag.id == tag_id).with_for_update()
        )
        if tag is None:
            raise errors.tag_not_found()
        thing_ids = await _carriers(db, workspace_id, tag_id)
        if expected_things is not None and expected_things != len(thing_ids):
            raise errors.tag_things_changed(len(thing_ids))
        now = utc_now()
        await db.execute(
            delete(ThingTag).where(
                ThingTag.workspace_id == workspace_id, ThingTag.tag_id == tag_id
            ),
            execution_options={"synchronize_session": False},
        )
        payload = {
            "fields": ["tags"],
            "changes": {},
            "tags": {"added": [], "removed": [tag.name]},
        }
        for start in range(0, len(thing_ids), 1000):
            chunk = thing_ids[start : start + 1000]
            await db.execute(
                update(Thing)
                .where(Thing.workspace_id == workspace_id, Thing.id.in_(chunk))
                .values(updated_at=now, updated_by_id=actor)
                .execution_options(synchronize_session=False)
            )
            await db.execute(
                insert(ThingEvent.__table__),
                [
                    {
                        "id": uuid7(),
                        "workspace_id": workspace_id,
                        "thing_id": thing_id,
                        "event_type": "updated",
                        "payload": payload,
                        "save_id": uuid7(),
                        "created_by_id": actor,
                        "updated_by_id": actor,
                        "created_at": now,
                    }
                    for thing_id in chunk
                ],
            )
        moved = await db.execute(
            update(Tag)
            .where(Tag.workspace_id == workspace_id, Tag.parent_id == tag_id)
            .values(parent_id=tag.parent_id)
            .execution_options(synchronize_session=False)
        )
        await db.delete(tag)
        await db.flush()
        await uow.commit()
        return {"things_count": len(thing_ids), "moved_up": moved.rowcount or 0}


# -- imports --------------------------------------------------------------------


async def fill_tag_tree(db: AsyncSession, workspace_id: UUID, specs: Sequence[TagSpec]) -> int:
    """Give the workspace's tags what an export says of them where they have
    nothing yet: a tag already under another, or with an icon or a colour,
    keeps it. Tags an export names that are not here are made (a tag only
    other tags sit under); how many is the answer. A placement that would
    close a cycle or go too deep is left out: the tag stays where it is.
    The caller commits."""

    if not specs:
        return 0
    await lock_tag_tree(db, workspace_id)
    parents = await _tree(db, workspace_id)
    by_key = {
        tag.name_key: tag
        for tag in (await db.scalars(select(Tag).where(Tag.workspace_id == workspace_id))).all()
    }
    created = 0
    for spec in specs:
        if name_key(spec.name) not in by_key:
            (tag_id,) = await tag_ids_for(db, workspace_id, [spec.name])
            tag = await db.get(Tag, tag_id)
            by_key[tag.name_key] = tag
            parents[tag.id] = tag.parent_id
            created += 1
    for spec in specs:
        tag = by_key[name_key(spec.name)]
        if tag.icon is None and spec.icon is not None:
            tag.icon = spec.icon
        if tag.color is None and spec.color is not None:
            tag.color = spec.color
        parent = by_key.get(name_key(spec.parent)) if spec.parent else None
        if (
            tag.parent_id is None
            and parent is not None
            and placement_problem(parents, tag.id, parent.id) is None
        ):
            tag.parent_id = parent.id
            parents[tag.id] = parent.id
    await db.flush()
    return created


async def specs_of(
    db: AsyncSession, workspace_id: UUID, names: Iterable[str] | None
) -> list[TagSpec]:
    """What an export says of the tags ``names`` and every tag above one (of
    every tag of the workspace without them), parents first."""

    rows = (
        await db.execute(
            select(Tag.id, Tag.name, Tag.parent_id, Tag.icon, Tag.color).where(
                Tag.workspace_id == workspace_id
            )
        )
    ).all()
    name_of = {row.id: row.name for row in rows}
    specs = [
        TagSpec(name=row.name, parent=name_of.get(row.parent_id), icon=row.icon, color=row.color)
        for row in rows
    ]
    return with_ancestors([spec.name for spec in specs] if names is None else names, specs)


def with_ancestors(names: Iterable[str], specs: Sequence[TagSpec]) -> list[TagSpec]:
    """The specs of ``names`` and of every tag above one of them, parents
    first: what an import gives the workspace of an export's tags."""

    by_key = {name_key(spec.name): spec for spec in specs}

    def chain(key: str) -> list[str]:
        # ``key`` and the keys above it, nearest first; a cycle ends it.
        out: list[str] = []
        while key in by_key and key not in out:
            out.append(key)
            parent = by_key[key].parent
            key = name_key(parent) if parent else ""
        return out

    wanted: dict[str, int] = {}
    for name in names:
        for key in chain(name_key(name)):
            wanted.setdefault(key, len(chain(key)))
    return [by_key[key] for key in sorted(wanted, key=lambda key: (wanted[key], key))]
