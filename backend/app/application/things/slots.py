"""A Thing's classes: applying and removing them, field values, slots and their overrides.

Every change writes the Thing's history in the same transaction. Slot
changes take the workspace's tree lock first, so two Things racing for the
last free place in a slot cannot both get it (PostgreSQL; see
``tree.lock_tree``).
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import Select, and_, delete, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes import state
from app.application.things import presenters, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, like_pattern
from app.contracts.things import FieldValueIn, SlotOverrideIn, ThingOut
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

MAX_NUMBER = Decimal("1e18")
CANDIDATES_PER_GROUP = 50


async def owned_class(db: AsyncSession, workspace_id: UUID, class_id: UUID) -> ThingClass:
    """A custom class of the workspace; a built-in class's row answers like
    one that never existed (it is never applied, edited here or deleted)."""

    cls = await workspace_owned_row_or_error(
        db,
        ThingClass,
        class_id,
        workspace_id,
        error_factory=lambda _detail: errors.class_not_found(),
        detail="Class not found",
        options=(selectinload(ThingClass.fields),),
    )
    if cls.builtin_key is not None:
        raise errors.class_not_found()
    return cls


async def _reloaded(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> ThingOut:
    thing = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(Thing.id == thing_id, Thing.workspace_id == workspace_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return ThingOut.model_validate(await presenters.detail(db, workspace_id, thing))


# --- classes on a Thing -------------------------------------------------------


async def link_class(db: AsyncSession, workspace_id: UUID, thing: Thing, cls: ThingClass) -> bool:
    """Apply ``cls`` after the Thing's other classes; False if it already carries it."""

    applied = (
        await db.execute(
            select(ThingClassLink.class_id, ThingClassLink.position).where(
                ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id == thing.id
            )
        )
    ).all()
    if any(class_id == cls.id for class_id, _position in applied):
        return False
    position = max((position for _class_id, position in applied), default=-1) + 1
    db.add(
        ThingClassLink(
            workspace_id=workspace_id, thing_id=thing.id, class_id=cls.id, position=position
        )
    )
    db.add(event(workspace_id, thing.id, "class_applied", {"class": presenters.class_ref(cls)}))
    await db.flush()
    return True


async def unlink_class(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, cls: ThingClass, reason: str | None
) -> None:
    """Remove ``cls`` from a Thing: its children leave the class's slots (they
    stay inside), its values and slot overrides of the class's fields go."""

    field_ids = [item.id for item in cls.fields]
    fields_by_id = {item.id: item for item in cls.fields}
    cleared = list(
        (
            await db.execute(
                select(Thing).where(
                    Thing.workspace_id == workspace_id,
                    Thing.parent_id == thing_id,
                    Thing.slot_field_id.in_(field_ids),
                )
            )
        ).scalars()
    )
    for child in cleared:
        db.add(
            event(
                workspace_id,
                child.id,
                "slot_changed",
                {
                    "from": presenters.field_ref(cls, fields_by_id[child.slot_field_id]),
                    "to": None,
                    "reason": "class_removed",
                },
            )
        )
        child.slot_field_id = None
    await db.flush()
    dropped = (
        await db.execute(
            delete(ThingFieldValue).where(
                ThingFieldValue.workspace_id == workspace_id,
                ThingFieldValue.thing_id == thing_id,
                ThingFieldValue.field_id.in_(field_ids),
            )
        )
    ).rowcount
    await db.execute(
        delete(ThingSlotOverride).where(
            ThingSlotOverride.workspace_id == workspace_id,
            ThingSlotOverride.thing_id == thing_id,
            ThingSlotOverride.field_id.in_(field_ids),
        )
    )
    await db.execute(
        delete(ThingClassLink).where(
            ThingClassLink.workspace_id == workspace_id,
            ThingClassLink.thing_id == thing_id,
            ThingClassLink.class_id == cls.id,
        )
    )
    payload = {
        "class": presenters.class_ref(cls),
        "dropped_values": dropped,
        "cleared_slots": len(cleared),
    }
    if reason:
        payload["reason"] = reason
    db.add(event(workspace_id, thing_id, "class_removed", payload))
    await db.flush()


async def change_classes(
    db: AsyncSession, workspace_id: UUID, thing: Thing, remove: list[UUID], add: list[UUID]
) -> bool:
    """Remove the classes of ``remove`` the Thing carries, then apply those of
    ``add`` it does not, after the others in the order given; a class of
    another workspace is 404 either way. False if nothing changed."""

    removing = [await owned_class(db, workspace_id, class_id) for class_id in remove]
    adding = [await owned_class(db, workspace_id, class_id) for class_id in add]
    applied = (await state.class_ids_of(db, workspace_id, [thing.id]))[thing.id]
    changed = False
    for cls in removing:
        if cls.id in applied:
            await unlink_class(db, workspace_id, thing.id, cls, None)
            changed = True
    for cls in adding:
        changed = await link_class(db, workspace_id, thing, cls) or changed
    return changed


async def apply_class(
    thing_id: UUID,
    class_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # Class edits and deletes check the Things that carry the class under this lock.
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        cls = await owned_class(db, workspace_id, class_id)
        if await link_class(db, workspace_id, thing, cls):
            thing.updated_at = utc_now()
            await db.flush()
        result = await _reloaded(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def remove_class(
    thing_id: UUID,
    class_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        cls = await owned_class(db, workspace_id, class_id)
        applied = await state.class_ids_of(db, workspace_id, [thing.id])
        if cls.id not in applied[thing.id]:
            raise errors.class_not_applied()
        await unlink_class(db, workspace_id, thing.id, cls, None)
        thing.updated_at = utc_now()
        await db.flush()
        result = await _reloaded(db, workspace_id, thing.id)
        await uow.commit()
        return result


# --- field values ---------------------------------------------------------------


def _parse_number(item: ClassField, text: str) -> Decimal:
    try:
        # Rounded before the range check: rounding can carry into the 19th
        # whole digit. Past the context's 28 digits quantize itself refuses.
        number = Decimal(text.strip().replace(",", ".")).quantize(Decimal("0.000001"))
    except InvalidOperation:
        raise errors.invalid_number(item.name) from None
    if not number.is_finite() or abs(number) >= MAX_NUMBER:
        raise errors.invalid_number(item.name)
    return number


async def write_values(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    classes: state.ThingClasses,
    values: list[FieldValueIn],
) -> list[dict]:
    """Store ``values`` and return what changed, for the history."""

    changes = []
    for entry in values:
        found = classes.field(entry.field_id)
        if found is None or found[1].field_type == "item":
            raise errors.field_not_applicable()
        cls, item = found
        old = classes.value_text(item)
        text = entry.value.strip() if entry.value is not None else None
        number = None
        if text is not None and item.field_type == "number":
            number = _parse_number(item, text)
            text = state.number_text(number)
        if text == old:
            continue
        current = classes.values.get(item.id)
        if text is None:
            await db.delete(current)
            classes.values.pop(item.id)
        elif current is None:
            current = ThingFieldValue(
                workspace_id=workspace_id, thing_id=thing_id, field_id=item.id
            )
            db.add(current)
            classes.values[item.id] = current
        if text is not None:
            current.text_value = text if item.field_type == "text" else None
            current.number_value = number
        changes.append(
            {"class": presenters.class_ref(cls), "field": item.name, "from": old, "to": text}
        )
    await db.flush()
    return changes


async def set_values(
    thing_id: UUID,
    values: list[FieldValueIn],
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # A class edit may change a field's type: it counts values under this lock.
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
        changes = await write_values(db, workspace_id, thing.id, classes, values)
        if changes:
            db.add(event(workspace_id, thing.id, "fields_changed", {"changes": changes}))
            thing.updated_at = utc_now()
            await db.flush()
        result = await _reloaded(db, workspace_id, thing.id)
        await uow.commit()
        return result


# --- slots ------------------------------------------------------------------------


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
        result = await _reloaded(db, workspace_id, thing.id)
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
        result = await _reloaded(db, workspace_id, thing.id)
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
        pattern = like_pattern(q.strip())
        base = base.where(
            or_(
                *(
                    column.ilike(pattern, escape="\\")
                    for column in (Thing.name, Thing.manufacturer, Thing.model)
                )
            )
        )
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
