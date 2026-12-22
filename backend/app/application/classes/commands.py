"""Creating, editing and deleting classes.

Renaming, reordering and adding fields is free. Deleting a field archives its
values (``things.archive``; or drops them with ``discard_values``) and takes
the Things out of its slots (they stay inside); changing the type of a field
in use keeps each value that reads as the new type, and is refused while one
does not unless the save says ``archive_unconverted`` (that one is archived);
deleting a class Things carry needs ``detach``. A field added, or a type
changed, takes back the archived values that read as it. What a change does to Things is in their history. A save replaces
the class the editor read, never one saved meanwhile.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes import follow, lineage, queries, state
from app.application.classes import values as field_values
from app.application.classes.values import Value
from app.application.thing_query.sections import reserved_section
from app.application.things import (
    archive,
    auto_names,
    class_links,
    presenters,
    slot_queries,
    slots,
    tree,
)
from app.application.things.history import event
from app.contracts import name_templates
from app.contracts.classes import (
    ClassDeletedOut,
    ClassFieldIn,
    ClassIn,
    ClassOut,
    ClassUpdateIn,
    ref_key,
)
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ClassField,
    ClassFieldAccept,
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingSlotOverride,
    name_key,
    utc_now,
)


async def _name_free(
    db: AsyncSession, workspace_id: UUID, name: str, own_id: UUID | None = None
) -> None:
    # ``details.x`` and ``purchase.x`` are the built-in sections in the search.
    section = reserved_section(name)
    if section is not None:
        raise errors.class_name_reserved(section)
    rows = await db.execute(
        select(ThingClass.id, ThingClass.name).where(
            ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None)
        )
    )
    others = [other for class_id, other in rows if class_id != own_id]
    if any(name_key(other) == name_key(name) for other in others):
        raise errors.class_name_taken()
    # The search names a class by ``ref_key``: one that reads as another's
    # would find that one's Things.
    alike = next((other for other in others if ref_key(other) == ref_key(name)), None)
    if alike is not None:
        raise errors.class_name_taken(alike)


async def check_lineage(
    db: AsyncSession,
    workspace_id: UUID,
    class_id: UUID | None,
    parent_id: UUID | None,
    field_names: Sequence[str],
) -> list[ClassField]:
    """``parent_id`` as the class's parent (``lineage.check_parent``), and no
    field of its own (``field_names``) or of a class extending it named as
    one of a class it would extend (nor its own as one of a class extending
    it). The fields it has from the classes it extends, root first."""

    tree = await lineage.parents(db, workspace_id)
    lineage.check_parent(tree, class_id, parent_id)
    after = {**tree}
    if class_id is not None:
        after[class_id] = parent_id
    above = lineage.ancestors(after, class_id) if class_id is not None else []
    if class_id is None and parent_id is not None:
        above = [parent_id, *lineage.ancestors(after, parent_id)]
    below = lineage.descendants(after, class_id) if class_id is not None else set()
    # Fresh: a class an import made has its fields added since it was read.
    related = await state.classes_by_id(db, workspace_id, [*above, *below], fresh=True)
    names = {i: [item.name for item in related[i].fields] for i in [*above, *below]}
    lineage.check_names(field_names, [(related[i], names[i]) for i in [*above, *below]])
    # Nor may a class extending it share one with a class it now extends:
    # NVMe (under SSD) has Cells, and SSD moves under Flash, which has Cells.
    for i in below:
        lineage.check_names(names[i], [(related[j], names[j]) for j in above])
    return [item for i in reversed(above) for item in related[i].fields]


async def _accepted_classes_exist(
    db: AsyncSession, workspace_id: UUID, fields: list[ClassFieldIn], own_id: UUID | None
) -> None:
    wanted = {class_id for item in fields for class_id in item.accepts_class_ids} - {own_id}
    if not wanted:
        return
    found = set(
        (
            await db.execute(
                select(ThingClass.id).where(
                    ThingClass.workspace_id == workspace_id,
                    ThingClass.builtin_key.is_(None),
                    ThingClass.id.in_(wanted),
                )
            )
        ).scalars()
    )
    if found != wanted:
        raise errors.accepts_class_not_found()


def instant(value: datetime | None) -> datetime | None:
    # SQLite hands back naive datetimes; they were written in UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def check_unchanged(updated_at: datetime | None, read: datetime | None) -> None:
    """Refuse a save of a class whose ``updated_at`` is no longer the one the
    editor read: it would put back the fields as they were, deleting one
    added meanwhile with its values. The caller holds the tree lock."""

    if instant(updated_at) != instant(read):
        raise errors.class_stale()


def write_field(item: ClassField, spec: ClassFieldIn, position: int) -> None:
    item.position = position
    item.name = spec.name
    item.field_type = spec.type.value
    item.unit = spec.unit
    item.required = spec.required
    item.min_count = spec.min
    item.max_count = spec.max
    item.set_accepts(spec.accepts_class_ids)
    item.options = list(spec.options) if spec.type.value == "choice" else None
    # Stored as the field stores a value: ``2.50`` is ``2.5``.
    default = spec.default
    renamed = {old.casefold(): new for old, new in spec.option_renames.items()}
    if default is not None and default.casefold() in renamed:
        # A default that was the renamed option is the new one.
        default = renamed[default.casefold()]
    item.default_value = follow.parse(item, default).text if default is not None else None
    item.follows_field_id = spec.follows.field_id if spec.follows else None
    item.follows_column = spec.follows.column if spec.follows else None


async def check_sources(
    db: AsyncSession,
    workspace_id: UUID,
    fields: list[ClassFieldIn],
    existing: Sequence[ClassField] = (),
) -> None:
    """What each field follows or copies from is a source it may take, judged
    on the class as this save leaves it (``existing``: its fields now): a
    field the save deletes is no source, a field of the save is the type and
    follows what the save says, and no field both follows and is followed.
    A field others follow keeps its type (``follow.check_source``). Values
    are copied, like a field is followed, from a field of the workspace (of
    this class or another) or a built-in field: from another class only the
    Things that have it get a value (``follow.fill_field``)."""

    saved = {spec.id: spec for spec in fields if spec.id is not None}
    removed = {item.id for item in existing} - set(saved)
    for spec in fields:
        for source in (spec.follows, spec.copy_values_from):
            if source is None:
                continue
            if source.field_id is not None and source.field_id in removed:
                raise errors.field_source_invalid(spec.name, "no such field")
            await follow.check_source(
                db,
                workspace_id,
                spec.name,
                spec.type.value,
                spec.id,
                source,
                saved=saved,
                # A copy takes values: from a field that follows another too.
                following=source is spec.follows,
            )
    await follow.check_followers(db, workspace_id, fields, removed)


async def fill_fields(
    db: AsyncSession, workspace_id: UUID, cls: ThingClass, written: list[tuple]
) -> None:
    """After a save: copy values into the empty fields that asked for them, and
    the default into the empty ones that asked for it (``follow.fill_field``);
    then a saved field that follows a new source from this save keeps
    following only where it is empty or holds that source's value
    (``follow.start_following``). ``written``: (field, spec, what it followed
    before the save, ``None`` for a new field)."""

    for item, spec, followed in written:
        fill_default = spec.fill_empty and item.default_value is not None
        if spec.copy_values_from is not None or fill_default:
            filled = await follow.fill_field(
                db, workspace_id, cls, item, spec.copy_values_from, fill_default
            )
            # A follower of another class may name them (in the background).
            await auto_names.mark_stale(db, workspace_id, filled)
        source = (item.follows_field_id, item.follows_column)
        if followed is not None and follow.follows(item) and source != followed:
            await follow.start_following(db, workspace_id, cls, item)


async def flush_name(db: AsyncSession) -> None:
    try:
        async with db.begin_nested():
            await db.flush()
    except IntegrityError:
        # Another request took the name first.
        raise errors.class_name_taken() from None


async def _result(db: AsyncSession, workspace_id: UUID, class_id: UUID) -> ClassOut:
    cls = (
        await db.execute(
            select(ThingClass)
            .options(selectinload(ThingClass.fields))
            .where(ThingClass.id == class_id, ThingClass.workspace_id == workspace_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    (out,) = await queries.present(db, workspace_id, [cls])
    return ClassOut.model_validate(out)


async def create_class(
    payload: ClassIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ClassOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        if any(spec.id is not None for spec in payload.fields):
            raise errors.class_field_unknown()
        await _name_free(db, workspace_id, payload.name)
        if payload.parent_id is not None or any(spec.accepts_class_ids for spec in payload.fields):
            # A class deleted meanwhile clears the slots that ask for it (and
            # re-parents the classes extending it) under this lock; without
            # it, one deleted after the checks below fails the foreign key
            # with a 500 instead of a 404, and a chain re-parented meanwhile
            # could pass the depth check.
            await tree.lock_tree(db, workspace_id)
        await _accepted_classes_exist(db, workspace_id, payload.fields, None)
        inherited = await check_lineage(
            db, workspace_id, None, payload.parent_id, [spec.name for spec in payload.fields]
        )
        await check_sources(db, workspace_id, payload.fields)
        cls = ThingClass(
            workspace_id=workspace_id,
            name=payload.name,
            description=payload.description,
            name_template=checked_template(payload.name_template, payload.fields, inherited),
            counted=payload.counted,
            parent_id=payload.parent_id,
        )
        db.add(cls)
        await flush_name(db)
        for position, spec in enumerate(payload.fields):
            item = ClassField(workspace_id=workspace_id, class_id=cls.id, accepts=[])
            write_field(item, spec, position)
            db.add(item)
        await db.flush()
        result = await _result(db, workspace_id, cls.id)
        await uow.commit()
        return result


async def update_class(
    class_id: UUID,
    payload: ClassUpdateIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ClassOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        # Slots may empty: the same lock as every other slot change, and as
        # every other save of the class, so two cannot both pass the check.
        await tree.lock_tree(db, workspace_id)
        cls = await class_links.owned_class(db, workspace_id, class_id)
        check_unchanged(cls.updated_at, payload.updated_at)
        await _name_free(db, workspace_id, payload.name, cls.id)
        await _accepted_classes_exist(db, workspace_id, payload.fields, cls.id)
        parent_id = payload.parent_id if "parent_id" in payload.model_fields_set else cls.parent_id
        inherited = await check_lineage(
            db, workspace_id, cls.id, parent_id, [spec.name for spec in payload.fields]
        )
        if parent_id != cls.parent_id and not payload.confirm_parent_change:
            carrying = await _carrying(db, workspace_id, cls.id)
            if carrying:
                raise errors.class_parent_change_unconfirmed(len(carrying))
        await check_sources(db, workspace_id, payload.fields, cls.fields)
        template = kept_template(cls, payload, inherited)
        await replace_fields(
            db,
            workspace_id,
            cls,
            payload.fields,
            archive_unconverted=payload.archive_unconverted,
            discard_values=payload.discard_values,
        )
        cls.name = payload.name
        cls.description = payload.description
        cls.name_template = template
        if "counted" in payload.model_fields_set:
            cls.counted = payload.counted
        if parent_id != cls.parent_id:
            await reparent(db, workspace_id, cls, parent_id)
        # Its name, template or fields may rename the Things it names.
        await auto_names.mark_class_stale(db, workspace_id, [cls.id])
        cls.updated_at = utc_now()
        await flush_name(db)
        result = await _result(db, workspace_id, cls.id)
        await uow.commit()
        return result


async def _carrying(db: AsyncSession, workspace_id: UUID, class_id: UUID) -> list[UUID]:
    """The Things carrying the class, as their own or through a class that
    extends it."""

    return list(
        (
            await db.execute(
                select(ThingClassLink.thing_id).where(
                    ThingClassLink.workspace_id == workspace_id,
                    ThingClassLink.class_id == class_id,
                )
            )
        ).scalars()
    )


async def reparent(
    db: AsyncSession, workspace_id: UUID, cls: ThingClass, parent_id: UUID | None
) -> None:
    """``cls`` extends ``parent_id`` from now on: every Thing carrying it (or a
    class extending it) carries the new chain, as a class change would: the
    classes it no longer extends are taken off it, their values archived."""

    cls.parent_id = parent_id
    await db.flush()
    thing_ids = await _carrying(db, workspace_id, cls.id)
    await class_links.sync_inherited(db, workspace_id, thing_ids, "parent_changed")
    await archive.stamp(db, workspace_id, thing_ids)
    await auto_names.mark_stale(db, workspace_id, thing_ids)


def checked_template(
    template: str | None, fields: list[ClassFieldIn], inherited: Sequence[ClassField] = ()
) -> str | None:
    """``template`` as sent, refused if a token names nothing ``fields`` (or
    the fields from the classes it extends, ``inherited``) has."""

    if template is None:
        return None
    unknown = name_templates.unknown_tokens(
        template, name_templates.field_names([*inherited, *fields])
    )
    if unknown:
        raise errors.class_name_template_unknown(unknown)
    return template


def kept_template(
    cls: ThingClass, payload: ClassUpdateIn, inherited: Sequence[ClassField] = ()
) -> str | None:
    """The template a ``PUT`` leaves the class with: the one sent (checked)
    or, left out, the class's own; either way a token naming a field this
    save renames names it by its new name."""

    sent = "name_template" in payload.model_fields_set
    template = payload.name_template if sent else cls.name_template
    if template is None:
        return None
    new_names = {name_templates.token_key(spec.name) for spec in payload.fields}
    old_names = {item.id: item.name for item in cls.fields}
    renamed = {
        old_names[spec.id]: spec.name
        for spec in payload.fields
        if spec.id in old_names
        and old_names[spec.id] != spec.name
        and name_templates.token_key(old_names[spec.id]) not in new_names
    }
    template = name_templates.rename_tokens(template, renamed)
    return checked_template(template, payload.fields, inherited) if sent else template


async def replace_fields(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    fields: list[ClassFieldIn],
    *,
    archive_unconverted: bool = False,
    discard_values: bool = False,
) -> None:
    """Make ``fields`` the class's fields, in order (see ``ClassFieldIn.id``),
    then bring back archived values that read as a field, copy values and
    fill defaults where a field asks for it. The caller holds the tree lock:
    it counts the values and slots in use, and checked the fields' sources
    (``check_sources``). ``archive_unconverted``: a value a field's new type
    (or a choice's list) cannot hold is archived, not refused.
    ``discard_values``: a deleted field's values go, and so do its archived
    ones, instead of being archived."""

    existing = {item.id: item for item in cls.fields}
    kept = {spec.id for spec in fields if spec.id is not None}
    if not kept <= existing.keys():
        raise errors.class_field_unknown()
    usage = await slot_queries.field_usage(db, workspace_id, list(existing))
    fullest = await slot_queries.fullest_slots(db, workspace_id, list(existing))
    rewrites: list[tuple[ThingFieldValue, str, Value, ClassFieldIn]] = []
    unconverted: list[tuple[ClassField, ClassFieldIn, list[ThingFieldValue]]] = []
    for spec in fields:
        if spec.id is None:
            continue
        item = existing[spec.id]
        values_count, slotted_count = usage[item.id]
        retyped = spec.type.value != item.field_type
        # A slot in use keeps its type, and so does a field with values that
        # would become a slot (or a slot's values a field). Any other field's
        # values are read as its new type below: refused (or, agreed, archived)
        # are only those that do not read so.
        if retyped and (
            slotted_count or (values_count and "item" in (spec.type.value, item.field_type))
        ):
            raise errors.class_field_type_in_use(item.name, values_count, slotted_count)
        if values_count and (retyped or spec.type.value == "choice"):
            converted, left = await _values_as(
                db, workspace_id, item, spec, values_count, archive_unconverted
            )
            rewrites += [(row, old, value, spec) for row, old, value in converted]
            if left:
                unconverted.append((item, spec, left))
        # Like a fill past the max, a max below what a Thing holds is refused.
        most = fullest.get(item.id, 0)
        if spec.type.value == "item" and spec.max is not None and most > spec.max:
            raise errors.slot_max_below_count(item.name, spec.max, most)

    removed = [item for field_id, item in existing.items() if field_id not in kept]
    if removed:
        await _remove_fields(db, workspace_id, cls, removed, discard_values)
    await _archive_unconverted(db, workspace_id, cls, unconverted)
    await _rewrite(db, workspace_id, cls, existing, rewrites)

    written = []
    for position, spec in enumerate(fields):
        followed = None
        if spec.id is None:
            item = ClassField(workspace_id=workspace_id, class_id=cls.id, accepts=[])
            db.add(item)
        else:
            item = existing[spec.id]
            followed = (item.follows_field_id, item.follows_column)
            if item.field_type == "item" and spec.type.value != "item":
                await db.execute(
                    delete(ThingSlotOverride).where(
                        ThingSlotOverride.workspace_id == workspace_id,
                        ThingSlotOverride.field_id == item.id,
                    )
                )
        write_field(item, spec, position)
        written.append((item, spec, followed))
    await db.flush()
    # The new fields join the class's list (a view, loaded before they were added).
    await db.refresh(cls, ["fields"])
    # Archived values first: a value the Thing had beats a default or a copy.
    await archive.restore_matching(db, workspace_id, cls, None, "field_added")
    await fill_fields(db, workspace_id, cls, written)


async def _archive_unconverted(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    unconverted: list[tuple[ClassField, ClassFieldIn, list[ThingFieldValue]]],
) -> None:
    """Archive the values a save's new types (or lists) cannot hold, and drop
    them from their fields: one ``values_archived`` entry per Thing."""

    by_thing: dict[UUID, dict[str, list]] = {}
    for item, spec, rows in unconverted:
        reason = "type_changed" if spec.type.value != item.field_type else "option_removed"
        texts = [(row.thing_id, row.field_id, archive.stored_text(row)) for row in rows]
        kept = await archive.archive_rows(db, workspace_id, cls, {item.id: item}, texts, reason)
        for thing_id, archived in kept.items():
            by_thing.setdefault(thing_id, {}).setdefault(reason, []).extend(archived)
        for row in rows:
            await db.delete(row)
    for thing_id, reasons in by_thing.items():
        for reason, archived in reasons.items():
            db.add(
                event(
                    workspace_id,
                    thing_id,
                    "values_archived",
                    archive.archived_payload(cls, archived, reason),
                )
            )
    await archive.stamp(db, workspace_id, by_thing)
    await db.flush()


async def _rewrite(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    existing: dict[UUID, ClassField],
    rewrites: list[tuple[ThingFieldValue, str, Value, ClassFieldIn]],
) -> None:
    """Store the values a save carried into a field's new type or renamed
    option, each in its Thing's history (``type_changed``, ``option_renamed``)
    and stamping its ``updated_at``, like any change of a value."""

    if not rewrites:
        return
    by_thing: dict[UUID, dict[str, list[dict]]] = {}
    for row, was, value, spec in rewrites:
        row.text_value = value.text if value.number is None else None
        row.number_value = value.number
        old_type = existing[row.field_id].field_type
        retyped = old_type != spec.type.value
        reason = "type_changed" if retyped else "option_renamed"
        change = {
            "class": presenters.class_ref(cls),
            "field": spec.name,
            # How History reads each side: "true" as Yes, a date as dates are written.
            "type": spec.type.value,
            "from": was,
            "to": value.text,
        }
        if retyped:
            change["from_type"] = old_type
        by_thing.setdefault(row.thing_id, {}).setdefault(reason, []).append(change)
    for thing_id, reasons in by_thing.items():
        for reason, changes in reasons.items():
            db.add(
                event(
                    workspace_id, thing_id, "fields_changed", {"changes": changes, "reason": reason}
                )
            )
    await db.execute(
        update(Thing)
        .where(Thing.workspace_id == workspace_id, Thing.id.in_(list(by_thing)))
        .values(updated_at=utc_now())
    )


async def _values_as(
    db: AsyncSession,
    workspace_id: UUID,
    item: ClassField,
    spec: ClassFieldIn,
    values_count: int,
    archive_unconverted: bool = False,
) -> tuple[list[tuple[ThingFieldValue, str, Value]], list[ThingFieldValue]]:
    """The values of ``item`` (each with its text now) as the save leaves it, for a field whose type
    changes or a choice whose list may: each value that reads as the new type
    is kept so (``2026-11-29`` becomes a date, a yes Yes as text). One that
    does not refuses the save with how many there are; for a choice that
    keeps its type, an option left out of the list that Things hold
    (``option_renames`` carries a renamed one's values along). With
    ``archive_unconverted`` those are not refused but answered, to archive."""

    shape = field_values.FieldShape(item.id, item.name, spec.type.value, list(spec.options))
    rows = list(
        (
            await db.execute(
                select(ThingFieldValue).where(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.field_id == item.id,
                )
            )
        ).scalars()
    )
    old_type = item.field_type
    renames = {old.casefold(): new for old, new in spec.option_renames.items()}
    out: list[tuple[ThingFieldValue, str, Value]] = []
    left: list[ThingFieldValue] = []
    unconverted = 0
    left_out: dict[str, int] = {}
    for row in rows:
        text = (
            state.number_text(row.number_value)
            if old_type == "number" and row.number_value is not None
            else row.text_value
        )
        if text is None:
            continue
        was = text
        if old_type == "choice" and shape.field_type == "choice":
            text = renames.get(text.casefold(), text)
        value = field_values.converted(text, old_type, shape)
        if value is None:
            left.append(row)
            unconverted += 1
            if old_type == "choice" and shape.field_type == "choice":
                left_out[text] = left_out.get(text, 0) + 1
            continue
        if value.text != row.text_value or value.number != row.number_value:
            out.append((row, was, value))
    if archive_unconverted:
        return out, left
    if left_out:
        option, count = next(iter(left_out.items()))
        raise errors.class_option_in_use(item.name, option, count, sum(left_out.values()))
    if unconverted:
        raise errors.class_field_type_in_use(
            item.name, values_count, 0, unconverted, shape.field_type
        )
    return out, []


async def _remove_fields(
    db: AsyncSession,
    workspace_id: UUID,
    cls: ThingClass,
    removed: list[ClassField],
    discard_values: bool = False,
) -> None:
    """Delete ``removed``: the Things in their slots leave them, their values
    are archived (``discard_values``: dropped, with the archived values of
    fields of their names)."""

    field_ids = [item.id for item in removed]
    by_id = {item.id: item for item in removed}
    await slots.clear_slots_of_fields(
        db, workspace_id, [(cls, item) for item in removed], "field_removed"
    )
    archived: dict[UUID, list] = {}
    if discard_values:
        await archive.forget(db, workspace_id, cls, [item.name for item in removed])
    else:
        archived = await archive.archive_values(db, workspace_id, cls, removed, "field_deleted")
    dropped: dict[UUID, list[str]] = {}
    for thing_id, field_id in await slot_queries.things_with_values(db, workspace_id, field_ids):
        dropped.setdefault(thing_id, []).append(by_id[field_id].name)
    for thing_id, names in dropped.items():
        kept = sorted(item.field for item in archived.get(thing_id, []))
        # Gone for good: those not archived (as ``class_removed`` counts them).
        lost = sorted(name for name in names if name not in kept)
        payload = {"class": presenters.class_ref(cls), "dropped_values": lost}
        if kept:
            payload["archived_values"] = kept
        db.add(event(workspace_id, thing_id, "class_fields_removed", payload))
    await archive.stamp(db, workspace_id, list(dropped))
    # Values and slot overrides go with the fields (ON DELETE CASCADE).
    await db.execute(
        delete(ClassField).where(
            ClassField.workspace_id == workspace_id, ClassField.id.in_(field_ids)
        ),
        execution_options={"synchronize_session": False},
    )
    for item in removed:
        for row in item.accepts:
            db.expunge(row)
        db.expunge(item)
    await db.flush()


async def delete_class(
    class_id: UUID,
    detach: bool,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    expected_things: int | None = None,
    discard_values: bool = False,
) -> ClassDeletedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        cls = await class_links.owned_class(db, workspace_id, class_id)
        if discard_values:
            await archive.forget(db, workspace_id, cls)
        thing_ids = list(
            (
                await db.execute(
                    select(ThingClassLink.thing_id).where(
                        ThingClassLink.workspace_id == workspace_id,
                        ThingClassLink.class_id == cls.id,
                    )
                )
            ).scalars()
        )
        if thing_ids and not detach:
            raise errors.class_in_use(len(thing_ids))
        # Detached from as many Things as the person was shown, or none.
        if detach and expected_things is not None and expected_things != len(thing_ids):
            raise errors.class_use_changed(len(thing_ids))
        # Named by the class, they are named by their next one (in the background).
        await auto_names.mark_stale(db, workspace_id, thing_ids)
        # The classes extending it extend its parent now; the Things given it
        # keep the classes it extends, as their own.
        await db.execute(
            update(ThingClass)
            .where(ThingClass.workspace_id == workspace_id, ThingClass.parent_id == cls.id)
            .values(parent_id=cls.parent_id),
            execution_options={"synchronize_session": False},
        )
        extends = await lineage.parents(db, workspace_id)
        above = lineage.ancestors(extends, cls.id)
        if above:
            own = select(ThingClassLink.thing_id).where(
                ThingClassLink.workspace_id == workspace_id,
                ThingClassLink.class_id == cls.id,
                ThingClassLink.inherited.is_(False),
            )
            await db.execute(
                update(ThingClassLink)
                .where(
                    ThingClassLink.workspace_id == workspace_id,
                    ThingClassLink.class_id.in_(above),
                    ThingClassLink.thing_id.in_(own),
                )
                .values(inherited=False),
                execution_options={"synchronize_session": False},
            )
        for thing_id in thing_ids:
            await class_links.unlink_class(
                db, workspace_id, thing_id, cls, "class_deleted", keep_values=not discard_values
            )
        # Its archived values are matched by its name from now on.
        await archive.class_deleted(db, workspace_id, cls)
        # What it brought goes unless another class still brings it (a class
        # it extends stays on the Things it was given, as theirs).
        await class_links.sync_inherited(db, workspace_id, thing_ids)
        # Slots that asked for this class keep their other classes; asking
        # for none, they take anything.
        await db.execute(
            delete(ClassFieldAccept).where(
                ClassFieldAccept.workspace_id == workspace_id, ClassFieldAccept.class_id == cls.id
            ),
            execution_options={"synchronize_session": False},
        )
        await db.flush()
        await db.execute(
            delete(ThingClass).where(
                ThingClass.workspace_id == workspace_id, ThingClass.id == cls.id
            ),
            execution_options={"synchronize_session": False},
        )
        for item in cls.fields:
            for row in item.accepts:
                db.expunge(row)
            db.expunge(item)
        db.expunge(cls)
        result = ClassDeletedOut(ok=True, detached_things=len(thing_ids))
        await uow.commit()
        return result
