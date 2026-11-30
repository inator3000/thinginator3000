"""Classes on a Thing: applying them and taking them off again.

Removing a class takes the Thing's children out of the class's slots (they
stay inside), archives its values of the class's fields (``archive``) and
drops its slot overrides of them. Applying one brings back the values
archived from it that read as its fields.
Every change writes the Thing's history in the same transaction, under the
workspace's tree lock (see ``tree.lock_tree``).
"""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes import follow, state
from app.application.things import archive, auto_names, presenters, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.contracts.things import ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingSlotOverride,
    utc_now,
)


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


async def link_class(db: AsyncSession, workspace_id: UUID, thing: Thing, cls: ThingClass) -> bool:
    """Apply ``cls`` after the Thing's other classes, its fields filled with
    their defaults and sources (``follow.fill_applied``); False if it already
    carries it."""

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
    # What it held in the class's fields before: before defaults and sources.
    await archive.restore_matching(db, workspace_id, cls, [thing.id], "class_applied")
    # Its fields' defaults, and what its following fields' sources hold.
    filled = await follow.fill_applied(db, workspace_id, thing, cls.fields)
    if filled:
        db.add(
            event(
                workspace_id,
                thing.id,
                "fields_changed",
                {"changes": filled, "reason": "class_applied"},
            )
        )
        await db.flush()
    return True


async def unlink_class(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    cls: ThingClass,
    reason: str | None,
    *,
    keep_values: bool = True,
) -> None:
    """Remove ``cls`` from a Thing: its children leave the class's slots (they
    stay inside), its values of the class's fields are archived (dropped
    without ``keep_values``) and its slot overrides of them go."""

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
    parent = await db.get(Thing, thing_id) if cleared else None
    for child in cleared:
        db.add(
            event(
                workspace_id,
                child.id,
                "slot_changed",
                {
                    "from": presenters.slot_ref(cls, fields_by_id[child.slot_field_id], parent),
                    "to": None,
                    "reason": "class_removed",
                },
            )
        )
        child.slot_field_id = None
    await db.flush()
    archived = (
        await archive.archive_values(
            db,
            workspace_id,
            cls,
            cls.fields,
            "class_deleted" if reason == "class_deleted" else "class_removed",
            [thing_id],
        )
        if keep_values
        else {}
    ).get(thing_id, [])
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
        # Values gone for good; the archived ones are not.
        "dropped_values": dropped - len(archived),
        "cleared_slots": len(cleared),
    }
    if archived:
        payload["archived_values"] = len(archived)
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
        await _apply(db, workspace_id, thing_id, class_id)
        result = await reloaded_thing(db, workspace_id, thing_id)
        await uow.commit()
        return result


async def apply_class_once(
    thing_id: UUID,
    class_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> bool:
    """``apply_class`` in a transaction of its own, for one Thing of a bulk
    action; False if it carries the class already."""

    async with uow_factory() as uow:
        changed = await _apply(db, workspace.workspace_id, thing_id, class_id)
        await uow.commit()
        return changed


async def _apply(db: AsyncSession, workspace_id: UUID, thing_id: UUID, class_id: UUID) -> bool:
    # Class edits and deletes check the Things that carry the class under this lock.
    await tree.lock_tree(db, workspace_id)
    thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
    cls = await owned_class(db, workspace_id, class_id)
    if not await link_class(db, workspace_id, thing, cls):
        return False
    thing.updated_at = utc_now()
    await auto_names.refresh(db, workspace_id, [thing.id])
    return True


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
        await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result
