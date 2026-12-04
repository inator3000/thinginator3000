"""One change over a set of Things, as a few statements whatever its size.

An action over every Thing a search finds (``bulk_search``) is all or
nothing: one transaction, under the workspace's tree lock. A loop of the
single routes' commands there sends a dozen statements per Thing and holds
the lock for minutes over thousands of Things, while every other change to
the workspace's tree waits. So each change here reads the set's rows once,
writes them with one UPDATE / DELETE / INSERT, and writes the History rows
(``ThingEvent``) with one INSERT, as the single route would have written them
Thing by Thing: the statements sent do not grow with the set.

The rules are the single routes', applied to the set as it is before the
change, not one Thing after another: the result never depends on an order.
A Thing one of them refuses is found before anything is written and named
(the first by name); the caller fails the whole action with it.

Callers hold the tree lock and run inside one unit of work. ``ids`` are the
ids of Things of ``workspace``, resolved once by the caller (a set at most
``contracts.bulk.BULK_SEARCH_MAX`` long, far below the driver's 32,767
parameters per statement). Rows are read ``FOR UPDATE`` (PostgreSQL) before
they are written, as the single routes lock the Thing they change.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import ApplicationError
from sqlalchemy import delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.files.cleanup import file_ids_of
from app.application.things import archive, presenters, tree
from app.contracts.things import ChildrenPolicy
from db.models import ClassField, Thing, ThingClass, ThingClassLink, ThingEvent, utc_now


@dataclass(frozen=True, slots=True)
class Refused:
    """The Thing a single route would refuse, and that route's error."""

    name: str
    error: ApplicationError


@dataclass(frozen=True, slots=True)
class Changed:
    """How many of the set changed (``done``) and needed nothing (``unchanged``);
    ``removed_files``: files of the Things deleted, for after the commit."""

    done: int
    unchanged: int
    removed_files: tuple[UUID, ...] = ()


# One History row: the Thing, its type, its payload.
Entry = tuple[UUID, str, dict]


async def add_events(
    db: AsyncSession, workspace: OperationContext, entries: Sequence[Entry]
) -> None:
    """The History rows of a change, one INSERT. Stamped as the unit of work
    stamps a row it adds (creator and updater: the request's actor)."""

    if not entries:
        return
    actor = workspace.actor_id
    await db.execute(
        insert(ThingEvent),
        [
            {
                "workspace_id": workspace.workspace_id,
                "thing_id": thing_id,
                "event_type": kind,
                "payload": presenters.json_value(payload),
                "created_by_id": actor,
                "updated_by_id": actor,
            }
            for thing_id, kind, payload in entries
        ],
    )


async def touch(
    db: AsyncSession, workspace: OperationContext, ids: Iterable[UUID], **values: Any
) -> None:
    """Set ``values`` on the Things ``ids``, one UPDATE; ``updated_at`` and
    the updater as the unit of work stamps a changed row."""

    ids = list(ids)
    if not ids:
        return
    await db.execute(
        update(Thing)
        .where(Thing.workspace_id == workspace.workspace_id, Thing.id.in_(ids))
        .values(**values, updated_at=utc_now(), updated_by_id=workspace.actor_id),
        execution_options={"synchronize_session": False},
    )


async def _rows(db: AsyncSession, workspace_id: UUID, ids: Sequence[UUID], *columns):
    """The set's ``columns`` by id, each row locked."""

    rows = await db.execute(
        select(Thing.id, *columns)
        .where(Thing.workspace_id == workspace_id, Thing.id.in_(ids))
        .with_for_update(of=Thing)
    )
    return {row[0]: row for row in rows}


async def _refs(db: AsyncSession, workspace_id: UUID, ids: Iterable[UUID]) -> dict[UUID, dict]:
    """``presenters.ref`` of each Thing of ``ids``, one SELECT."""

    ids = {thing_id for thing_id in ids if thing_id is not None}
    if not ids:
        return {}
    rows = await db.execute(
        select(Thing.id, Thing.name, Thing.status).where(
            Thing.workspace_id == workspace_id, Thing.id.in_(ids)
        )
    )
    return {row.id: {"id": row.id, "name": row.name, "status": row.status} for row in rows}


async def _slots(
    db: AsyncSession, workspace_id: UUID, field_ids: Iterable[UUID]
) -> dict[UUID, tuple[ThingClass, ClassField]]:
    """Each slot's class and field (``slots.current_slot``), one SELECT."""

    field_ids = {field_id for field_id in field_ids if field_id is not None}
    if not field_ids:
        return {}
    rows = await db.execute(
        select(ClassField, ThingClass)
        .join(ThingClass, ThingClass.id == ClassField.class_id)
        .where(ClassField.workspace_id == workspace_id, ClassField.id.in_(field_ids))
    )
    return {item.id: (cls, item) for item, cls in rows}


def _first(refusals: Iterable[Refused]) -> Refused | None:
    return min(refusals, key=lambda refused: refused.name, default=None)


async def held(
    db: AsyncSession,
    workspace_id: UUID,
    ids: Sequence[UUID],
    status: str,
    left_out: Iterable[UUID] = (),
    *,
    lock: bool = True,
) -> dict[UUID, tuple[str, UUID]]:
    """Every Thing the set holds, at any depth and not one of it, that is not
    ``status`` yet: its status and the nearest Thing of the set that holds
    it. A Thing ``left_out`` (let go out of a search) stays as it is, and so
    does what it holds. Read ``FOR UPDATE`` for a change, under the tree
    lock; ``lock=False`` for a count that only asks (it waits for no row)."""

    walk = tree.descendants_cte(workspace_id, ids)
    statement = select(Thing.id, Thing.parent_id, Thing.status).where(
        Thing.workspace_id == workspace_id,
        Thing.id.in_(select(walk.c.id)),
        Thing.id.not_in(ids),
    )
    if lock:
        statement = statement.with_for_update(of=Thing)
    rows = list(await db.execute(statement))
    found = set(ids)
    let_go = set(left_out)
    parent_of = {row.id: row.parent_id for row in rows}

    def holder(thing_id: UUID) -> UUID | None:
        """The nearest of the set above it; None past a Thing let go."""

        at = thing_id
        while at not in found:
            if at in let_go:
                return None
            at = parent_of[at]
        return at

    marked = {}
    for row in rows:
        if row.status == status:
            continue
        nearest = holder(row.id)
        if nearest is not None:
            marked[row.id] = (row.status, nearest)
    return marked


async def set_status(
    db: AsyncSession,
    workspace: OperationContext,
    ids: Sequence[UUID],
    status: str,
    *,
    inside: bool = False,
    left_out: Iterable[UUID] = (),
) -> Changed:
    """``PATCH /things/{id}`` ``{"status": …}`` for each: a Thing of another
    status changes and records ``status_changed``; one of it already is left
    as it is (and counted done, as the single route answers it).

    ``inside`` (``status_inside``): what they hold takes the status too
    (``held``), recording the nearest of them that holds it as its
    ``container``."""

    workspace_id = workspace.workspace_id
    rows = await _rows(db, workspace_id, ids, Thing.status)
    changing = {thing_id: row.status for thing_id, row in rows.items() if row.status != status}
    entries: list[Entry] = [
        (thing_id, "status_changed", {"from": old, "to": status})
        for thing_id, old in changing.items()
    ]
    if inside:
        marking = await held(db, workspace_id, ids, status, left_out)
        refs = await _refs(db, workspace_id, {holder for _old, holder in marking.values()})
        for thing_id, (old, holder) in marking.items():
            # Its container takes the status in this save too: named as it is
            # after it, as the single route names it.
            container = {**refs[holder], "status": status}
            entries.append(
                (thing_id, "status_changed", {"from": old, "to": status, "container": container})
            )
            changing[thing_id] = old
    await touch(db, workspace, changing, status=status)
    await add_events(db, workspace, entries)
    return Changed(done=len(rows), unchanged=0)


async def apply_class(
    db: AsyncSession, workspace: OperationContext, ids: Sequence[UUID], cls: ThingClass
) -> Changed:
    """``POST /things/{id}/classes`` for each: the class after the Thing's
    other classes and ``class_applied``; one carrying it already is unchanged.
    ``cls`` is the workspace's (``class_links.owned_class``)."""

    workspace_id = workspace.workspace_id
    await _rows(db, workspace_id, ids)
    links = await db.execute(
        select(
            ThingClassLink.thing_id,
            func.max(ThingClassLink.position),
            func.count().filter(ThingClassLink.class_id == cls.id),
        )
        .where(ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id.in_(ids))
        .group_by(ThingClassLink.thing_id)
    )
    last = {thing_id: (position, carries) for thing_id, position, carries in links}
    applying = [thing_id for thing_id in ids if not last.get(thing_id, (None, 0))[1]]
    if applying:
        await db.execute(
            insert(ThingClassLink),
            [
                {
                    "workspace_id": workspace_id,
                    "thing_id": thing_id,
                    "class_id": cls.id,
                    "position": (last.get(thing_id, (-1, 0))[0] + 1),
                }
                for thing_id in applying
            ],
        )
    await touch(db, workspace, applying)
    ref = presenters.class_ref(cls)
    await add_events(
        db, workspace, [(thing_id, "class_applied", {"class": ref}) for thing_id in applying]
    )
    # What each held in the class's fields before (``archive``), as one applied alone.
    await archive.restore_matching(db, workspace_id, cls, applying, "class_applied")
    # And the classes it extends (``lineage``), as one applied alone.
    from app.application.things import class_links

    await class_links.sync_inherited(db, workspace_id, applying)
    return Changed(done=len(applying), unchanged=len(ids) - len(applying))


async def move(
    db: AsyncSession, workspace: OperationContext, ids: Sequence[UUID], parent: Thing | None
) -> Changed | Refused:
    """``POST /things/{id}/move`` ``{"parent_id": …}`` for each: into
    ``parent`` (the workspace's, ``commands.owned_parent``; None: the top
    level), out of any slot. One already there leaves its slot only.

    Refused (thing.move_cycle) when ``parent`` is one of them or inside one.
    Moving them one by one never changes ``parent``'s ancestors (a Thing
    above it is refused), so they are read once for the whole set."""

    workspace_id = workspace.workspace_id
    rows = await _rows(db, workspace_id, ids, Thing.name, Thing.parent_id, Thing.slot_field_id)
    parent_id = parent.id if parent is not None else None
    if parent is not None:
        above = await tree.ancestor_ids(db, workspace_id, parent.id) | {parent.id}
        refused = _first(
            Refused(row.name, errors.move_cycle()) for row in rows.values() if row.id in above
        )
        if refused is not None:
            return refused

    changing = [row for row in rows.values() if row.parent_id != parent_id or row.slot_field_id]
    refs = await _refs(db, workspace_id, [*(row.parent_id for row in changing), *rows])
    slot_of = await _slots(db, workspace_id, (row.slot_field_id for row in changing))
    to = presenters.ref(parent)
    entries: list[Entry] = []
    for row in changing:
        me = refs[row.id]
        old_slot = slot_of.get(row.slot_field_id)
        if row.parent_id != parent_id:
            moved = {"from": refs.get(row.parent_id), "to": to}
            if old_slot is not None:
                moved["slot"] = {"from": presenters.field_ref(*old_slot), "to": None}
            entries.append((row.id, "moved", moved))
        else:
            # Same parent: it only leaves its slot (``slots.slot_events``).
            entries.append(
                (
                    row.id,
                    "slot_changed",
                    {"from": {**presenters.field_ref(*old_slot), "parent": to}, "to": None},
                )
            )
        if old_slot is not None:
            entries.append(
                (
                    row.parent_id,
                    "slot_cleared",
                    {"field": presenters.field_ref(*old_slot), "child": me},
                )
            )
    await touch(
        db, workspace, (row.id for row in changing), parent_id=parent_id, slot_field_id=None
    )
    await add_events(db, workspace, entries)
    return Changed(done=len(rows), unchanged=0)


async def delete_things(
    db: AsyncSession,
    workspace: OperationContext,
    ids: Sequence[UUID],
    children: ChildrenPolicy | None,
) -> Changed | Refused:
    """``DELETE /things/{id}`` for each, the set as one:

    - no ``children``: refused (thing.has_children) when one of them holds
      anything, another of them too, as the single route refuses it;
    - ``move_to_parent``: a Thing one of them holds that is not deleted
      itself moves up to its nearest holder that stays (``moved``, reason
      ``parent_deleted``), out of its slot;
    - ``delete_subtree``: everything inside them goes too.

    Each records ``deleted`` (how many it held moved up or went with it), and
    a holder that stays records ``child_deleted``. The files of everything
    deleted are answered, to be removed once the transaction is committed."""

    workspace_id = workspace.workspace_id
    rows = await _rows(db, workspace_id, ids, Thing.name, Thing.parent_id)
    found = set(rows)
    held = list(
        await db.execute(
            select(Thing.id, Thing.parent_id, Thing.slot_field_id).where(
                Thing.workspace_id == workspace_id, Thing.parent_id.in_(ids)
            )
        )
    )
    holds: dict[UUID, int] = {}
    for child in held:
        holds[child.parent_id] = holds.get(child.parent_id, 0) + 1
    if children is None:
        refused = _first(
            Refused(rows[holder].name, errors.has_children(count))
            for holder, count in holds.items()
        )
        if refused is not None:
            return refused

    doomed = select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.id.in_(ids))
    below: dict[UUID, int] = {}
    gone_above: set[UUID] = set()
    if children is ChildrenPolicy.DELETE_SUBTREE:
        walk = tree.descendants_cte(workspace_id, ids)
        below = {
            root: count
            for root, count in await db.execute(
                select(walk.c.root_id, func.count()).group_by(walk.c.root_id)
            )
        }
        # A holder of one of them inside another of them goes too.
        holders = {row.parent_id for row in rows.values() if row.parent_id is not None}
        gone_above = set(
            (await db.execute(select(walk.c.id).where(walk.c.id.in_(holders)))).scalars()
        )
        doomed = doomed.union_all(select(walk.c.id))

    def kept_holder(thing_id: UUID | None) -> UUID | None:
        while thing_id in found:
            thing_id = rows[thing_id].parent_id
        return thing_id

    moving = [child for child in held if child.id not in found]
    if children is not ChildrenPolicy.MOVE_TO_PARENT:
        moving = []
    refs = await _refs(
        db,
        workspace_id,
        [
            *found,
            *(row.parent_id for row in rows.values()),
            *(kept_holder(child.parent_id) for child in moving),
        ],
    )
    slot_of = await _slots(db, workspace_id, (child.slot_field_id for child in moving))
    entries: list[Entry] = []
    moved_up: dict[UUID, int] = {}
    for child in moving:
        to = kept_holder(child.parent_id)
        moved = {"from": refs[child.parent_id], "to": refs.get(to), "reason": "parent_deleted"}
        old_slot = slot_of.get(child.slot_field_id)
        if old_slot is not None:
            moved["slot"] = {"from": presenters.field_ref(*old_slot), "to": None}
        entries.append((child.id, "moved", moved))
        moved_up[child.parent_id] = moved_up.get(child.parent_id, 0) + 1
    for thing_id, row in rows.items():
        outcome = {
            "children": children.value if children is not None and holds.get(thing_id) else None,
            "moved_children": moved_up.get(thing_id, 0),
            "deleted_descendants": below.get(thing_id, 0),
        }
        entries.append((thing_id, "deleted", {"name": row.name, **outcome}))
        if row.parent_id is not None and row.parent_id not in found | gone_above:
            entries.append((row.parent_id, "child_deleted", {"child": refs[thing_id], **outcome}))

    if moving:
        # Each to its own holder: one UPDATE by primary key, sent as one batch.
        now = utc_now()
        await db.execute(
            update(Thing),
            [
                {
                    "id": child.id,
                    "parent_id": kept_holder(child.parent_id),
                    "slot_field_id": None,
                    "updated_at": now,
                    "updated_by_id": workspace.actor_id,
                }
                for child in moving
            ],
        )
    # Under the tree lock, which every file upload takes to commit.
    removed = await file_ids_of(db, workspace_id, doomed)
    await add_events(db, workspace, entries)
    # One statement: the parent key is checked once every row is gone.
    await db.execute(
        delete(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(doomed)),
        execution_options={"synchronize_session": False},
    )
    return Changed(done=len(rows), unchanged=0, removed_files=tuple(removed))
