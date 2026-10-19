from __future__ import annotations

from uuid import UUID

from inator_backend_kit import workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, insert, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.errors import has_children, move_cycle, parent_not_found
from app.application.things import presenters, tree
from app.application.things.queries import get_owned_thing
from app.contracts.things import (
    ChildrenPolicy,
    ThingDeletedOut,
    ThingIn,
    ThingMoveIn,
    ThingOut,
    ThingPatch,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import Tag, Thing, ThingEvent, ThingTag, name_key, utc_now

DEFAULT_CURRENCY = "EUR"
# Fields whose old and new values an ``updated`` event records; notes only
# say that they changed.
_RECORDED_FIELDS = (
    "name",
    "is_place",
    "quantity",
    "manufacturer",
    "model",
    "serial_number",
    "purchased_at",
    "price",
    "currency",
    "vendor",
    "warranty_until",
)


def _event(workspace_id: UUID, thing_id: UUID, event_type: str, payload: dict) -> ThingEvent:
    return ThingEvent(
        workspace_id=workspace_id,
        thing_id=thing_id,
        event_type=event_type,
        payload=presenters.json_value(payload),
    )


async def _owned_parent(db: AsyncSession, workspace_id: UUID, parent_id: UUID) -> Thing:
    return await workspace_owned_row_or_error(
        db,
        Thing,
        parent_id,
        workspace_id,
        error_factory=lambda _detail: parent_not_found(),
        detail="Parent thing not found",
    )


async def _tag_ids(db: AsyncSession, workspace_id: UUID, names: list[str]) -> list[UUID]:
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


async def _set_tags(db: AsyncSession, workspace_id: UUID, thing_id: UUID, names: list[str]) -> None:
    await db.execute(
        delete(ThingTag).where(ThingTag.workspace_id == workspace_id, ThingTag.thing_id == thing_id)
    )
    tag_ids = await _tag_ids(db, workspace_id, names)
    if tag_ids:
        await db.execute(
            insert(ThingTag),
            [
                {"workspace_id": workspace_id, "thing_id": thing_id, "tag_id": tag_id}
                for tag_id in tag_ids
            ],
        )


async def _reloaded(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> dict:
    thing = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(Thing.id == thing_id, Thing.workspace_id == workspace_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return await presenters.detail(db, workspace_id, thing)


async def create_thing(
    payload: ThingIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        parent = None
        if payload.parent_id is not None:
            await tree.lock_tree(db, workspace_id)
            parent = await _owned_parent(db, workspace_id, payload.parent_id)
        fields = payload.model_dump(exclude={"tags", "parent_id"})
        if fields["price"] is not None and fields["currency"] is None:
            fields["currency"] = DEFAULT_CURRENCY
        thing = Thing(workspace_id=workspace_id, parent_id=payload.parent_id, **fields)
        db.add(thing)
        await db.flush()
        await _set_tags(db, workspace_id, thing.id, payload.tags)
        db.add(
            _event(
                workspace_id,
                thing.id,
                "created",
                {
                    "name": thing.name,
                    "status": thing.status,
                    "parent": presenters.ref(parent),
                    "tags": payload.tags,
                },
            )
        )
        await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = ThingOut.model_validate(await _reloaded(db, workspace_id, thing.id))
        await uow.commit()
        return result


async def update_thing(
    thing_id: UUID,
    payload: ThingPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        patch = payload.model_dump(exclude_unset=True)
        tags = patch.pop("tags", None)
        status = patch.pop("status", None)
        # A priced Thing always has a currency, whichever of the two the patch names.
        if (
            patch.get("price", thing.price) is not None
            and patch.get("currency", thing.currency) is None
        ):
            patch["currency"] = DEFAULT_CURRENCY

        changes = {}
        notes_changed = False
        for field, value in patch.items():
            old = getattr(thing, field)
            if old == value:
                continue
            if field == "notes":
                notes_changed = True
            else:
                changes[field] = {"from": old, "to": value}
            setattr(thing, field, value)

        tag_change = None
        if tags is not None:
            old_tags = [tag.name for tag in thing.tags]
            old_keys = {name_key(name) for name in old_tags}
            new_keys = {name_key(name) for name in tags}
            if old_keys != new_keys:
                tag_change = {
                    "added": [name for name in tags if name_key(name) not in old_keys],
                    "removed": [name for name in old_tags if name_key(name) not in new_keys],
                }
            await _set_tags(db, workspace_id, thing.id, tags)

        status_change = None
        if status is not None and status != thing.status:
            status_change = {"from": thing.status, "to": status}
            thing.status = status

        if changes or notes_changed or tag_change:
            fields = [
                *changes,
                *(["notes"] if notes_changed else []),
                *(["tags"] if tag_change else []),
            ]
            payload_out: dict = {"fields": fields, "changes": changes}
            if tag_change:
                payload_out["tags"] = tag_change
            db.add(_event(workspace_id, thing.id, "updated", payload_out))
        if status_change:
            db.add(_event(workspace_id, thing.id, "status_changed", status_change))
        if changes or notes_changed or tag_change or status_change:
            # Set here: a change of tags alone touches no column of the Thing.
            thing.updated_at = utc_now()
        await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = ThingOut.model_validate(await _reloaded(db, workspace_id, thing.id))
        await uow.commit()
        return result


async def move_thing(
    thing_id: UUID,
    payload: ThingMoveIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        new_parent = None
        if payload.parent_id is not None:
            new_parent = await _owned_parent(db, workspace_id, payload.parent_id)
            if new_parent.id == thing.id or thing.id in await tree.ancestor_ids(
                db, workspace_id, new_parent.id
            ):
                raise move_cycle()
        if thing.parent_id != payload.parent_id:
            old_parent = (
                await db.get(Thing, thing.parent_id) if thing.parent_id is not None else None
            )
            thing.parent_id = payload.parent_id
            db.add(
                _event(
                    workspace_id,
                    thing.id,
                    "moved",
                    {"from": presenters.ref(old_parent), "to": presenters.ref(new_parent)},
                )
            )
            await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = ThingOut.model_validate(await _reloaded(db, workspace_id, thing.id))
        await uow.commit()
        return result


async def delete_thing(
    thing_id: UUID,
    children: ChildrenPolicy | None,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingDeletedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        parent = await db.get(Thing, thing.parent_id) if thing.parent_id is not None else None
        child_rows = list(
            (
                await db.execute(
                    select(Thing).where(
                        Thing.workspace_id == workspace_id, Thing.parent_id == thing.id
                    )
                )
            )
            .scalars()
            .all()
        )
        if child_rows and children is None:
            raise has_children(len(child_rows))

        moved_children = 0
        deleted_descendants = 0
        if child_rows and children is ChildrenPolicy.MOVE_TO_PARENT:
            for child in child_rows:
                child.parent_id = thing.parent_id
                db.add(
                    _event(
                        workspace_id,
                        child.id,
                        "moved",
                        {
                            "from": presenters.ref(thing),
                            "to": presenters.ref(parent),
                            "reason": "parent_deleted",
                        },
                    )
                )
            moved_children = len(child_rows)
            await db.flush()
        doomed = [thing.id]
        if child_rows and children is ChildrenPolicy.DELETE_SUBTREE:
            descendants = await tree.descendant_ids(db, workspace_id, thing.id)
            deleted_descendants = len(descendants)
            doomed.extend(descendants)

        decision = children.value if child_rows and children else None
        db.add(
            _event(
                workspace_id,
                thing.id,
                "deleted",
                {
                    "name": thing.name,
                    "children": decision,
                    "moved_children": moved_children,
                    "deleted_descendants": deleted_descendants,
                },
            )
        )
        if parent is not None:
            db.add(
                _event(
                    workspace_id,
                    parent.id,
                    "child_deleted",
                    {
                        "child": presenters.ref(thing),
                        "children": decision,
                        "moved_children": moved_children,
                        "deleted_descendants": deleted_descendants,
                    },
                )
            )
        await db.flush()
        # One statement: the parent key is checked once every row of the
        # subtree is gone, so the order inside it does not matter.
        await db.execute(
            delete(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(doomed)),
            execution_options={"synchronize_session": False},
        )
        for row in (thing, *child_rows):
            if row.id in doomed:
                db.expunge(row)
        result = ThingDeletedOut(
            ok=True, deleted_descendants=deleted_descendants, moved_children=moved_children
        )
        await uow.commit()
        return result
