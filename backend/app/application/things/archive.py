"""Archived values: what a Thing held in a field it lost, kept instead of dropped.

A value is archived when its class is taken off the Thing (or deleted), its
field is deleted, or its field's type (or a choice's list) changes to one it
does not read as. It is matched back by its class (the same class, or one of
the same name once that class was deleted) and the field's name, in any
case: whenever a class is applied to a Thing or saved, an archived value
that reads as the matching field's type comes back into it where the Thing
leaves it empty and the field follows nothing (it takes its source's
value). Otherwise it stays archived until somebody restores it into a field
the Thing has now (``restore``) or deletes it. The search never reads it.
Every archive and restore is in the Thing's history and stamps its
``updated_at``, like any change of a value.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import Select, and_, delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.batches import batches
from app.application.classes import follow, state
from app.application.classes import values as field_values
from app.application.things import auto_names, presenters, tree
from app.application.things.history import event
from app.contracts.things import ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ClassField,
    Thing,
    ThingArchivedValue,
    ThingClass,
    ThingFieldUnfollowed,
    ThingFieldValue,
    name_key,
    utc_now,
)


def stored_text(row: ThingFieldValue) -> str | None:
    """A value as its field stores it: a number as ``2.5``, the rest as text."""

    if row.number_value is not None:
        return field_values.number_text(row.number_value)
    return row.text_value


def _same_class(cls: ThingClass):
    """Archived values of ``cls``: kept by it, or by a deleted class of its name."""

    return or_(
        ThingArchivedValue.class_id == cls.id,
        and_(
            ThingArchivedValue.class_id.is_(None),
            ThingArchivedValue.class_key == name_key(cls.name),
        ),
    )


def readable(row: ThingArchivedValue, item: ClassField) -> field_values.Value | None:
    """``row``'s value as a value of ``item``, or ``None`` where it does not read as one."""

    if item.field_type == "item":
        return None
    return field_values.converted(row.value, row.field_type, item)


async def stamp(db: AsyncSession, workspace_id: UUID, thing_ids: Iterable[UUID]) -> None:
    """The Things' ``updated_at`` is now: their values or archived values changed."""

    now = utc_now()
    for batch in batches(set(thing_ids)):
        await db.execute(
            update(Thing)
            .where(Thing.workspace_id == workspace_id, Thing.id.in_(batch))
            .values(updated_at=now),
            execution_options={"synchronize_session": False},
        )


# -- archiving ------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Archived:
    """A value archived on a Thing, as the history names it."""

    field: str
    value: str
    type: str


async def archive_rows(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    items: dict[UUID, ClassField],
    rows: Sequence[tuple[UUID, UUID, str]],
    reason: str,
) -> dict[UUID, list[Archived]]:
    """Archive ``rows`` (Thing, field of ``items``, its value as stored) for
    ``reason``; an older archived value of the same Thing, class and field
    name gives way to the new one. The caller deletes the values (or rewrites
    them) and writes the history. What each Thing got archived."""

    out: dict[UUID, list[Archived]] = {}
    if not rows:
        return out
    keys = list({name_key(items[field_id].name) for _thing, field_id, _text in rows})
    for batch in batches({thing_id for thing_id, _field, _text in rows}):
        await db.execute(
            delete(ThingArchivedValue).where(
                ThingArchivedValue.workspace_id == workspace_id,
                ThingArchivedValue.thing_id.in_(batch),
                ThingArchivedValue.field_key.in_(keys),
                _same_class(cls),
            ),
            execution_options={"synchronize_session": False},
        )
    now = utc_now()
    for thing_id, field_id, text in rows:
        item = items[field_id]
        db.add(
            ThingArchivedValue(
                workspace_id=workspace_id,
                thing_id=thing_id,
                class_id=cls.id,
                class_name=cls.name,
                class_key=name_key(cls.name),
                field_name=item.name,
                field_key=name_key(item.name),
                field_type=item.field_type,
                unit=item.unit,
                value=text,
                reason=reason,
                archived_at=now,
            )
        )
        out.setdefault(thing_id, []).append(Archived(item.name, text, item.field_type))
    await db.flush()
    return out


def _of_things(query: Select, column, thing_ids: Sequence[UUID] | None) -> list[Select]:
    """``query`` over ``thing_ids``, a statement per batch of them; ``None``:
    over every Thing, as it is."""

    if thing_ids is None:
        return [query]
    return [query.where(column.in_(batch)) for batch in batches(thing_ids)]


async def archive_values(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    fields: Sequence[ClassField],
    reason: str,
    thing_ids: Sequence[UUID] | None = None,
) -> dict[UUID, list[Archived]]:
    """Archive the values ``fields`` hold (on ``thing_ids``, or on every Thing),
    before the caller drops them."""

    items = {item.id: item for item in fields if item.field_type != "item"}
    if not items:
        return {}
    query = select(ThingFieldValue).where(
        ThingFieldValue.workspace_id == workspace_id,
        ThingFieldValue.field_id.in_(list(items)),
    )
    rows = []
    for one in _of_things(query, ThingFieldValue.thing_id, thing_ids):
        for row in (await db.execute(one)).scalars():
            text = stored_text(row)
            if text is not None and text != "":
                rows.append((row.thing_id, row.field_id, text))
    rows.sort(key=lambda row: [item.id for item in fields].index(row[1]))
    return await archive_rows(db, workspace_id, cls, items, rows, reason)


async def forget(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    field_names: Iterable[str] | None = None,
) -> None:
    """Delete the archived values of ``cls`` (of its fields named ``field_names``,
    or all): "Delete archived values" in a delete's confirmation."""

    query = delete(ThingArchivedValue).where(
        ThingArchivedValue.workspace_id == workspace_id, _same_class(cls)
    )
    if field_names is not None:
        keys = [name_key(name) for name in field_names]
        if not keys:
            return
        query = query.where(ThingArchivedValue.field_key.in_(keys))
    await db.execute(query, execution_options={"synchronize_session": False})


async def class_deleted(db: AsyncSession, workspace_id: UUID, cls: ThingClass) -> None:
    """``cls`` is deleted: its archived values are matched by its name from now on."""

    await db.execute(
        update(ThingArchivedValue)
        .where(
            ThingArchivedValue.workspace_id == workspace_id, ThingArchivedValue.class_id == cls.id
        )
        .values(class_id=None),
        execution_options={"synchronize_session": False},
    )


def archived_payload(cls: ThingClass, archived: list[Archived], reason: str) -> dict:
    return {
        "class": presenters.class_ref(cls),
        "values": [
            {"field": item.field, "value": item.value, "type": item.type} for item in archived
        ],
        "reason": reason,
    }


# -- restoring ------------------------------------------------------------------


async def restore_matching(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    thing_ids: Sequence[UUID] | None,
    reason: str,
) -> list[UUID]:
    """Bring back the archived values of ``cls`` into its fields where the Thing
    (of ``thing_ids``, or every Thing carrying ``cls``) leaves the field
    empty, the value reads as its type and the field follows nothing. One
    history entry per Thing (``values_restored``). The Things changed."""

    items = {
        name_key(item.name): item
        for item in cls.fields
        if item.field_type != "item"
        and item.follows_field_id is None
        and item.follows_column is None
    }
    if not items:
        return []
    query = select(ThingArchivedValue).where(
        ThingArchivedValue.workspace_id == workspace_id,
        ThingArchivedValue.field_key.in_(list(items)),
        _same_class(cls),
    )
    # Those archived together, in the class's order of fields, as they were archived.
    query = query.order_by(ThingArchivedValue.archived_at, ThingArchivedValue.id)
    archived = [
        row
        for one in _of_things(query, ThingArchivedValue.thing_id, thing_ids)
        for row in (await db.execute(one)).scalars()
    ]
    if not archived:
        return []
    await db.flush()
    loaded = await state.load(db, workspace_id, {row.thing_id for row in archived}, fresh=True)
    restored: dict[UUID, list[dict]] = {}
    for row in archived:
        item = items[row.field_key]
        classes = loaded[row.thing_id]
        # Only to a Thing that has the field (carries the class).
        if classes.field(item.id) is None or classes.value_text(item) is not None:
            continue
        value = readable(row, item)
        if value is None:
            continue
        await _write(db, workspace_id, row.thing_id, classes, item, value)
        await db.delete(row)
        restored.setdefault(row.thing_id, []).append(_change(item, value))
    for thing_id, changes in restored.items():
        db.add(
            event(
                workspace_id,
                thing_id,
                "values_restored",
                {"class": presenters.class_ref(cls), "values": changes, "reason": reason},
            )
        )
    await stamp(db, workspace_id, restored)
    await db.flush()
    return list(restored)


def _change(item: ClassField, value: field_values.Value) -> dict:
    return {"field": item.name, "value": value.text, "type": item.field_type}


async def _write(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    classes: state.ThingClasses,
    item: ClassField,
    value: field_values.Value,
) -> None:
    current = classes.values.get(item.id)
    if current is None:
        current = ThingFieldValue(workspace_id=workspace_id, thing_id=thing_id, field_id=item.id)
        db.add(current)
        classes.values[item.id] = current
    current.text_value = value.text if item.field_type != "number" else None
    current.number_value = value.number if item.field_type == "number" else None


def restore_target(
    row: ThingArchivedValue, classes: state.ThingClasses
) -> tuple[ThingClass, ClassField] | None:
    """The field of the Thing's classes ``row`` restores into: of its own class
    first, else the first of the Thing's fields of its name; ``None`` if none
    of those reads it."""

    candidates = [
        (cls, item)
        for cls in classes.applied()
        for item in cls.fields
        if name_key(item.name) == row.field_key and item.field_type != "item"
    ]
    candidates.sort(
        key=lambda pair: (
            0
            if pair[0].id == row.class_id
            or (row.class_id is None and name_key(pair[0].name) == row.class_key)
            else 1
        )
    )
    for cls, item in candidates:
        if readable(row, item) is not None:
            return cls, item
    return None


async def thing_archive(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, classes: state.ThingClasses
) -> list[dict]:
    """The Thing's archived values for its page, newest first, each with the
    field it would restore into (``None``: no field of the Thing reads it)."""

    rows = list(
        (
            await db.execute(
                select(ThingArchivedValue)
                .where(
                    ThingArchivedValue.workspace_id == workspace_id,
                    ThingArchivedValue.thing_id == thing_id,
                )
                .order_by(ThingArchivedValue.archived_at.desc(), ThingArchivedValue.field_name)
            )
        ).scalars()
    )
    out = []
    for row in rows:
        target = restore_target(row, classes)
        restore = None
        if target is not None:
            cls, item = target
            restore = {
                "class_id": cls.id,
                "class_name": cls.name,
                "field_id": item.id,
                "field_name": item.name,
                "current": classes.value_text(item),
            }
        out.append(
            {
                "id": row.id,
                "class_name": row.class_name,
                "field_name": row.field_name,
                "type": row.field_type,
                "unit": row.unit,
                "value": row.value,
                "reason": row.reason,
                "archived_at": row.archived_at,
                "restore": restore,
            }
        )
    return out


async def _owned_row(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, archived_id: UUID
) -> ThingArchivedValue:
    row = (
        await db.execute(
            select(ThingArchivedValue).where(
                ThingArchivedValue.workspace_id == workspace_id,
                ThingArchivedValue.thing_id == thing_id,
                ThingArchivedValue.id == archived_id,
            )
        )
    ).scalar_one_or_none()
    if row is None:
        raise errors.archived_value_not_found()
    return row


async def restore(
    thing_id: UUID,
    archived_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    """Put an archived value back into the field it matches on the Thing now
    (``restore_target``), in place of what that field holds; a following
    field stops following there, as if changed by hand."""

    from app.application.things.queries import get_owned_thing, reloaded_thing

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        row = await _owned_row(db, workspace_id, thing.id, archived_id)
        classes = (await state.load(db, workspace_id, [thing.id], fresh=True))[thing.id]
        target = restore_target(row, classes)
        if target is None:
            raise errors.archived_value_no_field(row.field_name)
        cls, item = target
        value = readable(row, item)
        before = classes.value_text(item)
        await _write(db, workspace_id, thing.id, classes, item, value)
        if item.follows_field_id is not None or item.follows_column is not None:
            unfollowed = (
                await db.execute(
                    select(ThingFieldUnfollowed).where(
                        ThingFieldUnfollowed.workspace_id == workspace_id,
                        ThingFieldUnfollowed.thing_id == thing.id,
                        ThingFieldUnfollowed.field_id == item.id,
                    )
                )
            ).scalar_one_or_none()
            if unfollowed is None:
                db.add(
                    ThingFieldUnfollowed(
                        workspace_id=workspace_id, thing_id=thing.id, field_id=item.id
                    )
                )
        await db.delete(row)
        change = {**_change(item, value)}
        if before is not None:
            change["replaced"] = before
        db.add(
            event(
                workspace_id,
                thing.id,
                "values_restored",
                {"class": presenters.class_ref(cls), "values": [change], "reason": "by_hand"},
            )
        )
        # What follows the field takes the value put back in it.
        handed_on = await follow.propagate(db, workspace_id, thing, [item.id])
        if handed_on:
            db.add(event(workspace_id, thing.id, "fields_changed", {"changes": handed_on}))
        thing.updated_at = utc_now()
        await db.flush()
        await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def delete_archived(
    thing_id: UUID,
    archived_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    from app.application.things.queries import get_owned_thing, reloaded_thing

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        row = await _owned_row(db, workspace_id, thing.id, archived_id)
        db.add(
            event(
                workspace_id,
                thing.id,
                "archived_values_deleted",
                {
                    "class": {"id": row.class_id, "name": row.class_name},
                    "values": [
                        {"field": row.field_name, "value": row.value, "type": row.field_type}
                    ],
                },
            )
        )
        await db.delete(row)
        thing.updated_at = utc_now()
        await db.flush()
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result
