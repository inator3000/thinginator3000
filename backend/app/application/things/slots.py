"""Slots of a Thing's classes: putting a Thing in one, a Thing's own limits
for one, and taking Things out of slots whose fields change or go.

Slot changes write the Thing's history in the same transaction and take the
workspace's tree lock first, so two Things racing for the last free place in
a slot cannot both get it (PostgreSQL; see ``tree.lock_tree``).
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.batches import batches
from app.application.classes import state
from app.application.things import presenters, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.contracts.things import SlotOverrideIn, ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import ClassField, Thing, ThingClass, ThingSlotOverride, utc_now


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
    parent: Thing,
    before: tuple[ThingClass, ClassField] | None,
    after: tuple[ThingClass, ClassField] | None,
) -> list:
    """History of a Thing leaving one slot of ``parent`` and/or filling another."""

    rows = [
        event(
            workspace_id,
            child.id,
            "slot_changed",
            {
                "from": presenters.slot_ref(*before, parent) if before else None,
                "to": presenters.slot_ref(*after, parent) if after else None,
            },
        )
    ]
    if before is not None:
        rows.append(
            event(
                workspace_id,
                parent.id,
                "slot_cleared",
                {"field": presenters.field_ref(*before), "child": presenters.ref(child)},
            )
        )
    if after is not None:
        rows.append(
            event(
                workspace_id,
                parent.id,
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
            # In a slot or going into one: it has a parent (``check_room``).
            parent = await db.get(Thing, thing.parent_id)
            db.add_all(slot_events(workspace_id, thing, parent, before, after))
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
    parents = {
        parent.id: parent
        for batch in batches({child.parent_id for child in children})
        for parent in (
            await db.execute(
                select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(batch))
            )
        ).scalars()
    }
    for child in children:
        cls, item = by_id[child.slot_field_id]
        db.add(
            event(
                workspace_id,
                child.id,
                "slot_changed",
                {
                    "from": presenters.slot_ref(cls, item, parents.get(child.parent_id)),
                    "to": None,
                    "reason": reason,
                },
            )
        )
        child.slot_field_id = None
    await db.flush()
    return len(children)
