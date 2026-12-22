"""Default values and following fields: values a Thing gets without typing them.

A field's ``default_value`` is written into a Thing when the field starts to
apply to it: its class applied (a new Thing made with it, the workspace's
default classes included), or, for a built-in class's custom field, the block
shown. Nothing is written into Things that have the field already unless the
class editor asks for it (``fill_empty``).

A field may follow a source: another field of the workspace or a built-in
column (Current price follows Purchase & warranty → Price). When the source's
value changes on a Thing, the server writes it into the follower there, with a
history entry like any edit, until the follower is changed by hand on that
Thing (``ThingFieldUnfollowed``): from then on it lives on its own there. A
field that starts to apply takes its source's value rather than its default.
A source must follow nothing itself (no chains, no loops) and be of the
follower's type; a slot follows nothing and is followed by nothing. A choice
field copies another's values (those its own list holds) but never follows
one: their lists may part at any time.

Every write here is under the workspace's tree lock, as every other change of
classes and values (``tree.lock_tree``).
"""

from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import builtin_fields, errors
from app.application.classes import state, values
from app.application.classes.values import Value
from app.application.things import presenters
from app.application.things.history import event
from app.contracts.classes import ClassFieldIn, FieldSourceIn
from db.models import (
    ClassField,
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldUnfollowed,
    ThingFieldValue,
)

# The field type a built-in column's values take in a follower.
COLUMN_FIELD_TYPES = {
    "text": "text",
    "url": "url",
    "number": "number",
    "money": "number",
    "date": "date",
}


def _column(column: str) -> builtin_fields.BuiltinField | None:
    for block in builtin_fields.BLOCK_SPECS:
        found = block.field(column)
        if found is not None:
            return found
    return None


def _block_of(column: str) -> builtin_fields.BuiltinBlockSpec:
    return next(block for block in builtin_fields.BLOCK_SPECS if block.field(column))


def follows(item: ClassField) -> bool:
    return item.follows_field_id is not None or item.follows_column is not None


# -- values ------------------------------------------------------------------


def parse(item: ClassField, text: str, *, name: str | None = None) -> Value:
    """``text`` as a value of ``item`` (a default typed in the class editor)."""

    try:
        return values.read(item, text)
    except errors.InvalidInputError:
        label = name or item.name
        raise errors.field_default_invalid(label, errors.TYPE_WORDS[item.field_type]) from None


def column_value(thing: Thing, column: str) -> Value | None:
    """A built-in column's value on ``thing`` as a follower takes it."""

    raw = getattr(thing, column)
    if raw is None or raw == "":
        return None
    if isinstance(raw, int | Decimal):
        number = Decimal(raw)
        return Value(state.number_text(number), number)
    if isinstance(raw, date):
        # A date field follows Bought on as the day.
        return Value(raw.isoformat())
    return Value(str(raw))


def _field_value(classes: state.ThingClasses, item: ClassField) -> Value | None:
    current = classes.values.get(item.id)
    if current is None:
        return None
    if item.field_type == "number":
        if current.number_value is None:
            return None
        return Value(state.number_text(current.number_value), current.number_value)
    return Value(current.text_value) if current.text_value is not None else None


async def _write(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    classes: state.ThingClasses,
    item: ClassField,
    value: Value | None,
) -> None:
    current = classes.values.get(item.id)
    if value is None:
        if current is not None:
            classes.values.pop(item.id)
            await db.delete(current)
        return
    if current is None:
        current = ThingFieldValue(workspace_id=workspace_id, thing_id=thing_id, field_id=item.id)
        db.add(current)
        classes.values[item.id] = current
    current.text_value = value.text if item.field_type != "number" else None
    current.number_value = value.number if item.field_type == "number" else None


def _change(cls: ThingClass, item: ClassField, old: str | None, new: str | None) -> dict:
    return {
        "class": presenters.class_ref(cls),
        "field": item.name,
        # How History reads the values: a date, a yes/no.
        "type": item.field_type,
        "from": old,
        "to": new,
    }


# -- the class editor ---------------------------------------------------------


def source_name_of_column(column: str) -> str:
    """How the class editor names a built-in column: "Purchase & warranty → Price"."""

    spec = _column(column)
    return f"{_block_of(column).name} → {spec.name}" if spec else column


async def source_names(
    db: AsyncSession, workspace_id: UUID, field_ids: Collection[UUID]
) -> dict[UUID, str]:
    """How the class editor names each of these fields as a source, in one
    query: "Server → Price". A field that is gone has no name."""

    if not field_ids:
        return {}
    rows = await db.execute(
        select(ClassField.id, ThingClass.name, ClassField.name)
        .join(ThingClass, ClassField.class_id == ThingClass.id)
        .where(ClassField.workspace_id == workspace_id, ClassField.id.in_(field_ids))
    )
    return {field_id: f"{cls} → {name}" for field_id, cls, name in rows}


async def check_source(
    db: AsyncSession,
    workspace_id: UUID,
    name: str,
    field_type: str,
    own_id: UUID | None,
    source: FieldSourceIn,
    *,
    saved: dict[UUID, ClassFieldIn] | None = None,
    following: bool = True,
) -> None:
    """A source ``name`` (of ``field_type``) may follow (``following``) or copy
    from: of its type, not itself, a field of the workspace or a built-in
    column; one it follows follows nothing itself. A field of the save being
    checked (``saved``, by id) is judged as the save leaves it."""

    if source.column is not None:
        spec = _column(source.column)
        if spec is None or spec.type not in COLUMN_FIELD_TYPES:
            raise errors.field_source_invalid(name, "no such built-in field")
        if COLUMN_FIELD_TYPES[spec.type] != field_type:
            raise errors.field_source_invalid(name, "another type")
        return
    if source.field_id == own_id:
        raise errors.field_source_invalid(name, "itself")
    in_save = (saved or {}).get(source.field_id)
    if in_save is not None:
        source_type = in_save.type.value
        source_follows = in_save.follows is not None
    else:
        found = (
            await db.execute(
                select(ClassField).where(
                    ClassField.workspace_id == workspace_id, ClassField.id == source.field_id
                )
            )
        ).scalar_one_or_none()
        if found is None:
            raise errors.field_source_invalid(name, "no such field")
        source_type, source_follows = found.field_type, follows(found)
    if source_type == "item" or source_type != field_type:
        raise errors.field_source_invalid(name, "another type")
    if following and field_type == "choice":
        # Two lists may differ at any time: a choice copies (what its list
        # holds), never follows.
        raise errors.field_source_invalid(name, "a choice field, which can only be copied")
    if following and source_follows:
        raise errors.field_source_invalid(name, "a field that follows another")


async def check_followers(
    db: AsyncSession,
    workspace_id: UUID,
    fields: list[ClassFieldIn],
    removed: Collection[UUID] = (),
) -> None:
    """A field of the save that others follow, as the save leaves them (fields
    outside the save as they are, less those it deletes; the save's own as it
    says), neither follows one itself (a chain) nor takes a type its followers
    outside the save do not have (they would get nothing, or another type).
    Followers inside the save are matched to it, chains included, by
    ``check_source``."""

    saved = {spec.id: spec for spec in fields if spec.id is not None}
    if not saved:
        return
    outside: dict[UUID, set[str]] = {}
    for source_id, field_type in (
        await db.execute(
            select(ClassField.follows_field_id, ClassField.field_type).where(
                ClassField.workspace_id == workspace_id,
                ClassField.follows_field_id.in_(list(saved)),
                ClassField.id.not_in([*saved, *removed]),
            )
        )
    ).all():
        outside.setdefault(source_id, set()).add(field_type)
    for field_id, spec in saved.items():
        if field_id not in outside:
            continue
        if spec.follows is not None:
            raise errors.field_source_invalid(spec.name, "other fields follow it")
        if outside.get(field_id, set()) - {spec.type.value}:
            raise errors.field_source_invalid(spec.name, "other fields follow it")


async def _things_applied(db: AsyncSession, workspace_id: UUID, cls: ThingClass) -> list[UUID]:
    """The Things a class's fields apply to: those carrying it, or for a built-in
    class's row, those showing the block."""

    if cls.builtin_key is not None:
        flag = getattr(Thing, state.BUILTIN_FLAGS[cls.builtin_key])
        query = select(Thing.id).where(Thing.workspace_id == workspace_id, flag.is_(True))
    else:
        query = select(ThingClassLink.thing_id).where(
            ThingClassLink.workspace_id == workspace_id, ThingClassLink.class_id == cls.id
        )
    return list((await db.execute(query)).scalars())


async def fill_field(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    item: ClassField,
    copy_from: FieldSourceIn | None,
    fill_default: bool,
) -> None:
    """A class editor's save: each Thing ``item`` applies to and leaves empty
    gets the value it has in ``copy_from`` now (a duplicate's, or Copy or
    follow's "Copy values now"), and with ``fill_default`` the default where
    it is still empty; one history entry each. A value the Thing has in
    ``item`` stays. A source of another class has a value only on the Things
    that have that class: the others get nothing from it."""

    thing_ids = await _things_applied(db, workspace_id, cls)
    if not thing_ids:
        return
    loaded = await state.load(db, workspace_id, thing_ids)
    things = (
        {
            thing.id: thing
            for thing in (
                await db.execute(
                    select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(thing_ids))
                )
            ).scalars()
        }
        if copy_from is not None and copy_from.column is not None
        else {}
    )
    source_item = None
    if copy_from is not None and copy_from.field_id is not None:
        source_item = (
            await db.execute(select(ClassField).where(ClassField.id == copy_from.field_id))
        ).scalar_one()
    default = parse(item, item.default_value) if fill_default and item.default_value else None
    for thing_id in thing_ids:
        classes = loaded[thing_id]
        if classes.field(item.id) is None:
            continue
        old = _field_value(classes, item)
        new = old
        reason = None
        if copy_from is not None and old is None:
            if copy_from.column is not None:
                found = column_value(things[thing_id], copy_from.column)
            else:
                # A source that no longer applies to the Thing has no value there.
                found = (
                    _field_value(classes, source_item) if classes.field(source_item.id) else None
                )
            if found is not None and item.field_type == "choice":
                # Copied only where this field's list holds it.
                option = values.option_of(item.options, found.text)
                found = Value(option) if option is not None else None
            if found is not None:
                new, reason = found, "copied"
        if new is None and default is not None:
            new, reason = default, "default"
        if new is None or (old is not None and old.text == new.text):
            continue
        await _write(db, workspace_id, thing_id, classes, item, new)
        db.add(
            event(
                workspace_id,
                thing_id,
                "fields_changed",
                {
                    "changes": [_change(cls, item, old.text if old else None, new.text)],
                    "reason": reason,
                },
            )
        )
    await db.flush()


async def start_following(
    db: AsyncSession, workspace_id: UUID, cls: ThingClass, item: ClassField
) -> None:
    """A saved field ``item`` follows a new source from this save: on each Thing
    it applies to it follows while it is empty or holds the value the source
    has there; a value of its own the Thing keeps, as if changed by hand
    (``ThingFieldUnfollowed``). What was changed by hand under an earlier
    source counts no more."""

    await db.execute(
        delete(ThingFieldUnfollowed).where(
            ThingFieldUnfollowed.workspace_id == workspace_id,
            ThingFieldUnfollowed.field_id == item.id,
        )
    )
    thing_ids = await _things_applied(db, workspace_id, cls)
    if not thing_ids:
        return
    await db.flush()
    loaded = await state.load(db, workspace_id, thing_ids)
    things = {
        thing.id: thing
        for thing in (
            await db.execute(
                select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(thing_ids))
            )
        ).scalars()
    }
    for thing_id in thing_ids:
        classes = loaded[thing_id]
        if classes.field(item.id) is None:
            continue
        own = _field_value(classes, item)
        if own is None:
            continue
        source = _source_value(things[thing_id], classes, item)
        if source is None or source.text != own.text:
            db.add(
                ThingFieldUnfollowed(workspace_id=workspace_id, thing_id=thing_id, field_id=item.id)
            )
    await db.flush()


# -- on a Thing -----------------------------------------------------------------


async def unfollowed(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> set[UUID]:
    """The following fields changed by hand on the Thing, which no longer follow there."""

    return set(
        (
            await db.execute(
                select(ThingFieldUnfollowed.field_id).where(
                    ThingFieldUnfollowed.workspace_id == workspace_id,
                    ThingFieldUnfollowed.thing_id == thing_id,
                )
            )
        ).scalars()
    )


async def mark_unfollowed(
    db: AsyncSession, workspace_id: UUID, thing_id: UUID, field_ids: Iterable[UUID]
) -> None:
    """The followers among ``field_ids`` were changed by hand on the Thing: from
    now on they live on their own there."""

    ids = set(field_ids)
    if not ids:
        return
    ids -= await unfollowed(db, workspace_id, thing_id)
    for field_id in ids:
        db.add(
            ThingFieldUnfollowed(workspace_id=workspace_id, thing_id=thing_id, field_id=field_id)
        )
    await db.flush()


async def keep_own(
    db: AsyncSession, workspace_id: UUID, thing: Thing, field_ids: Collection[UUID]
) -> None:
    """Of the followers ``field_ids``, those that hold another value than their
    source has on the Thing live on their own there: a Thing that came with a
    value of its own keeps it when the source changes."""

    if not field_ids:
        return
    await db.flush()
    classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
    own = []
    for field_id in field_ids:
        found = classes.field(field_id)
        value = _field_value(classes, found[1]) if found else None
        if value is None:
            continue
        source = _source_value(thing, classes, found[1])
        if source is None or source.text != value.text:
            own.append(field_id)
    await mark_unfollowed(db, workspace_id, thing.id, own)


def _source_value(thing: Thing, classes: state.ThingClasses, item: ClassField) -> Value | None:
    if item.follows_column is not None:
        return column_value(thing, item.follows_column)
    found = classes.field(item.follows_field_id) if item.follows_field_id else None
    return _field_value(classes, found[1]) if found else None


async def fill_applied(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    fields: Iterable[ClassField],
) -> list[dict]:
    """``fields`` start to apply to the Thing (a class applied, a block shown):
    each empty one gets its source's value, else its default. A source follows
    nothing, so those that follow nothing are filled first: a follower takes
    the default its source was just given, whatever the fields' order. A
    follower the Thing carried already (another class's, a block's) takes it
    too, as from any change of its source (``propagate``). The changes, for
    the history."""

    wanted = sorted(
        (
            item
            for item in fields
            if item.field_type != "item" and (item.default_value is not None or follows(item))
        ),
        key=follows,
    )
    if not wanted:
        return []
    await db.flush()
    classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
    changes = []
    sources: list[UUID] = []
    for item in wanted:
        found = classes.field(item.id)
        if found is None or _field_value(classes, item) is not None:
            continue
        value = _source_value(thing, classes, item) if follows(item) else None
        if value is None and item.default_value is not None:
            value = parse(item, item.default_value)
        if value is None:
            continue
        await _write(db, workspace_id, thing.id, classes, item, value)
        changes.append(_change(found[0], item, None, value.text))
        if not follows(item):
            sources.append(item.id)
    await db.flush()
    return changes + await propagate(db, workspace_id, thing, field_ids=sources)


async def propagate(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    field_ids: Iterable[UUID] = (),
    columns: Iterable[str] = (),
) -> list[dict]:
    """The sources ``field_ids`` and ``columns`` changed on the Thing: each field
    following one of them that applies to it, and was not changed there by
    hand, takes the source's value now. The changes, for the history."""

    field_ids, columns = list(field_ids), list(columns)
    if not field_ids and not columns:
        return []
    conditions = []
    if field_ids:
        conditions.append(ClassField.follows_field_id.in_(field_ids))
    if columns:
        conditions.append(ClassField.follows_column.in_(columns))
    followers = list(
        (
            await db.execute(
                select(ClassField).where(ClassField.workspace_id == workspace_id, or_(*conditions))
            )
        ).scalars()
    )
    if not followers:
        return []
    await db.flush()
    classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
    own = await unfollowed(db, workspace_id, thing.id)
    changes = []
    for item in followers:
        found = classes.field(item.id)
        if found is None or item.id in own:
            continue
        old = _field_value(classes, item)
        new = _source_value(thing, classes, item)
        if (old.text if old else None) == (new.text if new else None):
            continue
        await _write(db, workspace_id, thing.id, classes, item, new)
        changes.append(
            _change(found[0], item, old.text if old else None, new.text if new else None)
        )
    await db.flush()
    return changes
