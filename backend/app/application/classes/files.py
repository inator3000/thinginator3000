"""Classes → Export and Import: class definitions as a file (``ClassFileIn``).

Export writes the workspace's custom classes (all, or the chosen ones with
every class they refer to: a slot's accepted classes and the classes of the
fields theirs follow), never a Thing, a value or an id. Import reads such a
file into a workspace: a class whose key the workspace has is a conflict,
replaced, kept beside it under a free name, or skipped, as the person chose
from the preview. A reference (``accepts``, ``follows``) names a class of the
file; one outside it is refused, as the file would not hold together.

An import is one transaction under the workspace's tree lock, as every other
class save: a replaced class is saved as the class editor saves it (fields
matched by key keep their values, a field the file leaves out is deleted
with its values, in the history of the Things that had one), then every
field's source is checked on the workspace as the import leaves it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import builtin_fields, errors
from app.application.classes import commands, follow, queries, state
from app.application.thing_query.sections import reserved_section
from app.application.things import builtin, tree
from app.contracts.class_files import (
    CLASS_FILE_MAX_CLASSES,
    ClassConflict,
    ClassFileBuiltinIn,
    ClassFileBuiltinOut,
    ClassFileClassIn,
    ClassFileClassOut,
    ClassFileFieldIn,
    ClassFileFieldOut,
    ClassFileIn,
    ClassFileOut,
    ClassImportBuiltinOut,
    ClassImportConflictOut,
    ClassImportedOut,
    ClassImportIn,
    ClassImportNewOut,
    ClassImportPreviewOut,
)
from app.contracts.classes import ClassFieldIn, FieldSourceIn, FieldType, ref_key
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
    ``builtin_order``, the built-in classes' field order the workspace set."""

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
        while todo:
            cls = by_id[todo.pop()]
            if cls.id in chosen:
                continue
            chosen.add(cls.id)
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
        )

    out = [
        ClassFileClassOut(
            key=ref_key(cls.name),
            name=cls.name,
            description=cls.description,
            fields=[field_out(item) for item in cls.fields],
        )
        for cls in classes
        if cls.id in chosen
    ]
    orders = []
    if builtin_order:
        for spec in builtin_fields.BLOCK_SPECS:
            row = rows.get(spec.key)
            if row is None or not row.field_order:
                continue
            custom_keys = {str(item.id): ref_key(item.name) for item in row.fields}
            columns = {item.column: item.key for item in spec.fields}
            order = builtin_fields.order_of(spec, list(custom_keys), row.field_order)
            orders.append(
                ClassFileBuiltinOut(
                    block=spec.key,
                    order=[columns.get(entry) or custom_keys[entry] for entry in order],
                )
            )
    if len(out) > MAX_CLASSES:
        # Import would refuse the file.
        raise errors.class_export_too_many(len(out), MAX_CLASSES)
    return ClassFileOut(classes=out, builtin=orders or None)


# -- reading a file ------------------------------------------------------------


def _label(cls: ClassFileClassIn, spec: ClassFileFieldIn) -> str:
    return f"{cls.name} → {spec.name}"


def _split(reference: str) -> tuple[str, str]:
    head, _, tail = reference.partition(".")
    return head, tail


def _check_file(file: ClassFileIn) -> None:
    """References inside the file: a slot accepts classes of the file, a field
    follows a field of the file (or a built-in field) of its type that follows
    nothing itself."""

    classes = {cls.key: cls for cls in file.classes}
    for cls in file.classes:
        for spec in cls.fields:
            for key in spec.accepts:
                if key not in classes:
                    raise errors.class_file_outside(_label(cls, spec), key, "accepts")
            if spec.follows is None:
                continue
            head, tail = _split(spec.follows)
            if not tail:
                raise errors.class_file_reference(
                    _label(cls, spec), spec.follows, "write it as class.field"
                )
            if head in SECTIONS:
                column = _column_of(SECTIONS[head], tail)
                if column is not None:
                    source = FieldSourceIn(column=column)
                    _column_fits(cls, spec, source)
                # A built-in class's custom field is the workspace's: checked there.
                continue
            source_cls = classes.get(head)
            if source_cls is None:
                raise errors.class_file_outside(_label(cls, spec), spec.follows, "follows")
            source = next((item for item in source_cls.fields if item.key == tail), None)
            if source is None:
                raise errors.class_file_reference(
                    _label(cls, spec), spec.follows, f"{source_cls.name} has no field {tail}"
                )
            if source is spec:
                raise errors.field_source_invalid(_label(cls, spec), "itself")
            if source.type is FieldType.ITEM or source.type is not spec.type:
                raise errors.field_source_invalid(_label(cls, spec), "another type")
            if source.follows is not None:
                raise errors.field_source_invalid(_label(cls, spec), "a field that follows another")


def _column_fits(cls: ClassFileClassIn, spec: ClassFileFieldIn, source: FieldSourceIn) -> None:
    column = source.column or ""
    found = next((i for i in builtin_fields.every_field() if i.column == column), None)
    if found is None or follow.COLUMN_FIELD_TYPES.get(found.type) != spec.type.value:
        raise errors.field_source_invalid(
            _label(cls, spec), "a date" if found and found.type == "date" else "another type"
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


@dataclass
class _Plan:
    file: ClassFileIn
    existing: dict[str, ThingClass]
    rows: dict[str, ThingClass]
    conflicts: list[ClassFileClassIn] = field(default_factory=list)
    keep_both_names: dict[str, str] = field(default_factory=dict)


async def _plan(db: AsyncSession, workspace_id: UUID, file: ClassFileIn) -> _Plan:
    if len(file.classes) > MAX_CLASSES:
        raise errors.class_file_too_many(len(file.classes), MAX_CLASSES)
    _check_file(file)
    existing = {ref_key(cls.name): cls for cls in await _custom_classes(db, workspace_id)}
    for cls in file.classes:
        section = reserved_section(cls.name)
        if section is not None:
            raise errors.class_name_reserved(section)
    plan = _Plan(file, existing, await state.builtin_rows(db, workspace_id))
    for cls in file.classes:
        for spec in cls.fields:
            head, tail = _split(spec.follows or "")
            if head in SECTIONS and _column_of(SECTIONS[head], tail) is None:
                _block_field(plan, cls, spec)
    plan.conflicts = [cls for cls in file.classes if cls.key in existing]
    taken = set(existing) | {cls.key for cls in file.classes}
    for cls in plan.conflicts:
        name = _free_name(cls.name, taken)
        taken.add(ref_key(name))
        plan.keep_both_names[cls.key] = name
    return plan


def _builtin_order(
    plan: _Plan, entry: ClassFileBuiltinIn
) -> tuple[builtin_fields.BuiltinBlockSpec, list[str], list[str]]:
    """The block's order as stored (columns, custom field ids) and the file's
    entries the workspace has no field for."""

    spec = builtin_fields.BLOCK_SPEC[entry.block.value]
    row = plan.rows.get(spec.key)
    custom = {ref_key(item.name): str(item.id) for item in (row.fields if row else [])}
    stored, unknown = [], []
    for key in entry.order:
        found = _column_of(spec, key) or custom.get(key)
        (stored if found else unknown).append(found or key)
    return spec, stored, unknown


async def preview_import(
    file: ClassFileIn, workspace: OperationContext, db: AsyncSession
) -> ClassImportPreviewOut:
    """What importing ``file`` would do: the classes it adds, and those whose
    key the workspace has, each with what Replace and Keep both would do."""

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
                name=builtin_fields.BLOCK_SPEC[entry.block.value].name,
                unknown=_builtin_order(plan, entry)[2],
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
                    workspace_id=workspace_id, name=name, description=source.description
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
                )
                for spec in target.source.fields
            ]
            if target.how == ClassConflict.REPLACE.value:
                target.cls.name = target.source.name
                target.cls.description = target.source.description
                target.cls.updated_at = utc_now()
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

        # What each field follows, then each source checked on the workspace
        # as the import leaves it (``commands.check_sources``).
        for target, specs in written:
            for position, spec in enumerate(target.source.fields):
                item = target.fields[spec.key]
                source = _source(plan, targets, target.source, spec)
                item.follows_field_id = source.field_id if source else None
                item.follows_column = source.column if source else None
                specs[position] = specs[position].model_copy(
                    update={"id": item.id, "follows": source}
                )
        await db.flush()
        for target, specs in written:
            await commands.check_sources(db, workspace_id, specs, target.cls.fields)

        blocks = []
        if payload.builtin_order:
            for entry in file.builtin:
                spec, stored, _unknown = _builtin_order(plan, entry)
                row = await builtin.own_row(db, workspace_id, builtin.BLOCKS[entry.block])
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
        )
        await uow.commit()
        return result


def _source(
    plan: _Plan,
    targets: dict[str, _Target],
    cls: ClassFileClassIn,
    spec: ClassFileFieldIn,
) -> FieldSourceIn | None:
    """The source ``spec`` follows, as the workspace has it after the import."""

    if spec.follows is None:
        return None
    head, tail = _split(spec.follows)
    if head in SECTIONS:
        column = _column_of(SECTIONS[head], tail)
        if column is not None:
            return FieldSourceIn(column=column)
        found = _block_field(plan, cls, spec)
        return FieldSourceIn(field_id=found.id)
    target = targets[head]
    found = target.fields.get(tail)
    if found is None:
        # Only a skipped class can lack it: the workspace's stayed as it was.
        raise errors.class_file_reference(
            _label(cls, spec),
            spec.follows,
            f"{target.cls.name} is skipped, and this workspace's has no field {tail}",
        )
    return FieldSourceIn(field_id=found.id)


def _block_field(plan: _Plan, cls: ClassFileClassIn, spec: ClassFileFieldIn) -> ClassField:
    """The custom field of a built-in class ``spec`` follows (``purchase.<key>``):
    the workspace's, the file has none."""

    head, tail = _split(spec.follows or "")
    row = plan.rows.get(head)
    found = next((item for item in (row.fields if row else []) if ref_key(item.name) == tail), None)
    if found is None:
        raise errors.class_file_reference(
            _label(cls, spec),
            spec.follows or "",
            f"this workspace's {SECTIONS[head].name} has no field {tail}",
        )
    return found
