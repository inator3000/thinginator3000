from __future__ import annotations

from uuid import UUID

from inator_backend_kit import close_clean_read_transaction, uuid7, workspace_owned_row_or_error
from inator_backend_kit.context import OperationContext
from inator_backend_kit.file_storage import CommitCheck
from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.classes import follow
from app.application.classes import state as class_state
from app.application.errors import (
    event_not_found,
    has_children,
    move_cycle,
    move_quantity,
    parent_not_found,
    subtree_changed,
)
from app.application.files.cleanup import file_ids_of, remove_stored, remove_unless_committed
from app.application.settings import workspace_defaults
from app.application.settings.commands import default_currency
from app.application.things import (
    asset_ids,
    auto_names,
    builtin,
    class_links,
    file_copies,
    presenters,
    purchases,
    slots,
    split,
    tree,
)
from app.application.things.field_values import write_values
from app.application.things.history import carry_quantity, event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.application.things.tags import tag_ids_for
from app.contracts.name_templates import UNTITLED
from app.contracts.things import (
    ChildrenPolicy,
    ThingDeletedOut,
    ThingIn,
    ThingMoveIn,
    ThingOut,
    ThingPatch,
)
from app.ports.files import FileStore
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing, ThingEvent, ThingTag, name_key, utc_now

# Fields whose old and new values an ``updated`` event records; notes only
# say that they changed.
_RECORDED_FIELDS = (
    "name",
    "asset_id",
    "is_place",
    "quantity",
    "manufacturer",
    "model",
    "serial_number",
    "purchased_at",
    "price",
    "currency",
    "vendor",
    "link",
    "warranty_until",
)


async def owned_parent(db: AsyncSession, workspace_id: UUID, parent_id: UUID) -> Thing:
    return await workspace_owned_row_or_error(
        db,
        Thing,
        parent_id,
        workspace_id,
        error_factory=lambda _detail: parent_not_found(),
        detail="Parent thing not found",
    )


async def _set_tags(db: AsyncSession, workspace_id: UUID, thing_id: UUID, names: list[str]) -> None:
    await db.execute(
        delete(ThingTag).where(ThingTag.workspace_id == workspace_id, ThingTag.thing_id == thing_id)
    )
    tag_ids = await tag_ids_for(db, workspace_id, names)
    if tag_ids:
        await db.execute(
            insert(ThingTag),
            [
                {"workspace_id": workspace_id, "thing_id": thing_id, "tag_id": tag_id}
                for tag_id in tag_ids
            ],
        )


async def create_thing(
    payload: ThingIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        parent = None
        slot = None
        # The tree's shape, the classes' edits and deletes, and the next free
        # asset id are checked under this lock.
        await tree.lock_tree(db, workspace_id)
        if payload.parent_id is not None:
            parent = await owned_parent(db, workspace_id, payload.parent_id)
        if payload.slot_field_id is not None:
            slot = await slots.check_room(
                db, workspace_id, payload.parent_id, payload.slot_field_id, None
            )
        # Left out, a new Thing (not a place) gets the workspace's default classes.
        class_ids = payload.class_ids
        if "class_ids" not in payload.model_fields_set and not payload.is_place:
            class_ids = await workspace_defaults.default_class_ids(db, workspace_id)
        classes = [
            await class_links.owned_class(db, workspace_id, class_id) for class_id in class_ids
        ]
        if "asset_id" in payload.model_fields_set:
            asset_id = payload.asset_id
            if asset_id is not None:
                await asset_ids.check_free(db, workspace_id, asset_id, None)
        else:
            asset_id = await asset_ids.next_free(db, workspace_id)
        fields = payload.model_dump(
            exclude={
                "tags",
                "parent_id",
                "slot_field_id",
                "class_ids",
                "field_values",
                "asset_id",
                "details_shown",
                "purchase_shown",
            }
        )
        shown = builtin.shown_on_create(payload.is_place, fields)
        for flag in shown:
            if getattr(payload, flag) is not None:
                shown[flag] = getattr(payload, flag)
        if fields["price"] is not None and fields["currency"] is None:
            fields["currency"] = await default_currency(db, workspace_id)
        # Nobody named it: named once its classes and values are in (below).
        fields["name_is_auto"] = fields["name"] is None
        if fields["name_is_auto"]:
            fields["name"] = UNTITLED
        thing = Thing(
            workspace_id=workspace_id,
            parent_id=payload.parent_id,
            slot_field_id=payload.slot_field_id,
            asset_id=asset_id,
            **shown,
            **fields,
        )
        db.add(thing)
        await db.flush()
        await _set_tags(db, workspace_id, thing.id, payload.tags)
        # A purchase recorded with it is its first purchase.
        await purchases.follow_thing(db, thing)
        created = {
            "name": thing.name,
            "asset_id": thing.asset_id,
            "status": thing.status,
            "parent": presenters.ref(parent),
            "tags": payload.tags,
        }
        if slot is not None:
            created["slot"] = presenters.field_ref(*slot)
        named = [event(workspace_id, thing.id, "created", created)]
        if slot is not None:
            named.append(
                event(
                    workspace_id,
                    parent.id,
                    "slot_filled",
                    {"field": presenters.field_ref(*slot), "child": presenters.ref(thing)},
                )
            )
        db.add_all(named)
        # The custom fields of the blocks it shows, with their defaults and sources.
        db.add_all(await builtin.fill_shown(db, workspace_id, thing, list(builtin.BLOCKS.values())))
        await class_links.link_classes(db, workspace_id, thing, classes)
        if payload.field_values:
            state_now = (await class_state.load(db, workspace_id, [thing.id]))[thing.id]
            changed: list[UUID] = []
            changes = await write_values(
                db, workspace_id, thing.id, state_now, payload.field_values, changed
            )
            changes += await follow.propagate(db, workspace_id, thing, changed)
            if changes:
                db.add(event(workspace_id, thing.id, "fields_changed", {"changes": changes}))
        if thing.name_is_auto:
            await auto_names.refresh(db, workspace_id, [thing.id])
            # Its History says the name it was given.
            named[0].payload = {**named[0].payload, "name": thing.name}
            if len(named) > 1:
                named[1].payload = presenters.json_value(
                    {**named[1].payload, "child": presenters.ref(thing)}
                )
        await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = await reloaded_thing(db, workspace_id, thing.id)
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
        patch = payload.model_dump(exclude_unset=True)
        tags = patch.pop("tags", None)
        status = patch.pop("status", None)
        status_note = patch.pop("status_note", None)
        status_inside = patch.pop("status_inside", False)
        shown = {
            flag: patch.pop(flag) for flag in ("details_shown", "purchase_shown") if flag in patch
        }
        remove_class_ids = patch.pop("remove_class_ids", None)
        add_class_ids = patch.pop("add_class_ids", None)
        class_ids = (
            None
            if remove_class_ids is None and add_class_ids is None
            else (remove_class_ids or [], add_class_ids or [])
        )
        field_values = patch.pop("field_values", None)
        if (
            patch
            or shown
            or class_ids is not None
            or field_values is not None
            or status_inside
            or tags is not None
        ):
            # Asset ids are handed out, and the classes' edits and deletes check
            # the Things that carry them (and the values following fields get
            # from a changed column), under this lock; what is inside a Thing
            # stays inside it while its status spreads; a tag's delete takes
            # it before it reads the Things with the tag, so a save of tags
            # waits for it rather than meeting the tag half gone.
            await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        was_shown = {block.flag: getattr(thing, block.flag) for block in builtin.BLOCKS.values()}
        if patch.get("asset_id") is not None:
            await asset_ids.check_free(db, workspace_id, patch["asset_id"], thing.id)
        # A priced Thing always has a currency, whichever of the two the patch names.
        if (
            patch.get("price", thing.price) is not None
            and patch.get("currency", thing.currency) is None
        ):
            patch["currency"] = await default_currency(db, workspace_id)

        # ``null``: named by its class's template from now on (below).
        name_was = thing.name
        named_now = False
        if "name" in patch:
            named_now = patch["name"] is None and not thing.name_is_auto
            thing.name_is_auto = patch["name"] is None
            if thing.name_is_auto:
                del patch["name"]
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
            if status_note is not None:
                status_change["note"] = status_note
            thing.status = status

        # The field edits of this save, the Thing's own and its classes', read as one.
        save_id = uuid7()
        # The quantity alone, as − and + save it: a run of presses is one entry.
        stepped = (
            set(changes) == {"quantity"}
            and not (notes_changed or tag_change or status_change or shown or field_values)
            and class_ids is None
            and thing.details_shown
        )
        carried = stepped and await carry_quantity(
            db, workspace_id, thing.id, workspace.actor_id, changes["quantity"]["to"]
        )
        updated_event = None
        if (changes or notes_changed or tag_change or named_now) and not carried:
            fields = [
                *changes,
                *(["notes"] if notes_changed else []),
                *(["tags"] if tag_change else []),
            ]
            payload_out: dict = {"fields": fields, "changes": changes}
            if tag_change:
                payload_out["tags"] = tag_change
            updated_event = event(workspace_id, thing.id, "updated", payload_out, save_id)
            db.add(updated_event)
        if status_change:
            db.add(event(workspace_id, thing.id, "status_changed", status_change))
        marked_inside = 0
        if status_inside:
            marked_inside = await _mark_inside(db, workspace_id, thing, status, status_note)
        # A value written into a hidden built-in class shows it again.
        revealed = builtin.reveal_written(
            workspace_id, thing, {field: patch[field] for field in changes}
        )
        db.add_all(revealed)
        blocks = []
        for flag, value in shown.items():
            block = builtin.BLOCK_BY_FLAG[flag]
            if value:
                blocks += builtin.show_block(workspace_id, thing, block)
            else:
                blocks += await builtin.hide_block(db, workspace_id, thing, block)
        db.add_all(blocks)
        if any(column in changes for column in purchases.COLUMNS):
            # Its purchase fields are its latest purchase's.
            await purchases.follow_thing(db, thing)
        # A block shown by this save: its custom fields' defaults and sources.
        newly_shown = [
            block
            for block in builtin.BLOCKS.values()
            if getattr(thing, block.flag) and not was_shown[block.flag]
        ]
        if newly_shown:
            await db.flush()
            filled = await builtin.fill_shown(db, workspace_id, thing, newly_shown)
            db.add_all(filled)
            blocks += filled
        classes_changed = False
        if class_ids is not None:
            classes_changed = await class_links.change_classes(db, workspace_id, thing, *class_ids)
        value_changes: list[dict] = []
        changed_fields: list[UUID] = []
        if field_values:
            classes_now = (await class_state.load(db, workspace_id, [thing.id]))[thing.id]
            value_changes = await write_values(
                db, workspace_id, thing.id, classes_now, payload.field_values, changed_fields
            )
        # What follows a column or a field this save changed, unless changed by hand.
        followed = await follow.propagate(
            db, workspace_id, thing, changed_fields, [column for column in changes]
        )
        value_changes += followed
        if value_changes:
            db.add(
                event(
                    workspace_id,
                    thing.id,
                    "fields_changed",
                    {"changes": value_changes},
                    save_id,
                )
            )
            classes_changed = True
        if thing.name_is_auto:
            await auto_names.refresh(db, workspace_id, [thing.id])
            if named_now and updated_event is not None and thing.name != name_was:
                # Named by its template from this save: History says the name it took.
                name_change = {"name": {"from": name_was, "to": thing.name}}
                updated_event.payload = {
                    **updated_event.payload,
                    "fields": ["name", *updated_event.payload["fields"]],
                    "changes": {**name_change, **updated_event.payload["changes"]},
                }
                changes["name"] = name_change["name"]
            elif named_now and updated_event is not None and not updated_event.payload["fields"]:
                # Nothing to say: the name it had is the one its template gives.
                await db.delete(updated_event)
        if (
            changes
            or notes_changed
            or tag_change
            or status_change
            or marked_inside
            or revealed
            or blocks
            or classes_changed
        ):
            # Set here: a change of tags alone touches no column of the Thing.
            thing.updated_at = utc_now()
        await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def _mark_inside(
    db: AsyncSession,
    workspace_id: UUID,
    container: Thing,
    status: str,
    note: str | None,
) -> int:
    """Every Thing inside ``container``, at any depth, that is not ``status``
    yet takes it, each with its own entry naming the container (and the note
    that explains it). Under the tree lock, in the caller's transaction."""

    walk = tree.descendants_cte(workspace_id, [container.id])
    inside = (
        (
            await db.execute(
                select(Thing)
                .where(
                    Thing.workspace_id == workspace_id,
                    Thing.id.in_(select(walk.c.id)),
                    Thing.status != status,
                )
                .order_by(Thing.id)
                .with_for_update()
            )
        )
        .scalars()
        .all()
    )
    went_with = presenters.ref(container)
    now = utc_now()
    for thing in inside:
        change: dict = {"from": thing.status, "to": status, "container": went_with}
        if note is not None:
            change["note"] = note
        thing.status = status
        thing.updated_at = now
        db.add(event(workspace_id, thing.id, "status_changed", change))
    return len(inside)


async def move_thing(
    thing_id: UUID,
    payload: ThingMoveIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
) -> ThingOut:
    """Moves the Thing; with a ``quantity`` below its own, splits that many
    off into a new Thing there (``split``) and answers with that one."""

    workspace_id = workspace.workspace_id
    new_id = uuid7()
    copies = file_copies.FileCopies(store, workspace_id)

    async def new_thing_exists(fresh: AsyncSession) -> bool:
        found = await fresh.scalar(
            select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.id == new_id)
        )
        return found is not None

    # A fresh session: the request's may be the one whose commit broke.
    check = CommitCheck(lambda: AsyncSession(db.bind), new_thing_exists)
    try:
        # The workspace's read transaction ends before the bytes are copied.
        await close_clean_read_transaction(db)
        if payload.quantity is not None and await _may_split(
            db, workspace_id, thing_id, payload.quantity
        ):
            # The bytes before the tree lock; ``split_off`` names what is still there.
            await copies.stage(db.bind, thing_id)
        result = await _move(
            thing_id, payload, workspace_id, db, uow_factory, new_id, copies, check
        )
        # Staged for a split the move turned out not to be.
        copies.drop_unused()
        return result
    except BaseException:
        if copies.ids:
            await remove_unless_committed(check, copies.remove)
        raise


async def _may_split(db: AsyncSession, workspace_id: UUID, thing_id: UUID, count: int) -> bool:
    """Whether moving ``count`` of the Thing would split it, as it stands
    before the lock (``_move`` decides again under it)."""

    async with AsyncSession(db.bind) as fresh:
        quantity = await fresh.scalar(
            select(Thing.quantity).where(Thing.workspace_id == workspace_id, Thing.id == thing_id)
        )
    return quantity is not None and count < quantity


async def _move(
    thing_id: UUID,
    payload: ThingMoveIn,
    workspace_id: UUID,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    new_id: UUID,
    copies: file_copies.FileCopies,
    check: CommitCheck,
) -> ThingOut:
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        # Counted under the lock: a split that landed first left fewer.
        if payload.quantity is not None and payload.quantity > thing.quantity:
            raise move_quantity(thing.quantity)
        new_parent = None
        if payload.parent_id is not None:
            new_parent = await owned_parent(db, workspace_id, payload.parent_id)
            if new_parent.id == thing.id or thing.id in await tree.ancestor_ids(
                db, workspace_id, new_parent.id
            ):
                raise move_cycle()
        new_slot = None
        splitting = payload.quantity is not None and payload.quantity < thing.quantity
        if payload.slot_field_id is not None:
            new_slot = await slots.check_room(
                db,
                workspace_id,
                payload.parent_id,
                payload.slot_field_id,
                # A split's new Thing is not in any slot yet.
                None if splitting else thing,
            )
        result_id = thing.id
        if splitting:
            moved = await split.split_off(
                db,
                workspace_id,
                thing,
                payload.quantity,
                new_id=new_id,
                parent=new_parent,
                slot=new_slot,
                copies=copies,
            )
            result_id = moved.id
        elif thing.parent_id != payload.parent_id:
            old_parent = (
                await db.get(Thing, thing.parent_id) if thing.parent_id is not None else None
            )
            old_slot = await slots.current_slot(db, workspace_id, thing)
            thing.parent_id = payload.parent_id
            # A move takes the Thing out of its slot unless it names a new one.
            thing.slot_field_id = payload.slot_field_id
            moved = {"from": presenters.ref(old_parent), "to": presenters.ref(new_parent)}
            if old_slot or new_slot:
                moved["slot"] = {
                    "from": presenters.field_ref(*old_slot) if old_slot else None,
                    "to": presenters.field_ref(*new_slot) if new_slot else None,
                }
            db.add(event(workspace_id, thing.id, "moved", moved))
            if old_slot is not None:
                db.add(
                    event(
                        workspace_id,
                        old_parent.id,
                        "slot_cleared",
                        {"field": presenters.field_ref(*old_slot), "child": presenters.ref(thing)},
                    )
                )
            if new_slot is not None:
                db.add(
                    event(
                        workspace_id,
                        new_parent.id,
                        "slot_filled",
                        {"field": presenters.field_ref(*new_slot), "child": presenters.ref(thing)},
                    )
                )
            thing.updated_at = utc_now()
            await db.flush()
        elif payload.slot_field_id != thing.slot_field_id:
            # Same parent: only the slot changes; no slot named takes it out
            # of the one it is in, as for any other move.
            old_slot = await slots.current_slot(db, workspace_id, thing)
            thing.slot_field_id = payload.slot_field_id
            parent = await db.get(Thing, thing.parent_id)
            db.add_all(slots.slot_events(workspace_id, thing, parent, old_slot, new_slot))
            thing.updated_at = utc_now()
            await db.flush()
        # Validated before the commit: a projection that fails rolls the change back.
        result = await reloaded_thing(db, workspace_id, result_id)
        if copies.ids:
            await check.capture(db)
        await uow.commit()
        return result


async def delete_thing(
    thing_id: UUID,
    children: ChildrenPolicy | None,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
    expected_descendants: int | None = None,
) -> ThingDeletedOut:
    """``expected_descendants``: how many Things the person confirmed deleting
    with it (``children=delete_subtree``); another number now is a 409 and
    nothing is deleted."""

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
                old_slot = await slots.current_slot(db, workspace_id, child)
                child.parent_id = thing.parent_id
                child.slot_field_id = None
                moved = {
                    "from": presenters.ref(thing),
                    "to": presenters.ref(parent),
                    "reason": "parent_deleted",
                }
                if old_slot is not None:
                    moved["slot"] = {"from": presenters.field_ref(*old_slot), "to": None}
                db.add(event(workspace_id, child.id, "moved", moved))
            moved_children = len(child_rows)
            await db.flush()
        # The subtree stays a query, never a list of ids: two Homebox imports
        # into one place pass asyncpg's 32,767 parameters per statement.
        doomed = select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.id == thing.id)
        if child_rows and children is ChildrenPolicy.DELETE_SUBTREE:
            walk = tree.descendants_cte(workspace_id, [thing.id])
            deleted_descendants = (
                await db.execute(select(func.count()).select_from(walk))
            ).scalar_one()
            doomed = doomed.union_all(select(walk.c.id))
        if (
            children is ChildrenPolicy.DELETE_SUBTREE
            and expected_descendants is not None
            and expected_descendants != deleted_descendants
        ):
            raise subtree_changed(deleted_descendants)
        # Under the tree lock, which every file upload takes to commit: no
        # file can join the subtree between this read and the delete.
        doomed_files = await file_ids_of(db, workspace_id, doomed)

        decision = children.value if child_rows and children else None
        db.add(
            event(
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
                event(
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
        db.expunge(thing)
        if deleted_descendants:
            for row in child_rows:
                db.expunge(row)
        result = ThingDeletedOut(
            ok=True, deleted_descendants=deleted_descendants, moved_children=moved_children
        )
        await uow.commit()
    await remove_stored(store, workspace_id, doomed_files)
    return result


async def delete_event(
    thing_id: UUID,
    event_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> None:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # Under the Thing's lock, as a quantity press carrying its newest entry on is.
        await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        mine = (ThingEvent.workspace_id == workspace_id, ThingEvent.thing_id == thing_id)
        save_id = await db.scalar(
            select(ThingEvent.save_id).where(ThingEvent.id == event_id, *mine)
        )
        if save_id is None:
            deleted = await db.execute(delete(ThingEvent).where(ThingEvent.id == event_id, *mine))
            if deleted.rowcount == 0:
                raise event_not_found()
        else:
            # The field edits of one save are one History entry: they go together.
            await db.execute(delete(ThingEvent).where(ThingEvent.save_id == save_id, *mine))
        await uow.commit()
