"""Classes on a Thing: applying them and taking them off again.

Removing a class takes the Thing's children out of the class's slots (they
stay inside), archives its values of the class's fields (``archive``) and
drops its slot overrides of them. Applying one brings back the values
archived from it that read as its fields.
Every change writes the Thing's history in the same transaction, under the
workspace's tree lock (see ``tree.lock_tree``).
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes import follow, lineage, state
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


async def link_class(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    cls: ThingClass,
    *,
    via: ThingClass | None = None,
) -> bool:
    """Apply ``cls`` after the Thing's other classes, its fields filled with
    their defaults and sources (``follow.fill_applied``), then the classes it
    extends (``sync_inherited``); False if it already carries it. ``via``:
    carried because ``via`` extends it, an inherited link."""

    return await link_classes(db, workspace_id, thing, [cls], via=via)


async def link_classes(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    classes: list[ThingClass],
    *,
    via: ThingClass | None = None,
) -> bool:
    """``link_things`` for one Thing; False if it carried them all already."""

    return bool(await link_things(db, workspace_id, [thing.id], classes, via=via))


async def link_things(
    db: AsyncSession,
    workspace_id: UUID,
    thing_ids: Sequence[UUID],
    classes: list[ThingClass],
    *,
    via: ThingClass | None = None,
) -> list[UUID]:
    """Apply ``classes`` after each Thing's others, in this order, then fill
    their fields at once (``follow.fill_applied_all``): a field following one
    of another class takes its default whichever class comes first. Then the
    classes they extend (``sync_inherited``), unless they come ``via`` one
    that extends them. The Things that did not carry them all already.

    One Thing or thousands ("Select all"), the same steps and the same
    History; the statements sent do not grow with the Things."""

    linked: dict[UUID, list[ThingClass]] = {}
    for cls in classes:
        for thing_id in await _link(db, workspace_id, thing_ids, cls, via):
            linked.setdefault(thing_id, []).append(cls)
    if not linked:
        return []
    things = list(
        (
            await db.execute(
                select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(list(linked)))
            )
        ).scalars()
    )
    # Their fields' defaults, and what their following fields' sources hold.
    by_classes: dict[tuple[UUID, ...], list[Thing]] = {}
    for thing in things:
        by_classes.setdefault(tuple(cls.id for cls in linked[thing.id]), []).append(thing)
    for alike in by_classes.values():
        fields = [item for cls in linked[alike[0].id] for item in cls.fields]
        filled = await follow.fill_applied_all(db, workspace_id, alike, fields)
        for thing_id, changes in filled.items():
            db.add(
                event(
                    workspace_id,
                    thing_id,
                    "fields_changed",
                    {"changes": changes, "reason": "class_applied"},
                )
            )
    await db.flush()
    if via is None:
        await sync_inherited(db, workspace_id, list(linked))
    return list(linked)


async def _link(
    db: AsyncSession,
    workspace_id: UUID,
    thing_ids: Sequence[UUID],
    cls: ThingClass,
    via: ThingClass | None,
) -> list[UUID]:
    """The links themselves, for the Things that do not carry ``cls``."""

    applied = {
        thing_id: (last, carries)
        for thing_id, last, carries in await db.execute(
            select(
                ThingClassLink.thing_id,
                func.max(ThingClassLink.position),
                func.count().filter(ThingClassLink.class_id == cls.id),
            )
            .where(
                ThingClassLink.workspace_id == workspace_id,
                ThingClassLink.thing_id.in_(list(thing_ids)),
            )
            .group_by(ThingClassLink.thing_id)
        )
    }
    linking = [thing_id for thing_id in thing_ids if not applied.get(thing_id, (-1, 0))[1]]
    payload = {"class": presenters.class_ref(cls)}
    if via is not None:
        payload["via"] = presenters.class_ref(via)
    for thing_id in linking:
        db.add(
            ThingClassLink(
                workspace_id=workspace_id,
                thing_id=thing_id,
                class_id=cls.id,
                position=applied.get(thing_id, (-1, 0))[0] + 1,
                inherited=via is not None,
            )
        )
        db.add(event(workspace_id, thing_id, "class_applied", payload))
    await db.flush()
    # What they held in the class's fields before: back before defaults and
    # sources fill them (``link_things``).
    await archive.restore_matching(db, workspace_id, cls, linking, "class_applied")
    return linking


async def sync_inherited(
    db: AsyncSession,
    workspace_id: UUID,
    thing_ids: list[UUID],
    reason: str | None = None,
) -> None:
    """Make each Thing's inherited links what its own classes extend
    (``lineage``): a class of its own that another of them extends becomes
    inherited (shown once, under that one), an inherited class nothing
    extends any more is taken off (its values archived, ``reason`` in its
    History), one now extended is applied. The caller holds the tree lock."""

    if not thing_ids:
        return
    await db.flush()
    tree = await lineage.parents(db, workspace_id)
    links = (
        await db.execute(
            select(ThingClassLink.thing_id, ThingClassLink.class_id, ThingClassLink.inherited)
            .where(
                ThingClassLink.workspace_id == workspace_id,
                ThingClassLink.thing_id.in_(list(thing_ids)),
            )
            .order_by(ThingClassLink.position)
        )
    ).all()
    by_thing: dict[UUID, list[tuple[UUID, bool]]] = {}
    for thing_id, class_id, inherited in links:
        by_thing.setdefault(thing_id, []).append((class_id, inherited))
    collapsing: dict[UUID, list[UUID]] = {}
    dropping: list[tuple[UUID, UUID]] = []
    # Each Thing's missing classes, root first (a parent's defaults before its
    # child's), each with the class of its own that brings it.
    adding: dict[UUID, list[tuple[UUID, UUID]]] = {}
    for thing_id, carried in by_thing.items():
        own = [class_id for class_id, inherited in carried if not inherited]
        # Each wanted class with the first own class that brings it.
        wanted: dict[UUID, UUID] = {}
        for class_id in own:
            for above in lineage.ancestors(tree, class_id):
                wanted.setdefault(above, class_id)
        for class_id in own:
            if class_id in wanted:
                collapsing.setdefault(class_id, []).append(thing_id)
        has = {class_id for class_id, _inherited in carried}
        dropping += [
            (thing_id, class_id)
            for class_id, inherited in carried
            if inherited and class_id not in wanted
        ]
        missing = [class_id for class_id in wanted if class_id not in has]
        if missing:
            missing.sort(key=lambda one: len(lineage.ancestors(tree, one)))
            adding[thing_id] = [(class_id, wanted[class_id]) for class_id in missing]
    for class_id, ids in collapsing.items():
        await db.execute(
            update(ThingClassLink)
            .where(
                ThingClassLink.workspace_id == workspace_id,
                ThingClassLink.thing_id.in_(ids),
                ThingClassLink.class_id == class_id,
            )
            .values(inherited=True),
            execution_options={"synchronize_session": False},
        )
    if not dropping and not adding:
        return
    classes = await state.classes_by_id(
        db,
        workspace_id,
        {class_id for _thing, class_id in dropping}
        | {class_id for missing in adding.values() for pair in missing for class_id in pair},
    )
    for thing_id, class_id in dropping:
        await unlink_class(db, workspace_id, thing_id, classes[class_id], reason)
    # The first of each Thing's, then the second: its own order, and as many
    # rounds as the longest line of classes, however many Things.
    for step in range(max(map(len, adding.values()), default=0)):
        alike: dict[tuple[UUID, UUID], list[UUID]] = {}
        for thing_id, missing in adding.items():
            if step < len(missing):
                alike.setdefault(missing[step], []).append(thing_id)
        for (class_id, via_id), ids in alike.items():
            await link_things(db, workspace_id, ids, [classes[class_id]], via=classes[via_id])


async def inherited_via(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    cls: ThingClass,
    leaving: Collection[UUID] = (),
) -> ThingClass | None:
    """The Thing's own class that brings ``cls``, when it carries ``cls`` only
    so; one of ``leaving`` (removed with it) brings it no more."""

    classes = (await state.load(db, workspace_id, [thing_id]))[thing_id]
    if cls.id not in classes.inherited:
        return None
    for own in classes.own():
        if own.id not in leaving and cls in classes.lineage(own):
            return own
    return None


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
    # SSD and Storage removed together: Storage goes with SSD, nothing to refuse.
    leaving = {cls.id for cls in removing}
    for cls in removing:
        via = (
            await inherited_via(db, workspace_id, thing.id, cls, leaving)
            if cls.id in applied
            else None
        )
        if via is not None:
            raise errors.class_inherited(cls.name, via.name)
    for cls in removing:
        if cls.id in applied:
            await unlink_class(db, workspace_id, thing.id, cls, None)
            changed = True
    if changed:
        # What the removed classes brought goes with them.
        await sync_inherited(db, workspace_id, [thing.id])
    return await link_classes(db, workspace_id, thing, adding) or changed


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
        via = await inherited_via(db, workspace_id, thing.id, cls)
        if via is not None:
            raise errors.class_inherited(cls.name, via.name)
        await unlink_class(db, workspace_id, thing.id, cls, None)
        await sync_inherited(db, workspace_id, [thing.id])
        thing.updated_at = utc_now()
        await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result
