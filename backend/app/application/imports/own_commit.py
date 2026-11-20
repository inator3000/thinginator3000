"""What Thinginator's own export becomes in a workspace.

Classes first, in a transaction of their own (``resolve_classes``): one with the
same name and the same fields (name and type in any case, unit to the letter, in
any order) is that class; any other gets a new one, under its name or, when the name is taken
by a class with other fields, with a number after it. The choice depends only on
the export and on what is there, so a run that carries on, or the same export
imported again, finds the classes it made instead of making more. Built-in
blocks work the same per field, and are the workspace's own: into a workspace
with Things, a part of another one brings only the fields its Things hold a
value in, not required, and no hidden fields. An empty workspace takes the fields
it does not have as they are, and the hidden ones if it never changed the block.

Then each Thing in its own transaction (``add_thing``), with its tags, files,
classes, values, slot and slot limits, its history as it was and one
``imported`` entry on top.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import count
from uuid import UUID

from inator_backend_kit import uuid7
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.classes import state as class_state
from app.application.imports import thing_commit
from app.application.imports.file_staging import StagedFile
from app.application.imports.own_export import (
    CLASS_NAME_MAX,
    FIELD_NAME_MAX,
    FIELDS_MAX,
    SOURCE,
    OwnBuiltin,
    OwnClass,
    OwnEntity,
    OwnExport,
    OwnField,
)
from app.application.imports.run_state import ImportJob, RunProgress
from app.application.thing_query.catalog import ref_key
from app.application.thing_query.sections import reserved_section
from app.application.things.builtin import BLOCKS, PURCHASE
from app.application.things.history import event
from db.models import (
    ClassField,
    MaintenanceSeries,
    Thing,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingSlotOverride,
    name_key,
    utc_now,
)


# 32 GB is not 32 MB, and 5 mW is not 5 MW: another unit, to the letter, is another
# field. Both sides are stripped where they are read.
def _signature(fields) -> set[tuple[str, str, str | None]]:
    return {(name_key(item.name), item.type, item.unit) for item in fields}


def _row_signature(row: ThingClass) -> set[tuple[str, str, str | None]]:
    return {(name_key(item.name), item.field_type, item.unit) for item in row.fields}


def numbered(name: str, attempt: int, limit: int) -> str:
    """``name``, then ``name (2)``, ``name (3)``, cut to fit ``limit``."""

    if attempt == 1:
        return name
    suffix = f" ({attempt})"
    return name[: limit - len(suffix)].rstrip() + suffix


# The classes here by ``ref_key``: each one's ``name_key`` and signature.
Taken = dict[str, tuple[str, set]]


def _taken(rows) -> Taken:
    return {ref_key(row.name): (row.name_key, _row_signature(row)) for row in rows}


def _decide(cls: OwnClass, taken: Taken) -> tuple[str, bool]:
    """The name ``cls`` goes by here and whether a class of that name is it.
    A name the search reads as another class's (``Node.js box`` beside ``Node
    js box``) is taken too: the search could not tell the two apart."""

    wanted = _signature(cls.fields)
    for attempt in count(1):
        name = numbered(cls.name, attempt, CLASS_NAME_MAX)
        if reserved_section(name) is not None:
            # A built-in section's name in the search: it comes under the next one.
            continue
        found = taken.get(ref_key(name))
        if found is None:
            return name, False
        if found == (name_key(name), wanted):
            return name, True
    raise AssertionError


async def _custom_classes(db: AsyncSession, workspace_id: UUID) -> list[ThingClass]:
    rows = await db.execute(
        select(ThingClass)
        .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))
        .options(selectinload(ThingClass.fields))
    )
    return list(rows.scalars())


def _block_of(key: str):
    return next(item for item in BLOCKS.values() if item.key.value == key)


async def _workspace_is_empty(db: AsyncSession, workspace_id: UUID) -> bool:
    found = await db.scalar(select(Thing.id).where(Thing.workspace_id == workspace_id).limit(1))
    return found is None


def _held_fields(export: OwnExport) -> set[str]:
    return {value.field_ref for entity in export.entities for value in entity.values}


def _hidden_columns(block, row: ThingClass | None, section: OwnBuiltin, empty: bool) -> list[str]:
    if row is not None or not empty:
        return []
    return [item.column for item in block.fields if item.column in section.hidden]


def _placed_fields(
    block,
    row: ThingClass | None,
    section: OwnBuiltin,
    empty: bool,
    held: set[str],
) -> list[tuple[OwnField, str, bool]]:
    """Each field of ``section`` the block takes: its name here, and whether it is new."""

    taken = {
        name_key(item.name): (item.field_type, item.unit)
        for item in (row.fields if row is not None else [])
    }
    # The Thing's own fields keep their names: a custom one cannot take one.
    reserved = {item.name.casefold() for item in block.fields} | {"currency"}
    placed: list[tuple[OwnField, str, bool]] = []
    for spec in section.fields:
        if not empty and spec.ref not in held:
            continue
        kind = (spec.type, spec.unit)
        for attempt in count(1):
            name = numbered(spec.name, attempt, FIELD_NAME_MAX)
            if name.casefold() not in reserved and taken.get(name_key(name), kind) == kind:
                break
        new = name_key(name) not in taken
        if new and len(taken) >= FIELDS_MAX:
            continue
        taken[name_key(name)] = kind
        placed.append((spec, name, new))
    return placed


async def preview_extra(db: AsyncSession, workspace_id: UUID, export: OwnExport) -> dict:
    """What the preview adds: each class to match or to create, under which name,
    and what changes in the workspace's built-in blocks."""

    existing = await _custom_classes(db, workspace_id)
    taken = _taken(existing)
    plan = []
    for cls in export.classes:
        name, matched = _decide(cls, taken)
        taken[ref_key(name)] = (name_key(name), _signature(cls.fields))
        plan.append({"exported_name": cls.name, "name": name, "matched": matched})
    empty = await _workspace_is_empty(db, workspace_id)
    held = _held_fields(export)
    rows = await class_state.builtin_rows(db, workspace_id)
    blocks = []
    for key, section in export.builtin.items():
        block = _block_of(key)
        row = rows.get(key)
        fields = [
            name for _spec, name, new in _placed_fields(block, row, section, empty, held) if new
        ]
        hidden = _hidden_columns(block, row, section, empty)
        if fields or hidden:
            names = {item.column: item.name for item in block.fields}
            blocks.append(
                {"block": block.name, "fields": fields, "hidden": [names[item] for item in hidden]}
            )
    return {"classes": plan, "builtin": blocks, "app_version": export.app_version}


@dataclass(frozen=True, slots=True)
class FieldTarget:
    id: UUID
    type: str
    # The class of this workspace it belongs to; a built-in block's row for a
    # custom field of the block.
    class_id: UUID
    block: str | None
    max_count: int | None


@dataclass
class ClassPlan:
    classes: dict[str, UUID] = field(default_factory=dict)
    fields: dict[str, FieldTarget] = field(default_factory=dict)
    # The classes that come under another name here, as a query names them
    # (``ref_key``): ``server`` → ``server_2`` for one that came as ``Server (2)``.
    renamed: dict[str, str] = field(default_factory=dict)
    # A class renamed off a built-in section's name (``details`` → ``details_2``)
    # owns only the paths of its own fields: ``details.manufacturer`` stays the section's.
    renamed_fields: dict[str, frozenset[str]] = field(default_factory=dict)


def _field_row(
    workspace_id: UUID,
    class_id: UUID,
    position: int,
    spec: OwnField,
    name: str | None = None,
    required: bool | None = None,
) -> ClassField:
    return ClassField(
        workspace_id=workspace_id,
        class_id=class_id,
        position=position,
        name=name or spec.name,
        field_type=spec.type,
        unit=spec.unit,
        required=spec.required if required is None else required,
        min_count=spec.min_count,
        max_count=spec.max_count,
        accepts=[],
    )


def _target(row: ClassField, class_id: UUID, block: str | None = None) -> FieldTarget:
    return FieldTarget(row.id, row.field_type, class_id, block, row.max_count)


async def _resolve_custom(
    db: AsyncSession, workspace_id: UUID, export: OwnExport, plan: ClassPlan, result: dict
) -> None:
    existing = await _custom_classes(db, workspace_id)
    by_key = {row.name_key: row for row in existing}
    taken = _taken(existing)
    created: list[tuple[OwnClass, dict[str, ClassField]]] = []
    # Where the export itself has two the search read as one, it found the
    # first: its lists keep meaning that one, whatever name it gets here.
    seen: set[str] = set()
    for cls in export.classes:
        name, matched = _decide(cls, taken)
        first = ref_key(cls.name) not in seen
        seen.add(ref_key(cls.name))
        if name != cls.name and first:
            plan.renamed[ref_key(cls.name)] = ref_key(name)
            if reserved_section(cls.name) is not None:
                plan.renamed_fields[ref_key(cls.name)] = frozenset(
                    ref_key(spec.name) for spec in cls.fields
                )
        if matched:
            row = by_key[name_key(name)]
            fields = {(name_key(item.name), item.field_type): item for item in row.fields}
            for spec in cls.fields:
                plan.fields[spec.ref] = _target(fields[(name_key(spec.name), spec.type)], row.id)
            plan.classes[cls.ref] = row.id
            continue
        row = ThingClass(workspace_id=workspace_id, name=name, description=cls.description)
        db.add(row)
        await db.flush()
        rows = {
            spec.ref: _field_row(workspace_id, row.id, position, spec)
            for position, spec in enumerate(cls.fields)
        }
        db.add_all(rows.values())
        await db.flush()
        for spec in cls.fields:
            plan.fields[spec.ref] = _target(rows[spec.ref], row.id)
        plan.classes[cls.ref] = row.id
        taken[ref_key(name)] = (name_key(name), _signature(cls.fields))
        by_key[name_key(name)] = row
        await db.refresh(row, ["fields"])
        created.append((cls, rows))
        result["classes_created"] += 1
    # A slot accepts classes that may come after it in the export.
    for cls, rows in created:
        for spec in cls.fields:
            accepted = [plan.classes[ref] for ref in spec.accepts_refs if ref in plan.classes]
            rows[spec.ref].set_accepts(accepted)


async def _resolve_block(
    db: AsyncSession,
    workspace_id: UUID,
    key: str,
    section: OwnBuiltin,
    plan: ClassPlan,
    empty: bool,
    held: set[str],
) -> None:
    block = _block_of(key)
    rows = await class_state.builtin_rows(db, workspace_id)
    row = rows.get(key)
    placed = _placed_fields(block, row, section, empty, held)
    hidden = _hidden_columns(block, row, section, empty)
    existing = {name_key(item.name): item for item in row.fields} if row is not None else {}
    position = max((item.position for item in existing.values()), default=-1) + 1
    if row is None:
        if not placed and not hidden:
            return
        row = ThingClass(
            workspace_id=workspace_id, name=block.name, builtin_key=key, hidden_columns=hidden
        )
        db.add(row)
        await db.flush()
    for spec, name, new in placed:
        if new:
            # A block is on every Thing: required, it would mark all those already here.
            existing[name_key(name)] = _field_row(
                workspace_id, row.id, position, spec, name, spec.required and empty
            )
            db.add(existing[name_key(name)])
            # The block changed: an editor that read it before cannot save over it.
            row.updated_at = utc_now()
            await db.flush()
            position += 1
        plan.fields[spec.ref] = _target(existing[name_key(name)], row.id, key)


async def resolve_classes(
    db: AsyncSession, workspace_id: UUID, export: OwnExport, result: dict
) -> ClassPlan:
    """Find or make what the export's classes and built-in fields are here. The
    caller holds the tree lock and commits."""

    plan = ClassPlan()
    await _resolve_custom(db, workspace_id, export, plan, result)
    # A run that carries on finds the classes it made: still made by this import.
    result["classes_matched"] = len(export.classes) - result["classes_created"]
    empty = await _workspace_is_empty(db, workspace_id)
    held = _held_fields(export)
    for key, section in export.builtin.items():
        await _resolve_block(db, workspace_id, key, section, plan, empty, held)
    return plan


async def _slot_for(
    db: AsyncSession, workspace_id: UUID, parent_id: UUID | None, entity: OwnEntity, plan: ClassPlan
) -> UUID | None:
    """The slot the Thing goes in: only one of a class its parent carries, with room."""

    target = plan.fields.get(entity.slot_ref)
    if target is None or target.type != "item":
        return None
    applied = await db.scalar(
        select(ThingClassLink.class_id).where(
            ThingClassLink.workspace_id == workspace_id,
            ThingClassLink.thing_id == parent_id,
            ThingClassLink.class_id == target.class_id,
        )
    )
    if applied is None:
        return None
    override = await db.get(
        ThingSlotOverride,
        {"thing_id": parent_id, "field_id": target.id},
    )
    high = override.max_count if override is not None else target.max_count
    if high is None:
        return target.id
    held = await db.scalar(
        select(func.count())
        .select_from(Thing)
        .where(
            Thing.workspace_id == workspace_id,
            Thing.parent_id == parent_id,
            Thing.slot_field_id == target.id,
        )
    )
    return target.id if held < high else None


def _add_classes(
    db: AsyncSession, workspace_id: UUID, entity: OwnEntity, thing: Thing, plan: ClassPlan
) -> set[UUID]:
    applied: set[UUID] = set()
    for position, ref in enumerate(entity.class_refs):
        class_id = plan.classes[ref]
        if class_id in applied:
            continue
        applied.add(class_id)
        db.add(
            ThingClassLink(
                workspace_id=workspace_id, thing_id=thing.id, class_id=class_id, position=position
            )
        )
    return applied


def _add_values(
    db: AsyncSession,
    workspace_id: UUID,
    entity: OwnEntity,
    thing: Thing,
    plan: ClassPlan,
    applied: set[UUID],
) -> int:
    """The Thing's values of fields it has here; how many it could not keep."""

    dropped = 0
    shown = {"details": entity.details_shown, "purchase": entity.purchase_shown}
    seen: set[UUID] = set()
    for value in entity.values:
        target = plan.fields.get(value.field_ref)
        usable = target is not None and (
            shown.get(target.block, False) if target.block else target.class_id in applied
        )
        if not usable or target.id in seen:
            dropped += 1
            continue
        seen.add(target.id)
        db.add(
            ThingFieldValue(
                workspace_id=workspace_id,
                thing_id=thing.id,
                field_id=target.id,
                text_value=value.text,
                number_value=value.number,
            )
        )
    for limit in entity.slot_limits:
        target = plan.fields[limit.field_ref]
        if target.class_id not in applied:
            dropped += 1
            continue
        if target.id in seen:
            continue
        seen.add(target.id)
        db.add(
            ThingSlotOverride(
                workspace_id=workspace_id,
                thing_id=thing.id,
                field_id=target.id,
                min_count=limit.min_count,
                max_count=limit.max_count,
            )
        )
    return dropped


async def add_thing(
    db: AsyncSession,
    job: ImportJob,
    entity: OwnEntity,
    asset_id: int | None,
    parent_id: UUID | None,
    stored: list[StagedFile],
    progress: RunProgress,
    plan: ClassPlan,
) -> None:
    """Add the Thing, with all it brings, and count it in the result."""

    workspace_id = job.workspace_id
    created_at = entity.created_at or utc_now()
    slot_id = await _slot_for(db, workspace_id, parent_id, entity, plan)
    if entity.slot_ref and slot_id is None:
        progress.warn("slot_left_out", f"{entity.name}: not put in its slot, it does not fit here")
    thing = Thing(
        workspace_id=workspace_id,
        parent_id=parent_id,
        slot_field_id=slot_id,
        asset_id=asset_id,
        import_ref=entity.import_ref,
        name=entity.name,
        notes=entity.notes,
        is_place=entity.is_place,
        status=entity.status,
        quantity=entity.quantity,
        manufacturer=entity.manufacturer,
        model=entity.model,
        serial_number=entity.serial_number,
        purchased_at=entity.purchased_at,
        price=entity.price,
        currency=entity.currency,
        vendor=entity.vendor,
        link=entity.link,
        warranty_until=entity.warranty_until,
        details_shown=entity.details_shown,
        purchase_shown=entity.purchase_shown,
        created_at=created_at,
    )
    # A value in a hidden block would count in totals with nobody seeing it.
    for block in BLOCKS.values():
        values = block.values(thing)
        if block is PURCHASE:
            # A currency alone is no purchase.
            values["currency"] = None
        if block.recorded(values):
            setattr(thing, block.flag, True)
    db.add(thing)
    await db.flush()

    await thing_commit.add_tags(db, job, entity, thing, progress)
    photos, documents = thing_commit.add_files(db, workspace_id, thing, stored)
    applied = _add_classes(db, workspace_id, entity, thing, plan)
    dropped = _add_values(db, workspace_id, entity, thing, plan, applied)
    if dropped:
        progress.warn("value_left_out", f"{entity.name}: {dropped} of its values left out")
    series = {}
    for row in entity.maintenance_series:
        added = MaintenanceSeries(
            workspace_id=workspace_id,
            thing_id=thing.id,
            title=row.title,
            notes=row.notes,
            cost=row.cost,
            currency=row.currency,
            every=row.every,
            unit=row.unit,
            anchor=row.anchor,
            starts_on=row.starts_on,
        )
        db.add(added)
        series[row.ref] = added
    if series:
        await db.flush()
    thing_commit.add_maintenance(
        db,
        workspace_id,
        thing,
        entity.maintenance,
        None,
        {ref: added.id for ref, added in series.items()},
    )
    saves: dict[str, UUID] = {}
    for entry in entity.events:
        save_id = None if entry.save is None else saves.setdefault(entry.save, uuid7())
        row = event(workspace_id, thing.id, entry.type, entry.payload, save_id)
        row.created_at = entry.at or created_at
        db.add(row)
    db.add(
        event(
            workspace_id,
            thing.id,
            "imported",
            {
                "source": SOURCE,
                "asset_id": asset_id,
                "from_asset_id": entity.asset_id if entity.asset_id != asset_id else None,
            },
        )
    )

    result = progress.result
    result["places" if entity.is_place else "things"] += 1
    result["photos"] += photos
    result["documents"] += documents
    result["history"] += len(entity.events)
    result["maintenance"] += len(entity.maintenance)
    result["stored_bytes"] += sum(item.stored_bytes for item in stored)
