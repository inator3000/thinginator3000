"""Classes → Export and Import: class definitions as a file (``ClassFileIn``).

Export writes the workspace's custom classes (all, or the chosen ones with
every class they refer to: a slot's accepted classes and the classes of the
fields theirs follow), never a Thing, a value or an id. Import reads such a
file into a workspace: a class whose key the workspace has is a conflict,
replaced, kept beside it under a free name, or skipped, as the person chose
from the preview. A reference (``accepts``, ``follows``) names a class of the
file; one outside it is refused, as the file would not hold together.

With the built-in classes (``builtin``), the file carries the custom fields
the workspace added to each and the order of its fields. Import adds each
such field the workspace's class lacks, unless the person skips it; one it has
(by key, of the type) stays as it is, and one it cannot take (a field of that
name of another type) is skipped. Then the order applies to the fields the
class has. A field following one that is skipped is refused, as a field
following a skipped class's field the workspace's lacks.

An import is one transaction under the workspace's tree lock, as every other
class save: a replaced class is saved as the class editor saves it (fields
matched by key keep their values, a field the file leaves out is deleted
with its values, in the history of the Things that had one), then every
field's source is checked on the workspace as the import leaves it.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import builtin_fields, errors
from app.application.classes import commands, follow, queries, state
from app.application.thing_query.sections import reserved_section
from app.application.things import auto_names, builtin, tree
from app.contracts.class_files import (
    CLASS_FILE_MAX_CLASSES,
    BuiltinFieldChoice,
    BuiltinFieldState,
    ClassConflict,
    ClassFileBuiltinIn,
    ClassFileBuiltinOut,
    ClassFileClassIn,
    ClassFileClassOut,
    ClassFileFieldIn,
    ClassFileFieldOut,
    ClassFileIn,
    ClassFileOut,
    ClassImportBuiltinFieldOut,
    ClassImportBuiltinOut,
    ClassImportConflictOut,
    ClassImportedOut,
    ClassImportFieldAddedOut,
    ClassImportIn,
    ClassImportNewOut,
    ClassImportPreviewOut,
)
from app.contracts.classes import (
    CLASS_FIELDS_MAX,
    ClassFieldIn,
    FieldSourceIn,
    FieldType,
    ref_key,
)
from app.contracts.things import BuiltinBlock
from app.ports.persistence import UnitOfWorkFactory
from db.models import ClassField, ThingClass, utc_now

# The search's built-in sections: ``purchase.price`` is no class's field.
SECTIONS = {spec.key: spec for spec in builtin_fields.BLOCK_SPECS}
NAME_MAX = 120
# The most classes a file holds, written and read alike.
MAX_CLASSES = CLASS_FILE_MAX_CLASSES


async def _custom_classes(db: AsyncSession, workspace_id: UUID) -> list[ThingClass]:
    return list(
        (
            await db.execute(
                select(ThingClass)
                .options(selectinload(ThingClass.fields))
                .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))
                .order_by(ThingClass.name_key, ThingClass.id)
                .execution_options(populate_existing=True)
            )
        ).scalars()
    )


def _block_of(column: str) -> builtin_fields.BuiltinBlockSpec:
    return next(spec for spec in builtin_fields.BLOCK_SPECS if spec.field(column))


def _column_key(column: str) -> str:
    spec = next(item for item in builtin_fields.every_field() if item.column == column)
    return spec.key


def _column_of(block: builtin_fields.BuiltinBlockSpec, key: str) -> str | None:
    """The block's column the search names ``key`` (or its column's name)."""

    folded = key.casefold()
    for item in block.fields:
        if folded in (item.key, item.column, *item.aliases):
            return item.column
    return None


# -- export --------------------------------------------------------------------


async def export_classes(
    class_ids: list[UUID], builtin_order: bool, workspace: OperationContext, db: AsyncSession
) -> ClassFileOut:
    """The workspace's custom classes as a file: ``class_ids`` (none: all of
    them) and the classes they refer to, in the Classes page's order; with
    ``builtin_order``, the built-in classes as the workspace changed them: the
    custom fields it added (and the classes those follow a field of) and the
    order of their fields."""

    workspace_id = workspace.workspace_id
    classes = await _custom_classes(db, workspace_id)
    by_id = {cls.id: cls for cls in classes}
    owner = {item.id: cls for cls in classes for item in cls.fields}
    rows = await state.builtin_rows(db, workspace_id)
    block_fields = {item.id: key for key, row in rows.items() for item in row.fields}
    block_items = {item.id: item for row in rows.values() for item in row.fields}

    chosen = set(by_id)
    if class_ids:
        if not set(class_ids) <= by_id.keys():
            # Another workspace's class answers like one that never existed.
            raise errors.class_not_found()
        chosen, todo = set(), list(dict.fromkeys(class_ids))
        if builtin_order:
            # The built-in classes' fields go too: the classes they follow a field of.
            todo.extend(
                owner[item.follows_field_id].id
                for row in rows.values()
                for item in row.fields
                if item.follows_field_id in owner
            )
        while todo:
            cls = by_id[todo.pop()]
            if cls.id in chosen:
                continue
            chosen.add(cls.id)
            # The class it extends goes with it.
            if cls.parent_id in by_id:
                todo.append(cls.parent_id)
            for item in cls.fields:
                todo.extend(i for i in item.accepts_class_ids if i in by_id)
                if item.follows_field_id in owner:
                    todo.append(owner[item.follows_field_id].id)

    names = {item.id: item.name for cls in classes for item in cls.fields}

    def follows(item: ClassField) -> str | None:
        if item.follows_column is not None:
            block = _block_of(item.follows_column)
            return f"{block.key}.{_column_key(item.follows_column)}"
        source = item.follows_field_id
        if source in owner:
            return f"{ref_key(owner[source].name)}.{ref_key(names[source])}"
        if source in block_fields:
            return f"{block_fields[source]}.{ref_key(block_items[source].name)}"
        return None

    def field_out(item: ClassField) -> ClassFileFieldOut:
        slot = item.field_type == FieldType.ITEM
        return ClassFileFieldOut(
            key=ref_key(item.name),
            name=item.name,
            type=FieldType(item.field_type),
            unit=item.unit,
            required=True if item.required else None,
            min=item.min_count if slot and item.min_count else None,
            max=item.max_count if slot else None,
            accepts=[ref_key(by_id[i].name) for i in item.accepts_class_ids if i in by_id] or None,
            default=item.default_value,
            follows=follows(item),
            options=list(item.options or []) if item.field_type == FieldType.CHOICE else None,
        )

    out = [
        ClassFileClassOut(
            key=ref_key(cls.name),
            name=cls.name,
            description=cls.description,
            name_template=cls.name_template,
            fields=[field_out(item) for item in cls.fields],
            extends=ref_key(by_id[cls.parent_id].name) if cls.parent_id in by_id else None,
            counted=True if cls.counted else None,
        )
        for cls in classes
        if cls.id in chosen
    ]
    orders = []
    if builtin_order:
        for spec in builtin_fields.BLOCK_SPECS:
            row = rows.get(spec.key)
            if row is None or not (row.field_order or row.fields):
                continue
            custom_keys = {str(item.id): ref_key(item.name) for item in row.fields}
            columns = {item.column: item.key for item in spec.fields}
            order = builtin_fields.order_of(spec, list(custom_keys), row.field_order)
            orders.append(
                ClassFileBuiltinOut(
                    block=spec.key,
                    fields=[field_out(item) for item in row.fields] or None,
                    order=[
                        columns.get(entry) or custom_keys[entry]
                        for entry in order
                        if entry in columns or entry in custom_keys
                    ],
                )
            )
    if len(out) > MAX_CLASSES:
        # Import would refuse the file.
        raise errors.class_export_too_many(len(out), MAX_CLASSES)
    # A built-in class's fields are version 2, a choice's options 3: a
    # Thinginator that reads only the lower ones says so by name instead of
    # refusing the key it does not know.
    written = [item for cls in out for item in cls.fields]
    written += [item for row in orders for item in row.fields or ()]
    if any(item.counted for item in out):
        version = 5
    elif any(item.extends for item in out):
        version = 4
    elif any(item.options for item in written):
        version = 3
    else:
        version = 2 if any(item.fields for item in orders) else 1
    return ClassFileOut(version=version, classes=out, builtin=orders or None)


# -- reading a file ------------------------------------------------------------


def _label(owner: str, spec: ClassFileFieldIn) -> str:
    return f"{owner} → {spec.name}"


def _holders(file: ClassFileIn) -> list[tuple[str, list[ClassFileFieldIn]]]:
    """Each class of the file, and each built-in class it carries fields of:
    its name and its fields."""

    return [(cls.name, cls.fields) for cls in file.classes] + [
        (SECTIONS[entry.block.value].name, entry.fields) for entry in file.builtin
    ]


def _split(reference: str) -> tuple[str, str]:
    head, _, tail = reference.partition(".")
    return head, tail


def _check_file(file: ClassFileIn) -> None:
    """References inside the file: a slot accepts classes of the file, a field
    (a class's or a built-in class's) follows a field of the file (or a
    built-in field) of its type that follows nothing itself."""

    classes = {cls.key: cls for cls in file.classes}
    carried = {entry.block.value: entry.fields for entry in file.builtin}
    for cls in file.classes:
        if cls.extends is not None and cls.extends == cls.key:
            raise errors.class_parent_loop()
    for cls in file.classes:
        for spec in cls.fields:
            for key in spec.accepts:
                if key not in classes:
                    raise errors.class_file_outside(_label(cls.name, spec), key, "accepts")
    for owner, fields in _holders(file):
        for spec in fields:
            if spec.follows is None:
                continue
            label = _label(owner, spec)
            head, tail = _split(spec.follows)
            if not tail:
                raise errors.class_file_reference(label, spec.follows, "write it as class.field")
            if head in SECTIONS:
                column = _column_of(SECTIONS[head], tail)
                if column is not None:
                    _column_fits(label, spec, FieldSourceIn(column=column))
                    continue
                source = next((item for item in carried.get(head, []) if item.key == tail), None)
                if source is None:
                    # A built-in class's custom field the file does not carry
                    # is the workspace's: checked there.
                    continue
            else:
                source_cls = classes.get(head)
                if source_cls is None:
                    raise errors.class_file_outside(label, spec.follows, "follows")
                source = next((item for item in source_cls.fields if item.key == tail), None)
                if source is None:
                    raise errors.class_file_reference(
                        label, spec.follows, f"{source_cls.name} has no field {tail}"
                    )
            if source is spec:
                raise errors.field_source_invalid(label, "itself")
            if source.type is FieldType.ITEM or source.type is not spec.type:
                raise errors.field_source_invalid(label, "another type")
            if source.follows is not None:
                raise errors.field_source_invalid(label, "a field that follows another")


def _column_fits(label: str, spec: ClassFileFieldIn, source: FieldSourceIn) -> None:
    column = source.column or ""
    found = next((i for i in builtin_fields.every_field() if i.column == column), None)
    if found is None or follow.COLUMN_FIELD_TYPES.get(found.type) != spec.type.value:
        raise errors.field_source_invalid(
            label, "a date" if found and found.type == "date" else "another type"
        )


def _free_name(name: str, taken: set[str]) -> str:
    """``name`` with the first number after it (``Server 2``) whose key no
    class has."""

    number = 2
    while True:
        suffix = f" {number}"
        candidate = f"{name[: NAME_MAX - len(suffix)].rstrip()}{suffix}"
        if ref_key(candidate) not in taken:
            return candidate
        number += 1


# A type as a reason names it: "Details has a number field Colour".
TYPE_WORDS = {
    "text": "a text",
    "number": "a number",
    "url": "a web address",
    "item": "a slot",
    "date": "a date",
    "choice": "a choice",
    "boolean": "a yes/no",
    "money": "a price",
}


@dataclass
class _Field:
    """A built-in class's field in the file, as the workspace's class stands."""

    spec: ClassFileFieldIn
    state: BuiltinFieldState
    # Why a clash cannot be added.
    reason: str | None = None


def _field_state(
    block: builtin_fields.BuiltinBlockSpec, row: ThingClass | None, spec: ClassFileFieldIn
) -> _Field:
    """Here (the class has a field of its key and type, a choice with every
    option of the file's), a clash (one of its key, or one of its own fields
    of its name, of another type or a choice without them; or the
    price's currency, a name no field takes, as the class editor says) or new."""

    mine = next(
        (item for item in (row.fields if row else []) if ref_key(item.name) == spec.key), None
    )
    if mine is not None:
        if mine.field_type == spec.type.value:
            have = {option.casefold() for option in mine.options or ()}
            missing = [option for option in spec.options if option.casefold() not in have]
            if not missing:
                return _Field(spec, BuiltinFieldState.HERE)
            # Its values would name options this one has not.
            return _Field(
                spec,
                BuiltinFieldState.CLASH,
                f"{block.name} has a choice field {mine.name} without {', '.join(missing)}",
            )
        kind = TYPE_WORDS.get(mine.field_type, mine.field_type)
        return _Field(spec, BuiltinFieldState.CLASH, f"{block.name} has {kind} field {mine.name}")
    folded = spec.name.casefold()
    own = next((item for item in block.fields if item.name.casefold() == folded), None)
    if own is not None:
        if follow.COLUMN_FIELD_TYPES.get(own.type) == spec.type.value:
            return _Field(spec, BuiltinFieldState.HERE)
        return _Field(
            spec,
            BuiltinFieldState.CLASH,
            f"{block.name} has a field of its own named {own.name}, {TYPE_WORDS[own.type]}",
        )
    if folded == "currency":
        return _Field(
            spec, BuiltinFieldState.CLASH, "Currency goes with the price: no field takes its name"
        )
    return _Field(spec, BuiltinFieldState.NEW)


def _fields_states(
    block: builtin_fields.BuiltinBlockSpec,
    row: ThingClass | None,
    specs: list[ClassFileFieldIn],
) -> dict[str, _Field]:
    """Each of the file's fields of a built-in class, by key: here, new or a
    clash, and a new one past what the class takes (its fields and the new
    ones before it, ``CLASS_FIELDS_MAX`` at most) is a clash too, whatever is
    skipped before it: the class editor could save neither the class nor its
    export be read back."""

    room = CLASS_FIELDS_MAX - len(row.fields if row else [])
    states = {}
    for spec in specs:
        found = _field_state(block, row, spec)
        if found.state is BuiltinFieldState.NEW:
            if room <= 0:
                found = _Field(
                    spec,
                    BuiltinFieldState.CLASH,
                    f"{block.name} takes {CLASS_FIELDS_MAX} fields at most: it is full before this one",
                )
            room -= 1
        states[spec.key] = found
    return states


@dataclass
class _Plan:
    file: ClassFileIn
    existing: dict[str, ThingClass]
    rows: dict[str, ThingClass]
    conflicts: list[ClassFileClassIn] = field(default_factory=list)
    keep_both_names: dict[str, str] = field(default_factory=dict)
    # Each built-in class's fields in the file, by block and key.
    fields: dict[str, dict[str, _Field]] = field(default_factory=dict)


async def _plan(db: AsyncSession, workspace_id: UUID, file: ClassFileIn) -> _Plan:
    _check_file(file)
    existing = {ref_key(cls.name): cls for cls in await _custom_classes(db, workspace_id)}
    for cls in file.classes:
        section = reserved_section(cls.name)
        if section is not None:
            raise errors.class_name_reserved(section)
    plan = _Plan(file, existing, await state.builtin_rows(db, workspace_id))
    for entry in file.builtin:
        block = SECTIONS[entry.block.value]
        row = plan.rows.get(block.key)
        plan.fields[block.key] = _fields_states(block, row, entry.fields)
    for owner, fields in _holders(file):
        for spec in fields:
            head, tail = _split(spec.follows or "")
            if (
                head in SECTIONS
                and _column_of(SECTIONS[head], tail) is None
                and tail not in plan.fields.get(head, {})
            ):
                _block_field(plan, owner, spec)
    keys = {cls.key for cls in file.classes}
    for cls in file.classes:
        if cls.extends is not None and cls.extends not in keys and cls.extends not in existing:
            raise errors.class_file_outside(cls.name, cls.extends, "extends")
    plan.conflicts = [cls for cls in file.classes if cls.key in existing]
    taken = set(existing) | {cls.key for cls in file.classes}
    for cls in plan.conflicts:
        name = _free_name(cls.name, taken)
        taken.add(ref_key(name))
        plan.keep_both_names[cls.key] = name
    return plan


def _builtin_order(
    entry: ClassFileBuiltinIn, row: ThingClass | None, carried: Collection[str] = ()
) -> tuple[builtin_fields.BuiltinBlockSpec, list[str], list[str]]:
    """The block's order as stored (columns, the ids of ``row``'s custom
    fields) and the file's entries neither ``row`` nor the file (``carried``,
    the keys of its fields) has a field for."""

    spec = builtin_fields.BLOCK_SPEC[entry.block.value]
    custom = {ref_key(item.name): str(item.id) for item in (row.fields if row else [])}
    stored, unknown = [], []
    for key in entry.order:
        found = _column_of(spec, key) or custom.get(key)
        if found:
            stored.append(found)
        elif key not in carried:
            unknown.append(key)
    return spec, stored, unknown


async def preview_import(
    file: ClassFileIn, workspace: OperationContext, db: AsyncSession
) -> ClassImportPreviewOut:
    """What importing ``file`` would do: the classes it adds, those whose key
    the workspace has, each with what Replace and Keep both would do, and the
    built-in classes' fields, each here, new or a clash."""

    workspace_id = workspace.workspace_id
    plan = await _plan(db, workspace_id, file)
    counts = await queries.things_counts(
        db, workspace_id, [plan.existing[cls.key].id for cls in plan.conflicts]
    )
    conflicts = []
    for cls in plan.conflicts:
        mine = plan.existing[cls.key]
        keys = {item.key for item in cls.fields}
        conflicts.append(
            ClassImportConflictOut(
                key=cls.key,
                name=cls.name,
                existing_id=mine.id,
                existing_name=mine.name,
                things_count=counts[mine.id],
                keep_both_name=plan.keep_both_names[cls.key],
                replace_drops=[item.name for item in mine.fields if ref_key(item.name) not in keys],
                updated_at=commands.instant(mine.updated_at),
            )
        )
    return ClassImportPreviewOut(
        create=[
            ClassImportNewOut(key=cls.key, name=cls.name)
            for cls in file.classes
            if cls.key not in plan.existing
        ],
        conflicts=conflicts,
        builtin=[
            ClassImportBuiltinOut(
                block=entry.block,
                name=SECTIONS[entry.block.value].name,
                fields=[
                    ClassImportBuiltinFieldOut(
                        key=item.spec.key,
                        name=item.spec.name,
                        type=item.spec.type,
                        state=item.state,
                        reason=item.reason,
                    )
                    for item in plan.fields[entry.block.value].values()
                ],
                unknown=_builtin_order(
                    entry, plan.rows.get(entry.block.value), plan.fields[entry.block.value]
                )[2],
            )
            for entry in file.builtin
        ],
    )


# -- import --------------------------------------------------------------------


@dataclass
class _Target:
    source: ClassFileClassIn
    cls: ThingClass
    # ``create``, ``keep_both``, ``replace`` or ``skip``.
    how: str
    fields: dict[str, ClassField] = field(default_factory=dict)


async def import_classes(
    payload: ClassImportIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ClassImportedOut:
    workspace_id = workspace.workspace_id
    file = payload.file
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        plan = await _plan(db, workspace_id, file)
        unresolved = [cls.name for cls in plan.conflicts if cls.key not in payload.resolutions]
        if unresolved:
            raise errors.class_import_unresolved(unresolved)
        # Each choice was made for the class the preview showed.
        changed = [
            cls.name
            for cls in plan.conflicts
            if commands.instant(plan.existing[cls.key].updated_at)
            != commands.instant(payload.resolutions[cls.key].updated_at)
        ]
        if changed:
            raise errors.class_import_changed(changed)
        adding = _adding(plan, payload)

        targets: dict[str, _Target] = {}
        new: list[ThingClass] = []
        for source in file.classes:
            how = (
                payload.resolutions[source.key].choice.value
                if source.key in plan.existing
                else "create"
            )
            if how in ("create", ClassConflict.KEEP_BOTH.value):
                name = plan.keep_both_names.get(source.key, source.name)
                cls = ThingClass(
                    workspace_id=workspace_id,
                    name=name,
                    description=source.description,
                    name_template=source.name_template,
                    counted=source.counted,
                )
                new.append(cls)
            else:
                cls = plan.existing[source.key]
            targets[source.key] = _Target(source, cls, how)
        db.add_all(new)
        await commands.flush_name(db)

        # Fields, every class's, so that the references below have ids.
        written: list[tuple[_Target, list[ClassFieldIn]]] = []
        for target in targets.values():
            if target.how == ClassConflict.SKIP.value:
                target.fields = {ref_key(item.name): item for item in target.cls.fields}
                continue
            replacing = target.how == ClassConflict.REPLACE.value
            mine = {ref_key(item.name): item.id for item in target.cls.fields} if replacing else {}
            specs = [
                ClassFieldIn(
                    id=mine.get(spec.key),
                    name=spec.name,
                    type=spec.type,
                    unit=spec.unit,
                    required=spec.required,
                    min=spec.min,
                    max=spec.max,
                    accepts_class_ids=[targets[key].cls.id for key in spec.accepts],
                    default=spec.default,
                    options=spec.options,
                )
                for spec in target.source.fields
            ]
            if target.how == ClassConflict.REPLACE.value:
                target.cls.name = target.source.name
                target.cls.description = target.source.description
                target.cls.name_template = target.source.name_template
                target.cls.counted = target.source.counted
                target.cls.updated_at = utc_now()
                await auto_names.mark_class_stale(db, workspace_id, [target.cls.id])
                await commands.replace_fields(db, workspace_id, target.cls, specs)
            else:
                items = []
                for position, spec in enumerate(specs):
                    item = ClassField(workspace_id=workspace_id, class_id=target.cls.id, accepts=[])
                    commands.write_field(item, spec, position)
                    items.append(item)
                db.add_all(items)
            written.append((target, specs))
        await commands.flush_name(db)
        for target, _specs in written:
            await db.refresh(target.cls, ["fields"])
            target.fields = {ref_key(item.name): item for item in target.cls.fields}

        # The built-in classes' fields to add, after the fields they have.
        added: list[tuple[str, ClassFileFieldIn, ClassField]] = []
        for key, specs in adding.items():
            row = await builtin.own_row(db, workspace_id, builtin.BLOCKS[BuiltinBlock(key)])
            start = max((item.position for item in row.fields), default=-1) + 1
            for offset, spec in enumerate(specs):
                item = ClassField(workspace_id=workspace_id, class_id=row.id, accepts=[])
                commands.write_field(item, _block_spec(spec), start + offset)
                added.append((key, spec, item))
            row.updated_at = utc_now()
        db.add_all([item for _key, _spec, item in added])
        await db.flush()
        block_fields = {
            key: {ref_key(item.name): item for item in row.fields}
            for key, row in (await state.builtin_rows(db, workspace_id)).items()
        }

        await _set_parents(db, workspace_id, plan, targets)

        # What each field follows, then each source checked on the workspace
        # as the import leaves it (``commands.check_sources``).
        for target, specs in written:
            for position, spec in enumerate(target.source.fields):
                item = target.fields[spec.key]
                source = _source(plan, targets, block_fields, target.source.name, spec)
                item.follows_field_id = source.field_id if source else None
                item.follows_column = source.column if source else None
                specs[position] = specs[position].model_copy(
                    update={"id": item.id, "follows": source}
                )
        block_specs = []
        for key, spec, item in added:
            source = _source(plan, targets, block_fields, SECTIONS[key].name, spec)
            item.follows_field_id = source.field_id if source else None
            item.follows_column = source.column if source else None
            block_specs.append(
                _block_spec(spec).model_copy(update={"id": item.id, "follows": source})
            )
        await db.flush()
        for target, specs in written:
            await commands.check_sources(db, workspace_id, specs, target.cls.fields)
        await commands.check_sources(
            db, workspace_id, block_specs, [item for _key, _spec, item in added]
        )

        # The file's order, for the fields each built-in class has now.
        blocks = []
        if payload.builtin_order:
            for entry in file.builtin:
                row = await builtin.own_row(db, workspace_id, builtin.BLOCKS[entry.block])
                spec, stored, _unknown = _builtin_order(entry, row)
                ids = [str(item.id) for item in row.fields]
                row.field_order = builtin_fields.order_of(spec, ids, stored)
                row.updated_at = utc_now()
                blocks.append(entry.block)
        await db.flush()

        def out(how: tuple[str, ...]) -> list[ClassImportNewOut]:
            return [
                ClassImportNewOut(key=ref_key(t.cls.name), name=t.cls.name)
                for t in targets.values()
                if t.how in how
            ]

        result = ClassImportedOut(
            created=out(("create", ClassConflict.KEEP_BOTH.value)),
            replaced=out((ClassConflict.REPLACE.value,)),
            skipped=[t.cls.name for t in targets.values() if t.how == ClassConflict.SKIP.value],
            builtin=blocks,
            added_fields=[
                ClassImportFieldAddedOut(block=BuiltinBlock(key), key=spec.key, name=item.name)
                for key, spec, item in added
            ],
        )
        await uow.commit()
        return result


async def _set_parents(
    db: AsyncSession, workspace_id: UUID, plan: _Plan, targets: dict[str, _Target]
) -> None:
    """The class each added or replaced class extends (``extends``): one of the
    file, else the workspace's of that key, parents first; checked as the
    class editor checks a save (``commands.check_lineage``). A replaced class
    whose parent changes moves its Things' values as the editor's change would."""

    def depth(key: str) -> int:
        seen = 0
        current = targets.get(key)
        while current is not None and current.source.extends in targets and seen < len(targets):
            seen += 1
            current = targets[current.source.extends]
        return seen

    # The file's parents first, all of them, then each class checked against
    # that end state: a file re-parenting one class may make room for
    # another's fields.
    moved: list[_Target] = []
    kept: list[_Target] = []
    for key in sorted(targets, key=depth):
        target = targets[key]
        if target.how == ClassConflict.SKIP.value:
            continue
        wanted = target.source.extends
        parent = None
        if wanted is not None:
            found = targets.get(wanted)
            parent = found.cls if found is not None else plan.existing.get(wanted)
            if parent is None:
                raise errors.class_file_outside(target.source.name, wanted, "extends")
        parent_id = parent.id if parent is not None else None
        kept.append(target)
        if parent_id != target.cls.parent_id:
            target.cls.parent_id = parent_id
            moved.append(target)
    await db.flush()
    for target in kept:
        # Its fields as the file left them, checked as the editor checks a
        # save, even when the parent stays.
        await commands.check_lineage(
            db,
            workspace_id,
            target.cls.id,
            target.cls.parent_id,
            [item.name for item in target.cls.fields],
        )
    for target in moved:
        if target.how == ClassConflict.REPLACE.value:
            # Its Things take the new chain, as the editor's change would.
            await commands.reparent(db, workspace_id, target.cls, target.cls.parent_id)


def _adding(plan: _Plan, payload: ClassImportIn) -> dict[str, list[ClassFileFieldIn]]:
    """The fields to add to each built-in class: every new one the person did
    not skip. Add for one that cannot be added is refused: the preview did not
    offer it, or the class changed since."""

    adding: dict[str, list[ClassFileFieldIn]] = {}
    refused = []
    for entry in plan.file.builtin:
        choices = payload.builtin_fields.get(entry.block, {})
        owner = SECTIONS[entry.block.value].name
        for key, item in plan.fields[entry.block.value].items():
            choice = choices.get(key)
            if item.state is BuiltinFieldState.CLASH and choice is BuiltinFieldChoice.ADD:
                refused.append(f"{_label(owner, item.spec)} ({item.reason})")
            elif item.state is BuiltinFieldState.NEW and choice is not BuiltinFieldChoice.SKIP:
                adding.setdefault(entry.block.value, []).append(item.spec)
    if refused:
        raise errors.class_import_fields_changed(refused)
    return adding


def _block_spec(spec: ClassFileFieldIn) -> ClassFieldIn:
    """A built-in class's field of the file as the class editor saves it (what
    it follows is set once every field has an id)."""

    return ClassFieldIn(
        name=spec.name,
        type=spec.type,
        unit=spec.unit,
        required=spec.required,
        default=spec.default,
        options=spec.options,
    )


def _source(
    plan: _Plan,
    targets: dict[str, _Target],
    block_fields: dict[str, dict[str, ClassField]],
    owner: str,
    spec: ClassFileFieldIn,
) -> FieldSourceIn | None:
    """The source ``spec`` (a field of ``owner``) follows, as the workspace has
    it after the import (``block_fields``: the built-in classes' by key)."""

    if spec.follows is None:
        return None
    head, tail = _split(spec.follows)
    if head in SECTIONS:
        column = _column_of(SECTIONS[head], tail)
        if column is not None:
            return FieldSourceIn(column=column)
        found = block_fields.get(head, {}).get(tail)
        if found is None:
            # The file's field was skipped, as a skipped class's: refused.
            carried = plan.fields.get(head, {}).get(tail)
            block = SECTIONS[head].name
            raise errors.class_file_reference(
                _label(owner, spec),
                spec.follows,
                f"{_label(block, carried.spec)} is skipped, and this workspace's {block} "
                f"has no field {tail}"
                if carried
                else f"this workspace's {block} has no field {tail}",
            )
        return FieldSourceIn(field_id=found.id)
    target = targets[head]
    found = target.fields.get(tail)
    if found is None:
        # Only a skipped class can lack it: the workspace's stayed as it was.
        raise errors.class_file_reference(
            _label(owner, spec),
            spec.follows,
            f"{target.cls.name} is skipped, and this workspace's has no field {tail}",
        )
    return FieldSourceIn(field_id=found.id)


def _block_field(plan: _Plan, owner: str, spec: ClassFileFieldIn) -> ClassField:
    """The custom field of a built-in class ``spec`` follows (``purchase.<key>``):
    the workspace's, the file has none."""

    head, tail = _split(spec.follows or "")
    row = plan.rows.get(head)
    found = next((item for item in (row.fields if row else []) if ref_key(item.name) == tail), None)
    if found is None:
        raise errors.class_file_reference(
            _label(owner, spec),
            spec.follows or "",
            f"this workspace's {SECTIONS[head].name} has no field {tail}",
        )
    return found
