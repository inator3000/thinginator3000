"""Slots of a Thing's classes: putting a Thing in one, a Thing's own limits
for one, the Things that could fill one, and how a class's fields are used.

Slot changes write the Thing's history in the same transaction and take the
workspace's tree lock first, so two Things racing for the last free place in
a slot cannot both get it (PostgreSQL; see ``tree.lock_tree``).
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes import state
from app.application.things import presenters, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing, text_matches
from app.contracts.things import SlotOverrideIn, ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ClassField,
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingSlotOverride,
    utc_now,
)

CANDIDATES_PER_GROUP = 50


async def slot_field(
    db: AsyncSession, workspace_id: UUID, parent_id: UUID | None, field_id: UUID
) -> tuple[ThingClass, ClassField, state.ThingClasses]:
    """The item field ``field_id`` of a class ``parent_id`` carries, or 422."""

    if parent_id is None:
        raise errors.slot_not_in_class()
    classes = (await state.load(db, workspace_id, [parent_id]))[parent_id]
    found = classes.field(field_id)
    if found is None or found[1].field_type != "item":
        raise errors.slot_not_in_class()
    return found[0], found[1], classes


async def check_room(
    db: AsyncSession, workspace_id: UUID, parent_id: UUID, field_id: UUID, joining: Thing | None
) -> tuple[ThingClass, ClassField]:
    """The slot can take one more Thing (``joining``, unless it is in it already), or 409."""

    cls, item, classes = await slot_field(db, workspace_id, parent_id, field_id)
    _low, high = classes.limits(item)
    already_in = (
        joining is not None and joining.parent_id == parent_id and joining.slot_field_id == item.id
    )
    if high is not None and not already_in and classes.slot_counts.get(item.id, 0) >= high:
        raise errors.slot_full(high)
    return cls, item


def slot_events(
    workspace_id: UUID,
    child: Thing,
    parent_id: UUID | None,
    before: tuple[ThingClass, ClassField] | None,
    after: tuple[ThingClass, ClassField] | None,
    old_parent_id: UUID | None = None,
) -> list:
    """History of a Thing leaving one slot and/or filling another."""

    rows = [
        event(
            workspace_id,
            child.id,
            "slot_changed",
            {
                "from": presenters.field_ref(*before) if before else None,
                "to": presenters.field_ref(*after) if after else None,
            },
        )
    ]
    if before is not None:
        rows.append(
            event(
                workspace_id,
                old_parent_id or parent_id,
                "slot_cleared",
                {"field": presenters.field_ref(*before), "child": presenters.ref(child)},
            )
        )
    if after is not None:
        rows.append(
            event(
                workspace_id,
                parent_id,
                "slot_filled",
                {"field": presenters.field_ref(*after), "child": presenters.ref(child)},
            )
        )
    return rows


async def current_slot(
    db: AsyncSession, workspace_id: UUID, thing: Thing
) -> tuple[ThingClass, ClassField] | None:
    if thing.slot_field_id is None:
        return None
    item = await db.get(ClassField, thing.slot_field_id)
    return await db.get(ThingClass, item.class_id), item


async def set_slot(
    thing_id: UUID,
    slot_field_id: UUID | None,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        if slot_field_id != thing.slot_field_id:
            before = await current_slot(db, workspace_id, thing)
            after = None
            if slot_field_id is not None:
                after = await check_room(db, workspace_id, thing.parent_id, slot_field_id, thing)
            thing.slot_field_id = slot_field_id
            db.add_all(slot_events(workspace_id, thing, thing.parent_id, before, after))
            thing.updated_at = utc_now()
            await db.flush()
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


def _limits(min_count: int, max_count: int | None) -> dict:
    return {"min": min_count, "max": max_count}


async def set_override(
    thing_id: UUID,
    field_id: UUID,
    payload: SlotOverrideIn | None,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    """This Thing's own min/max for one slot; ``None`` goes back to the class's."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        cls, item, classes = await slot_field(db, workspace_id, thing.id, field_id)
        current = classes.overrides.get(item.id)
        before = _limits(current.min_count, current.max_count) if current else None
        after = _limits(payload.min, payload.max) if payload else None
        new_max = payload.max if payload else item.max_count
        count = classes.slot_counts.get(item.id, 0)
        if new_max is not None and count > new_max:
            raise errors.slot_max_below_count(item.name, new_max, count)
        if before != after:
            if payload is None:
                await db.delete(current)
            else:
                if current is None:
                    current = ThingSlotOverride(
                        workspace_id=workspace_id, thing_id=thing.id, field_id=item.id
                    )
                    db.add(current)
                current.min_count = payload.min
                current.max_count = payload.max
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "slots_overridden",
                    {
                        "field": presenters.field_ref(cls, item),
                        "class_limits": _limits(item.min_count, item.max_count),
                        "from": before,
                        "to": after,
                    },
                )
            )
            thing.updated_at = utc_now()
            await db.flush()
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def candidates(
    thing_id: UUID,
    field_id: UUID,
    q: str | None,
    workspace: OperationContext,
    db: AsyncSession,
) -> dict:
    """Things that could fill a slot: those of the accepted class first, then
    the rest. The Thing itself, the Things it sits in, and those already in
    this slot are left out."""

    workspace_id = workspace.workspace_id
    thing = await get_owned_thing(db, workspace_id, thing_id)
    _cls, item, _classes = await slot_field(db, workspace_id, thing.id, field_id)
    excluded = {thing.id, *await tree.ancestor_ids(db, workspace_id, thing.id)}
    base: Select = select(Thing).where(
        Thing.workspace_id == workspace_id,
        Thing.id.not_in(excluded),
        or_(
            Thing.parent_id.is_(None),
            Thing.parent_id != thing.id,
            Thing.slot_field_id.is_(None),
            Thing.slot_field_id != item.id,
        ),
    )
    if q and q.strip():
        base = base.where(or_(*text_matches(q, Thing.manufacturer, Thing.model)))
    of_class = select(ThingClassLink.thing_id).where(
        ThingClassLink.workspace_id == workspace_id,
        ThingClassLink.class_id == item.accepts_class_id,
    )

    async def rows(statement: Select) -> list[Thing]:
        return list(
            (
                await db.execute(
                    statement.options(selectinload(Thing.tags))
                    .order_by(Thing.name_key, Thing.id)
                    .limit(CANDIDATES_PER_GROUP)
                )
            ).scalars()
        )

    accepted: list[Thing] = []
    if item.accepts_class_id is not None:
        accepted = await rows(base.where(Thing.id.in_(of_class)))
        others = await rows(base.where(Thing.id.not_in(of_class)))
    else:
        others = await rows(base)
    summaries = {
        summary["id"]: summary
        for summary in await presenters.summaries(db, workspace_id, accepted + others)
    }

    def out(candidate: Thing) -> dict:
        stays = candidate.parent_id == thing.id and candidate.slot_field_id is None
        return {
            "thing": summaries[candidate.id],
            "will_move": candidate.parent_id is not None and not stays,
        }

    accepts = (
        presenters.class_ref(await db.get(ThingClass, item.accepts_class_id))
        if item.accepts_class_id is not None
        else None
    )
    return {
        "accepts_class": accepts,
        "accepted": [out(candidate) for candidate in accepted],
        "others": [out(candidate) for candidate in others],
    }


async def clear_slots_of_fields(
    db: AsyncSession, workspace_id: UUID, fields: list[tuple[ThingClass, ClassField]], reason: str
) -> int:
    """Take every Thing out of the slots ``fields`` (they stay inside); returns how many."""

    by_id = {item.id: (cls, item) for cls, item in fields}
    if not by_id:
        return 0
    children = list(
        (
            await db.execute(
                select(Thing).where(
                    Thing.workspace_id == workspace_id, Thing.slot_field_id.in_(list(by_id))
                )
            )
        ).scalars()
    )
    for child in children:
        cls, item = by_id[child.slot_field_id]
        db.add(
            event(
                workspace_id,
                child.id,
                "slot_changed",
                {"from": presenters.field_ref(cls, item), "to": None, "reason": reason},
            )
        )
        child.slot_field_id = None
    await db.flush()
    return len(children)


async def fullest_slots(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> dict[UUID, int]:
    """For each item field, the most Things one parent holds in it, among the
    parents that keep the class's limits (an override has its own max)."""

    if not field_ids:
        return {}
    own_limits = select(ThingSlotOverride.thing_id).where(
        ThingSlotOverride.workspace_id == workspace_id,
        ThingSlotOverride.field_id == Thing.slot_field_id,
    )
    per_parent = (
        select(Thing.slot_field_id.label("field_id"), func.count().label("count"))
        .where(
            Thing.workspace_id == workspace_id,
            Thing.slot_field_id.in_(field_ids),
            Thing.parent_id.not_in(own_limits),
        )
        .group_by(Thing.slot_field_id, Thing.parent_id)
        .subquery()
    )
    rows = await db.execute(
        select(per_parent.c.field_id, func.max(per_parent.c.count)).group_by(per_parent.c.field_id)
    )
    return dict(rows.all())


async def field_usage(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> dict[UUID, tuple[int, int]]:
    """``(values_count, slotted_count)`` of each field."""

    usage = dict.fromkeys(field_ids, (0, 0))
    if not field_ids:
        return usage
    values = dict(
        (
            await db.execute(
                select(ThingFieldValue.field_id, func.count())
                .where(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.field_id.in_(field_ids),
                )
                .group_by(ThingFieldValue.field_id)
            )
        ).all()
    )
    slotted = dict(
        (
            await db.execute(
                select(Thing.slot_field_id, func.count())
                .where(Thing.workspace_id == workspace_id, Thing.slot_field_id.in_(field_ids))
                .group_by(Thing.slot_field_id)
            )
        ).all()
    )
    return {field_id: (values.get(field_id, 0), slotted.get(field_id, 0)) for field_id in field_ids}


async def things_with_values(
    db: AsyncSession, workspace_id: UUID, field_ids: list[UUID]
) -> list[tuple[UUID, UUID]]:
    """``(thing_id, field_id)`` of every value stored in ``field_ids``."""

    if not field_ids:
        return []
    return [
        tuple(row)
        for row in await db.execute(
            select(ThingFieldValue.thing_id, ThingFieldValue.field_id).where(
                and_(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.field_id.in_(field_ids),
                )
            )
        )
    ]
