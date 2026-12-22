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

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import builtin_fields, errors
from app.application.batches import batches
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


async def _things(db: AsyncSession, workspace_id: UUID, thing_ids: list[UUID]) -> dict[UUID, Thing]:
    return {
        thing.id: thing
        for batch in batches(thing_ids)
        for thing in (
            await db.execute(
                select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(batch))
            )
        ).scalars()
    }


async def fill_field(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    item: ClassField,
    copy_from: FieldSourceIn | None,
    fill_default: bool,
) -> list[UUID]:
    """A class editor's save: each Thing ``item`` applies to and leaves empty
    gets the value it has in ``copy_from`` now (a duplicate's, or Copy or
    follow's "Copy values now"), and with ``fill_default`` the default where
    it is still empty; what follows ``item`` there takes it too
    (``propagate_all``); one history entry each. A value the Thing has in
    ``item`` stays. A source of another class has a value only on the Things
    that have that class: the others get nothing from it. The Things changed."""

    thing_ids = await _things_applied(db, workspace_id, cls)
    if not thing_ids:
        return []
    loaded = await state.load(db, workspace_id, thing_ids)
    things = (
        await _things(db, workspace_id, thing_ids)
        if copy_from is not None and copy_from.column is not None
        else {}
    )
    source_item = None
    if copy_from is not None and copy_from.field_id is not None:
        source_item = (
            await db.execute(select(ClassField).where(ClassField.id == copy_from.field_id))
        ).scalar_one()
    default = parse(item, item.default_value) if fill_default and item.default_value else None
    filled: dict[UUID, tuple[str, list[dict]]] = {}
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
        filled[thing_id] = (reason, [_change(cls, item, old.text if old else None, new.text)])
    handed_on = await propagate_all(db, workspace_id, {thing_id: {item.id} for thing_id in filled})
    for thing_id, (reason, changes) in filled.items():
        changes += handed_on.get(thing_id, [])
        db.add(
            event(workspace_id, thing_id, "fields_changed", {"changes": changes, "reason": reason})
        )
    await db.flush()
    return list(filled)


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
    things = await _things(db, workspace_id, thing_ids)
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

    return (await _unfollowed_by_thing(db, workspace_id, [thing_id]))[thing_id]


async def _unfollowed_by_thing(
    db: AsyncSession, workspace_id: UUID, thing_ids: Collection[UUID]
) -> dict[UUID, set[UUID]]:
    found: dict[UUID, set[UUID]] = {thing_id: set() for thing_id in thing_ids}
    for batch in batches(thing_ids):
        for thing_id, field_id in await db.execute(
            select(ThingFieldUnfollowed.thing_id, ThingFieldUnfollowed.field_id).where(
                ThingFieldUnfollowed.workspace_id == workspace_id,
                ThingFieldUnfollowed.thing_id.in_(batch),
            )
        ):
            found[thing_id].add(field_id)
    return found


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


def _source_value(
    thing: Thing | None, classes: state.ThingClasses, item: ClassField
) -> Value | None:
    """What ``item`` follows holds on the Thing (``thing``: read for a column only)."""

    if item.follows_column is not None:
        assert thing is not None
        return column_value(thing, item.follows_column)
    found = classes.field(item.follows_field_id) if item.follows_field_id else None
    return _field_value(classes, found[1]) if found else None


async def fill_applied(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    fields: Iterable[ClassField],
) -> list[dict]:
    """``fill_applied_all`` for one Thing: its changes."""

    return (await fill_applied_all(db, workspace_id, [thing], fields)).get(thing.id, [])


async def fill_applied_all(
    db: AsyncSession,
    workspace_id: UUID,
    things: Sequence[Thing],
    fields: Iterable[ClassField],
) -> dict[UUID, list[dict]]:
    """``fields`` start to apply to each of ``things`` (a class applied, a block
    shown): each empty one gets its source's value, else its default. A source
    follows nothing, so those that follow nothing are filled first: a follower
    takes the default its source was just given, whatever the fields' order. A
    follower a Thing carried already (another class's, a block's) takes what
    its source holds from now on (the default, or an archived value back in
    it), as from any change of its source (``propagate_all``). The changes of
    each Thing that has any, for the history; the statements sent do not grow
    with the Things."""

    fields = sorted((item for item in fields if item.field_type != "item"), key=follows)
    if not things or not fields:
        return {}
    await db.flush()
    loaded = await state.load(db, workspace_id, [thing.id for thing in things])
    defaults = {
        item.id: parse(item, item.default_value)
        for item in fields
        if item.default_value is not None
    }
    changes: dict[UUID, list[dict]] = {}
    sources: dict[UUID, set[UUID]] = {}
    for thing in things:
        classes = loaded[thing.id]
        for item in fields:
            found = classes.field(item.id)
            if found is None:
                continue
            if _field_value(classes, item) is None:
                value = _source_value(thing, classes, item) if follows(item) else None
                value = value or defaults.get(item.id)
                if value is None:
                    continue
                await _write(db, workspace_id, thing.id, classes, item, value)
                changes.setdefault(thing.id, []).append(_change(found[0], item, None, value.text))
            if not follows(item):
                sources.setdefault(thing.id, set()).add(item.id)
    await db.flush()
    for thing_id, handed_on in (await propagate_all(db, workspace_id, sources)).items():
        changes.setdefault(thing_id, []).extend(handed_on)
    return changes


async def propagate(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    field_ids: Iterable[UUID] = (),
    columns: Iterable[str] = (),
) -> list[dict]:
    """``propagate_all`` for one Thing: its changes."""

    changed = await propagate_all(
        db, workspace_id, {thing.id: set(field_ids)}, things={thing.id: thing}, columns=columns
    )
    return changed.get(thing.id, [])


async def propagate_all(
    db: AsyncSession,
    workspace_id: UUID,
    sources: Mapping[UUID, Collection[UUID]],
    *,
    things: Mapping[UUID, Thing] | None = None,
    columns: Iterable[str] = (),
) -> dict[UUID, list[dict]]:
    """Sources changed on Things: ``sources`` names each Thing's fields that
    did, ``columns`` the built-in ones that did on all of them (whose rows
    ``things`` then holds). Each field following one of them that applies to
    the Thing, and was not changed there by hand, takes the source's value
    now. The changes of each Thing that has any, for the history; the
    statements sent do not grow with the Things."""

    field_ids, columns = {i for ids in sources.values() for i in ids}, set(columns)
    if not sources or not (field_ids or columns):
        return {}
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
        return {}
    await db.flush()
    loaded = await state.load(db, workspace_id, sources)
    own = await _unfollowed_by_thing(db, workspace_id, sources)
    changes: dict[UUID, list[dict]] = {}
    for thing_id, changed in sources.items():
        classes = loaded[thing_id]
        for item in followers:
            if item.follows_column not in columns and item.follows_field_id not in changed:
                continue
            found = classes.field(item.id)
            if found is None or item.id in own[thing_id]:
                continue
            old = _field_value(classes, item)
            new = _source_value((things or {}).get(thing_id), classes, item)
            if (old.text if old else None) == (new.text if new else None):
                continue
            await _write(db, workspace_id, thing_id, classes, item, new)
            changes.setdefault(thing_id, []).append(
                _change(found[0], item, old.text if old else None, new.text if new else None)
            )
    await db.flush()
    return changes


# -- behind their sources ----------------------------------------------------------


@dataclass(frozen=True)
class Lag:
    """A field that holds another value on a Thing than what it follows there
    (``new``), with no mark of a change by hand."""

    thing: Thing
    cls: ThingClass
    item: ClassField
    # The field it follows and its class; None for a built-in column.
    source_class: ThingClass | None
    source_item: ClassField | None
    old: Value | None
    new: Value | None


async def lagging(
    db: AsyncSession, workspace_id: UUID, thing_ids: Collection[UUID] | None = None
) -> list[Lag]:
    """The workspace's fields that lag (``Lag``), or those of ``thing_ids``. An
    empty source beside a field that holds its default is no lag: a field takes
    its default where its source has nothing (``fill_applied_all``)."""

    followers = [
        (item, cls)
        for item, cls in (
            await db.execute(
                select(ClassField, ThingClass)
                .join(ThingClass, ClassField.class_id == ThingClass.id)
                .where(
                    ClassField.workspace_id == workspace_id,
                    or_(
                        ClassField.follows_field_id.is_not(None),
                        ClassField.follows_column.is_not(None),
                    ),
                )
                .order_by(ThingClass.name_key, ClassField.position, ClassField.id)
            )
        ).all()
    ]
    applied: dict[UUID, list[ClassField]] = {}
    for item, cls in followers:
        for thing_id in await _things_applied(db, workspace_id, cls):
            if thing_ids is None or thing_id in thing_ids:
                applied.setdefault(thing_id, []).append(item)
    found = []
    for batch in batches(sorted(applied)):
        things = await _things(db, workspace_id, batch)
        loaded = await state.load(db, workspace_id, batch, fresh=True)
        own = await _unfollowed_by_thing(db, workspace_id, batch)
        for thing_id in batch:
            classes = loaded[thing_id]
            for item in applied[thing_id]:
                carried = classes.field(item.id)
                if carried is None or item.id in own[thing_id]:
                    continue
                old = _field_value(classes, item)
                new = _source_value(things[thing_id], classes, item)
                if (old.text if old else None) == (new.text if new else None):
                    continue
                default = parse(item, item.default_value) if item.default_value else None
                if new is None and default is not None and old.text == default.text:
                    continue
                source = classes.field(item.follows_field_id) if item.follows_field_id else None
                found.append(
                    Lag(things[thing_id], carried[0], item, *(source or (None, None)), old, new)
                )
    return found


async def catch_up(
    db: AsyncSession, workspace_id: UUID, lags: Iterable[Lag]
) -> dict[UUID, list[dict]]:
    """Each of ``lags`` takes what it follows, as when its source changes. The
    changes of each Thing, for the history."""

    lags = list(lags)
    loaded = await state.load(db, workspace_id, {lag.thing.id for lag in lags})
    changes: dict[UUID, list[dict]] = {}
    for lag in lags:
        await _write(db, workspace_id, lag.thing.id, loaded[lag.thing.id], lag.item, lag.new)
        changes.setdefault(lag.thing.id, []).append(
            _change(
                lag.cls,
                lag.item,
                lag.old.text if lag.old else None,
                lag.new.text if lag.new else None,
            )
        )
    await db.flush()
    return changes
