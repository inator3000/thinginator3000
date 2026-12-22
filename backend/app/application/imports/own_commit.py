"""What Thinginator's own export becomes in a workspace.

Classes first, in a transaction of their own (``resolve_classes``). A class of
the export is the workspace's class of the same name (``name_key``), whatever
fields either has: the fields both have (the search's name, the type and the
unit to the letter) are the same field, and each one the workspace's class
lacks is added to it. One of a name the workspace has no class of is made under
its name. Only a name the search would read as another (``Node.js box`` beside
``Node js box``, or a built-in section's) gets a number after it. Built-in
blocks are the workspace's own: into a workspace with Things, a part of another
one brings only the fields its Things hold a value in, not required, and no
hidden fields. An empty workspace takes the fields it does not have as they
are, and the hidden ones if it never changed the block; there a starter class
nobody changed gives way to the export's class of its name, and the export's
default classes for new Things are the workspace's if it has none.

What the import would add (a class, a field of a class or of a block) is the
preview's ``additions``; the start says, for each, ``add`` (the default),
``skip`` (its values are left out) or ``extras``: a field of one class of its
own, Imported extras, that every Thing holding a value in one of its fields
gets. A field the workspace's class has with another type or unit (or as a
choice without all of the export's options), or one its class has no room
for, cannot be added: it goes to Imported extras unless
skipped. A slot accepting a class that is not added accepts it no more.

A field the import makes has the default and follows what it did in the export
(``_link_sources``); one that goes to Imported extras has neither, as that
class is one for the Things of several. A field that is here already keeps its
own. A Thing's value changed by hand there follows no more here either; where
the field here follows something else than in the export (or the export does
not say), a value that differs from its source's is taken for such a one.

The choices are kept on the import with the class Imported extras became, and
the rest depends only on the export and on what is there, so a run that
carries on, or the same export imported again, finds what it made instead of
making more.

Then each Thing in its own transaction (``add_thing``), with its tags, files,
classes, values, slot and slot limits, its history as it was and one
``imported`` entry on top.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from itertools import count
from uuid import UUID

from inator_backend_kit import uuid7
from inator_backend_kit.errors import ConflictError, NotFoundError
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application.classes import commands as class_commands
from app.application.classes import follow, lineage, starter
from app.application.classes import state as class_state
from app.application.classes import values as field_values
from app.application.errors import InvalidInputError
from app.application.files.presenters import DOCUMENT
from app.application.imports import thing_commit
from app.application.imports.file_staging import StagedFile
from app.application.imports.own_export import (
    CLASS_NAME_MAX,
    FIELD_NAME_MAX,
    FIELDS_MAX,
    READ_TYPES,
    SOURCE,
    OwnBuiltin,
    OwnClass,
    OwnEntity,
    OwnExport,
    OwnField,
    OwnValue,
)
from app.application.imports.preview import imported_refs
from app.application.imports.reading import Notice
from app.application.imports.run_state import MAX_WARNING_LENGTH, ImportJob, RunProgress
from app.application.settings import workspace_defaults
from app.application.thing_query.catalog import named_classes, path_class, ref_key
from app.application.thing_query.sections import reserved_section
from app.application.things import auto_names, class_links, purchases
from app.application.things.builtin import BLOCKS, PURCHASE
from app.application.things.history import event
from app.contracts.classes import FieldSourceIn
from db.models import (
    ClassField,
    DashboardCard,
    DashboardTile,
    MaintenanceRule,
    MaintenanceSeries,
    Thing,
    ThingArchivedValue,
    ThingClass,
    ThingClassLink,
    ThingFieldValue,
    ThingImport,
    ThingList,
    ThingSlotOverride,
    Workspace,
    name_key,
    utc_now,
)

ADD, SKIP, EXTRAS = "add", "skip", "extras"
EXTRAS_NAME = "Imported extras"
EXTRAS_DESCRIPTION = (
    "Fields an import brought that this workspace keeps apart, each named after "
    "the class it came with."
)


def numbered(name: str, attempt: int, limit: int) -> str:
    """``name``, then ``name (2)``, ``name (3)``, cut to fit ``limit``."""

    if attempt == 1:
        return name
    suffix = f" ({attempt})"
    return name[: limit - len(suffix)].rstrip() + suffix


@dataclass(frozen=True, slots=True)
class Choices:
    """What the start chose for each class and field the export would add."""

    classes: dict[str, str] = field(default_factory=dict)
    fields: dict[str, str] = field(default_factory=dict)
    # The class Imported extras became once a run found or made it, and
    # whether this import made it.
    extras_class_id: UUID | None = None
    extras_made: bool = False

    @classmethod
    def of(cls, raw: dict | None) -> Choices:
        raw = raw or {}
        found = raw.get("extras_class_id")
        return cls(
            classes=dict(raw.get("classes") or {}),
            fields=dict(raw.get("fields") or {}),
            extras_class_id=UUID(found) if found else None,
            extras_made=raw.get("extras_made") is True,
        )

    def of_class(self, ref: str) -> str:
        return self.classes.get(ref, ADD)

    def of_field(self, ref: str, can_add: bool = True) -> str:
        choice = self.fields.get(ref, ADD)
        return EXTRAS if choice == ADD and not can_add else choice


# --- What the export's classes are here --------------------------------------


@dataclass
class _ClassStep:
    cls: OwnClass
    # The name it goes by here.
    name: str
    # The workspace's class of that name; none: a new one.
    row: ThingClass | None
    # With no ``row``: the untouched starter class of that name it takes the place of.
    starter: ThingClass | None = None
    # The workspace's class's fields both have, by the export's field.
    same: dict[str, ClassField] = field(default_factory=dict)
    # The fields its class lacks, in the export's order, and why one cannot be
    # added (``type``: another field here has its name, in the class or in one
    # it extends or that extends it; ``options``, ``full``) or none.
    missing: list[tuple[OwnField, str | None]] = field(default_factory=list)
    # For ``options``: the export's options the choice here has not, by the export's field.
    lacking: dict[str, list[str]] = field(default_factory=dict)


def _holds(field_type: str, unit: str | None, options: list[str] | None, spec: OwnField) -> bool:
    """A field of this kind takes ``spec``'s values. 32 GB is not 32 MB, and 5 mW
    is not 5 MW: another unit, to the letter, is another field. A choice takes
    them when it has every option of the export's (in any case)."""

    if (field_type, unit) != (spec.type, spec.unit):
        return False
    if field_type != "choice":
        return True
    have = {option.casefold() for option in options or ()}
    return all(option.casefold() in have for option in spec.options)


def _same_kind(row: ClassField, spec: OwnField) -> bool:
    return _holds(row.field_type, row.unit, row.options, spec)


def _lacking(row: ClassField, spec: OwnField) -> list[str]:
    """The export's options a choice here of the same name has not; none for
    a field of another type or unit."""

    if (row.field_type, row.unit) != (spec.type, spec.unit) or spec.type != "choice":
        return []
    have = {option.casefold() for option in row.options or ()}
    return [option for option in spec.options if option.casefold() not in have]


def _is_it(row: ThingClass, cls: OwnClass, names: dict[UUID, str], refs: dict[str, str]) -> bool:
    """``row``, a class with no default, link or parent, is what ``cls`` would be here."""

    theirs = [
        (item.name, item.type, item.unit, item.required, item.min_count, item.max_count)
        + tuple(refs.get(ref) for ref in item.accepts_refs)
        for item in cls.fields
        if item.default is None and not item.follows
    ]
    ours = [
        (item.name, item.field_type, item.unit, item.required, item.min_count, item.max_count)
        + tuple(names.get(class_id) for class_id in item.accepts_class_ids)
        for item in row.fields
    ]
    own = (cls.description, cls.name_template, cls.counted, cls.extends)
    return own == (row.description, None, False, None) and theirs == ours


async def _named_here(db: AsyncSession, workspace_id: UUID) -> set[str]:
    """The classes that lists, maintenance rules, dashboard cards and the
    default search of the workspace name, by ``ref_key``."""

    searches = (
        ThingList.q,
        MaintenanceRule.q,
        DashboardCard.query,
        DashboardTile.query,
        DashboardTile.note_query,
    )
    names: set[str] = set()
    for column in searches:
        for text in await db.scalars(
            select(column).where(column.class_.workspace_id == workspace_id)
        ):
            names |= named_classes(text)
    names |= named_classes(
        await db.scalar(select(Workspace.default_search).where(Workspace.id == workspace_id))
    )
    paths: list[str | None] = []
    for column in (ThingList.sort_field, DashboardCard.field, DashboardTile.field):
        paths += await db.scalars(select(column).where(column.class_.workspace_id == workspace_id))
    # A list's pins are among its columns.
    for columns in await db.scalars(
        select(ThingList.columns).where(ThingList.workspace_id == workspace_id)
    ):
        paths += columns or []
    return names | {name for name in map(path_class, paths) if name is not None}


async def _starters(
    db: AsyncSession,
    workspace_id: UUID,
    classes: list[OwnClass],
    existing: list[ThingClass],
    empty: bool,
) -> set[UUID]:
    """In a workspace with no Things yet, the starter classes nobody changed:
    what the export says of a class of that name is what it becomes. One that
    something set up here already depends on stays: a class that extends it, a
    field that follows one of its fields, a search or a column that names it."""

    if not empty:
        return set()
    named = await _named_here(db, workspace_id)
    extended = {row.parent_id for row in existing}
    followed = set(
        await db.scalars(
            select(ClassField.follows_field_id).where(
                ClassField.workspace_id == workspace_id, ClassField.follows_field_id.is_not(None)
            )
        )
    )
    names = {row.id: row.name for row in existing}
    refs = {cls.ref: cls.name for cls in classes}
    by_name = {name_key(cls.name): cls for cls in classes}
    return {
        row.id
        for row in existing
        if (cls := by_name.get(row.name_key)) is not None
        and starter.untouched(row, names)
        and row.id not in extended
        and ref_key(row.name) not in named
        and followed.isdisjoint(item.id for item in row.fields)
        and not _is_it(row, cls, names, refs)
    }


def _class_steps(
    classes: list[OwnClass], existing: list[ThingClass], starters: set[UUID]
) -> list[_ClassStep]:
    """Each class of the export: the workspace's class of its name, or a new one
    (in the place of the class of that name, for one of ``starters``).
    A name the search reads as another class's (``Node.js box`` beside ``Node
    js box``), or as a built-in section, gets a number after it: the search
    could not tell the two apart."""

    by_key = {ref_key(row.name): row for row in existing}
    planned: set[str] = set()
    steps: list[_ClassStep] = []
    parents = {row.id: row.parent_id for row in existing}
    # Each class's field names here, those to be added included.
    names = {row.id: {name_key(item.name) for item in row.fields} for row in existing}
    for cls in classes:
        for attempt in count(1):
            name = numbered(cls.name, attempt, CLASS_NAME_MAX)
            key = ref_key(name)
            if reserved_section(name) is not None or key in planned:
                continue
            row = by_key.get(key)
            if row is None or row.name_key == name_key(name):
                break
        planned.add(key)
        if row is not None and row.id in starters:
            steps.append(_ClassStep(cls, name, None, starter=row))
            continue
        step = _ClassStep(cls, name, row)
        if row is not None:
            here = {ref_key(item.name): item for item in row.fields}
            room = FIELDS_MAX - len(row.fields)
            # A class, those it extends and those extending it name their fields apart.
            family = [*lineage.ancestors(parents, row.id), *lineage.descendants(parents, row.id)]
            for spec in cls.fields:
                found = here.get(ref_key(spec.name))
                if found is not None and _same_kind(found, spec):
                    step.same[spec.ref] = found
                elif found is not None:
                    lacking = _lacking(found, spec)
                    if lacking:
                        step.lacking[spec.ref] = lacking
                    step.missing.append((spec, "options" if lacking else "type"))
                elif any(name_key(spec.name) in names[one] for one in family):
                    step.missing.append((spec, "type"))
                else:
                    step.missing.append((spec, None if room > 0 else "full"))
                    names[row.id].add(name_key(spec.name))
                    room -= 1
        steps.append(step)
    return steps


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


def _fields_of(export: OwnExport) -> list[OwnField]:
    """Every field of the export: its classes', then the built-in blocks'."""

    return [spec for group in (*export.classes, *export.builtin.values()) for spec in group.fields]


def _held_fields(export: OwnExport) -> set[str]:
    return {value.field_ref for entity in export.entities for value in entity.values}


def _hidden_columns(block, row: ThingClass | None, section: OwnBuiltin, empty: bool) -> list[str]:
    if row is not None or not empty:
        return []
    return [item.column for item in block.fields if item.column in section.hidden]


@dataclass(frozen=True, slots=True)
class _Placed:
    spec: OwnField
    # Its name in the block.
    name: str
    # The block has no field of that name yet.
    new: bool
    # There is room for it.
    fits: bool = True


def _placed_fields(
    block,
    row: ThingClass | None,
    section: OwnBuiltin,
    empty: bool,
    held: set[str],
    choices: Choices | None = None,
) -> list[_Placed]:
    """Each field of ``section`` the block would take: its name here, whether it
    is new and fits. With ``choices``, a new one not added takes no name."""

    taken = {
        name_key(item.name): (item.field_type, item.unit, item.options)
        for item in (row.fields if row is not None else [])
    }
    # The Thing's own fields keep their names: a custom one cannot take one.
    reserved = {item.name.casefold() for item in block.fields} | {"currency"}
    placed: list[_Placed] = []
    for spec in section.fields:
        if not empty and spec.ref not in held:
            continue
        kind = (spec.type, spec.unit, spec.options)
        for attempt in count(1):
            name = numbered(spec.name, attempt, FIELD_NAME_MAX)
            if name.casefold() not in reserved and _holds(*taken.get(name_key(name), kind), spec):
                break
        new = name_key(name) not in taken
        fits = not new or len(taken) < FIELDS_MAX
        placed.append(_Placed(spec, name, new, fits))
        if new and fits and (choices is None or choices.of_field(spec.ref) == ADD):
            taken[name_key(name)] = kind
    return placed


def _extras_name(names: list[str]) -> str:
    """The name Imported extras gets beside ``names``: as a class of the export does."""

    taken = {ref_key(name) for name in names}
    for attempt in count(1):
        name = numbered(EXTRAS_NAME, attempt, CLASS_NAME_MAX)
        if ref_key(name) not in taken:
            return name
    raise AssertionError


async def _class_by_id(db: AsyncSession, workspace_id: UUID, class_id: UUID) -> ThingClass | None:
    return await db.scalar(
        select(ThingClass)
        .where(ThingClass.workspace_id == workspace_id, ThingClass.id == class_id)
        .options(selectinload(ThingClass.fields))
    )


async def _earlier_extras(
    db: AsyncSession, workspace_id: UUID, but: UUID | None = None
) -> ThingClass | None:
    """The Imported extras an earlier import found or made, the latest one still
    here: the same export imported again sends its extras there, not to another."""

    statement = select(ThingImport.choices).where(
        ThingImport.workspace_id == workspace_id, ThingImport.choices.is_not(None)
    )
    if but is not None:
        statement = statement.where(ThingImport.id != but)
    rows = await db.execute(
        statement.order_by(ThingImport.created_at.desc(), ThingImport.id.desc())
    )
    for choices in rows.scalars():
        class_id = Choices.of(choices).extras_class_id
        found = class_id and await _class_by_id(db, workspace_id, class_id)
        if found is not None and found.builtin_key is None:
            return found
    return None


def _extras_field_names(
    sent: list[tuple[str, OwnField]], here: dict[str, ClassField] | None = None
) -> list[str]:
    """Each field sent to Imported extras named after where it came from
    (``Server · RAM``); two the search would read as one get a number, and so
    does one whose name the class has (``here``, by ``ref_key``) for a field of
    another kind: an earlier import's text RAM beside this one's RAM in MB
    would otherwise leave this one's values out."""

    here = here or {}
    taken: set[str] = set()
    names: list[str] = []
    for owner, spec in sent:
        for attempt in count(1):
            name = numbered(f"{owner} · {spec.name}", attempt, FIELD_NAME_MAX)
            found = here.get(ref_key(name))
            if ref_key(name) not in taken and (found is None or _same_kind(found, spec)):
                break
        taken.add(ref_key(name))
        names.append(name)
    return names


def _extras_room(row: ThingClass | None) -> int:
    """How many new fields Imported extras can still take: what the class an
    earlier import made (``row``) leaves of the 64."""

    return FIELDS_MAX if row is None else max(0, FIELDS_MAX - len(row.fields))


def _extras_reused(row: ThingClass | None, owner: str, specs: list[OwnField]) -> int:
    """Of ``specs`` sent to Imported extras, how many go into a field ``row``
    (the class an earlier import made) has already, of their kind: they take
    no new room. Named as the run names them (``_extras_field_names``), so a
    field it put in as ``Server · RAM (2)`` is found there too."""

    if row is None:
        return 0
    here = {ref_key(item.name): item for item in row.fields}
    names = _extras_field_names([(owner, spec) for spec in specs], here)
    return sum(1 for name in names if ref_key(name) in here)


# --- The preview --------------------------------------------------------------


@dataclass
class _Carried:
    """What the Things to import hold: values and Things by field, Things by class."""

    values: Counter = field(default_factory=Counter)
    things: defaultdict = field(default_factory=lambda: defaultdict(set))
    classes: defaultdict = field(default_factory=lambda: defaultdict(set))


def _carried(export: OwnExport, entities: list[OwnEntity]) -> _Carried:
    owner = {spec.ref: cls.ref for cls in export.classes for spec in cls.fields}
    block_of = {spec.ref: key for key, section in export.builtin.items() for spec in section.fields}
    out = _Carried()
    for entity in entities:
        shown = {"details": entity.details_shown, "purchase": entity.purchase_shown}
        for ref in entity.class_refs:
            out.classes[ref].add(entity.ref)
        for value in entity.values:
            ref = value.field_ref
            # A value of a class the Thing does not carry, or of a block it hides,
            # is not imported whatever the choice.
            if ref in block_of and not shown.get(block_of[ref], False):
                continue
            if ref in owner and owner[ref] not in entity.class_refs:
                continue
            out.values[ref] += 1
            out.things[ref].add(entity.ref)
    return out


def _field_row(
    spec: OwnField, class_name: str, carried: _Carried, why: str | None, builtin: bool = False
) -> dict:
    return {
        "kind": "field",
        "ref": spec.ref,
        "class_name": class_name,
        "field_name": spec.name,
        "builtin": builtin,
        "can_add": why is None,
        "why": why,
        "values": carried.values[spec.ref],
        "things": len(carried.things[spec.ref]),
        "fields": 0,
        "accepts": list(spec.accepts_refs),
    }


def _class_row(step: _ClassStep, carried: _Carried) -> dict:
    refs = [spec.ref for spec in step.cls.fields]
    return {
        "kind": "class",
        "ref": step.cls.ref,
        "class_name": step.name,
        "field_name": None,
        "builtin": False,
        "can_add": True,
        "why": None,
        "values": sum(carried.values[ref] for ref in refs),
        "things": len(carried.classes[step.cls.ref]),
        "fields": len(refs),
        "accepts": list(
            dict.fromkeys(ref for spec in step.cls.fields for ref in spec.accepts_refs)
        ),
    }


def _kept_as_here(export: OwnExport, here: dict[str, ClassField]) -> int:
    """Of the export's fields that are fields of the workspace already
    (``here``), how many have a default or follow something in the export that
    they do not here: they stay as they are."""

    count = 0
    for spec in _fields_of(export):
        item = here.get(spec.ref)
        if item is None:
            continue
        source = here.get(spec.follows_ref or "")
        same_link = (item.follows_field_id, item.follows_column) == (
            source.id if source is not None else None,
            spec.follows_column,
        )
        count += (spec.default is not None and spec.default != item.default_value) or (
            spec.follows and not same_link
        )
    return count


async def preview_extra(db: AsyncSession, workspace_id: UUID, export: OwnExport) -> dict:
    """What the preview adds: each class to match or to create, under which name,
    what changes in the workspace's built-in blocks, and every class and field
    it would add, with what it carries."""

    already = await imported_refs(db, workspace_id, [e.import_ref for e in export.entities])
    carried = _carried(export, [e for e in export.entities if e.import_ref not in already])
    existing = await _custom_classes(db, workspace_id)
    empty = await _workspace_is_empty(db, workspace_id)
    starters = await _starters(db, workspace_id, export.classes, existing, empty)
    steps = _class_steps(export.classes, existing, starters)
    # The Imported extras the run would send fields to: what each row would
    # find there already is no new room (``extras_reused``).
    earlier = await _earlier_extras(db, workspace_id)
    here = {ref: item for step in steps for ref, item in step.same.items()}
    plan = [
        {
            "exported_name": step.cls.name,
            "name": step.name if step.row is None else step.row.name,
            "matched": step.row is not None,
        }
        for step in steps
    ]
    additions = []
    for step in steps:
        if step.row is None:
            additions.append(
                {
                    **_class_row(step, carried),
                    "extras_reused": _extras_reused(earlier, step.name, step.cls.fields),
                }
            )
            continue
        additions.extend(
            {
                **_field_row(spec, step.row.name, carried, why),
                "missing_options": step.lacking.get(spec.ref, []),
                "extras_reused": _extras_reused(earlier, step.row.name, [spec]),
            }
            for spec, why in step.missing
        )
    held = _held_fields(export)
    rows = await class_state.builtin_rows(db, workspace_id)
    blocks = []
    for key, section in export.builtin.items():
        block = _block_of(key)
        row = rows.get(key)
        every = _placed_fields(block, row, section, empty, held)
        known = {name_key(item.name): item for item in (row.fields if row is not None else [])}
        here |= {item.spec.ref: known[name_key(item.name)] for item in every if not item.new}
        placed = [item for item in every if item.new]
        additions.extend(
            {
                **_field_row(item.spec, block.name, carried, None if item.fits else "full", True),
                "extras_reused": _extras_reused(earlier, block.name, [item.spec]),
            }
            for item in placed
        )
        fields = [item.name for item in placed if item.fits]
        hidden = _hidden_columns(block, row, section, empty)
        if fields or hidden:
            names = {item.column: item.name for item in block.fields}
            blocks.append(
                {"block": block.name, "fields": fields, "hidden": [names[item] for item in hidden]}
            )
    names = [row.name for row in existing] + [step.name for step in steps]
    kept = _kept_as_here(export, here)
    warnings = [
        Notice(
            "defaults_kept",
            "Fields you already have here keep their own default value and what they follow, "
            "which is not what the export says",
            kept,
        ).as_dict()
    ]
    return {
        "warnings": warnings if kept else [],
        "classes": plan,
        "builtin": blocks,
        "app_version": export.app_version,
        "additions": additions,
        "extras_name": (earlier.name if earlier is not None else _extras_name(names)),
        "extras_fields_max": _extras_room(earlier),
    }


# --- The run's classes ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class FieldTarget:
    id: UUID
    type: str
    # The class of this workspace it belongs to; a built-in block's row for a
    # custom field of the block.
    class_id: UUID
    # The block a value of it needs shown, for a field of a built-in block (in
    # the block or sent to Imported extras); otherwise the export's class a
    # Thing must carry for a value of it to count.
    block: str | None
    max_count: int | None
    origin: str | None = None
    # ``class_id`` is a built-in block's row, which no Thing is given.
    builtin: bool = False
    name: str = ""
    # A choice's options here: an existing field's may differ from the export's.
    options: list[str] = field(default_factory=list)

    def read(self, value: OwnValue) -> OwnValue | None:
        """``value`` as this field holds it, or ``None`` where it holds no such value."""

        if self.type not in READ_TYPES:
            return value
        shape = field_values.FieldShape(self.id, self.name, self.type, self.options)
        try:
            return OwnValue(value.field_ref, field_values.read(shape, value.text).text)
        except InvalidInputError:
            return None

    def usable(self, entity: OwnEntity) -> bool:
        if self.block is not None:
            return {"details": entity.details_shown, "purchase": entity.purchase_shown}.get(
                self.block, False
            )
        return self.origin in entity.class_refs


@dataclass
class ClassPlan:
    classes: dict[str, UUID] = field(default_factory=dict)
    fields: dict[str, FieldTarget] = field(default_factory=dict)
    # The fields whose values the start chose to leave out (a skipped class's too).
    skipped: set[str] = field(default_factory=set)
    # The Things of the export that hold others in a slot: the slots, by the export's field.
    slotted: dict[str, set[str]] = field(default_factory=dict)
    # The classes that come under another name here, as a query names them
    # (``ref_key``): ``server`` → ``server_2`` for one that came as ``Server (2)``.
    renamed: dict[str, str] = field(default_factory=dict)
    # A class renamed off a built-in section's name (``details`` → ``details_2``)
    # owns only the paths of its own fields: ``details.manufacturer`` stays the section's.
    renamed_fields: dict[str, frozenset[str]] = field(default_factory=dict)
    # The fields that went to Imported extras, as a query names them: the
    # export's ``server.ram`` → ``imported_extras.server_ram``.
    moved: dict[tuple[str, str], tuple[str, str]] = field(default_factory=dict)
    # The fields left out whose path the class here has for a field of another
    # kind: a list naming ``server.ram`` finds this workspace's own one now.
    skipped_here: set[tuple[str, str]] = field(default_factory=set)
    # The fields here that follow something, by the export's field: whether it
    # is what the export says.
    links: dict[str, bool] = field(default_factory=dict)
    # The classes whose template lost tokens on the way (``OwnClass.names_kept``):
    # their Things keep the names they came with.
    names_kept: set[str] = field(default_factory=set)


def _new_field(
    workspace_id: UUID,
    class_id: UUID,
    position: int,
    spec: OwnField,
    name: str | None = None,
    required: bool | None = None,
    default: bool = True,
) -> ClassField:
    """``spec`` as a field of a class here. What it follows is set once every
    field is made (``_link_sources``)."""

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
        options=list(spec.options) if spec.type == "choice" else None,
        default_value=spec.default if default else None,
    )


def _target(
    row: ClassField,
    class_id: UUID,
    *,
    block: str | None = None,
    origin: str | None = None,
    builtin: bool = False,
) -> FieldTarget:
    return FieldTarget(
        row.id,
        row.field_type,
        class_id,
        block,
        row.max_count,
        origin,
        builtin,
        row.name,
        list(row.options or []),
    )


@dataclass
class _Making:
    """What a run makes of the classes: what it sends to Imported extras, and
    the fields it made, whose accepted classes are known once all are."""

    workspace_id: UUID
    plan: ClassPlan
    choices: Choices
    # Where each field sent to Imported extras came from: a class's name or a
    # block's, and the block a value of it needs shown.
    extras: list[tuple[str, OwnField, str | None, str | None]] = field(default_factory=list)
    made: list[tuple[OwnField, ClassField]] = field(default_factory=list)
    # Of those, the ones that follow what they did in the export.
    linking: list[tuple[OwnField, ClassField]] = field(default_factory=list)
    # The field here of each of the export's that has one.
    rows: dict[str, ClassField] = field(default_factory=dict)
    # This run made Imported extras.
    extras_made: bool = False

    def place(self, ref: str, item: ClassField, class_id: UUID, **where) -> None:
        """The export's field ``ref`` is ``item`` here."""

        self.rows[ref] = item
        self.plan.fields[ref] = _target(item, class_id, **where)

    def skip(self, specs) -> None:
        self.plan.skipped.update(spec.ref for spec in specs)


async def _add_fields(
    db: AsyncSession,
    making: _Making,
    row: ThingClass,
    specs: list[tuple[OwnField, str]],
    *,
    required: bool,
    extras: bool = False,
) -> list[ClassField]:
    """``extras``: fields of Imported extras, which have no default and follow nothing."""

    position = max((item.position for item in row.fields), default=-1) + 1
    added = [
        _new_field(
            making.workspace_id,
            row.id,
            position + offset,
            spec,
            name,
            spec.required if required else False,
            default=not extras,
        )
        for offset, (spec, name) in enumerate(specs)
    ]
    db.add_all(added)
    await db.flush()
    made = [(spec, item) for (spec, _name), item in zip(specs, added, strict=True)]
    making.made.extend(made)
    if not extras:
        making.linking.extend(made)
    return added


async def _made_class(db: AsyncSession, workspace_id: UUID, step: _ClassStep) -> ThingClass:
    """The new class of ``step``, with no field yet: a row of its own, or the
    starter class's it takes the place of (what names that one now names it)."""

    cls, row = step.cls, step.starter
    if row is None:
        row = ThingClass(workspace_id=workspace_id)
        db.add(row)
    else:
        for item in list(row.fields):
            await db.delete(item)
    row.name = step.name
    row.description = cls.description
    row.name_template = cls.name_template
    row.counted = cls.counted
    row.updated_at = utc_now()
    await db.flush()
    await db.refresh(row, ["fields"])
    return row


async def _resolve_custom(
    db: AsyncSession, making: _Making, export: OwnExport, result: dict, empty: bool
) -> None:
    plan, choices = making.plan, making.choices
    existing = await _custom_classes(db, making.workspace_id)
    # Where the export itself has two the search read as one, it found the
    # first: its lists keep meaning that one, whatever name it gets here.
    seen: set[str] = set()
    created: dict[str, ThingClass] = {}
    starters = await _starters(db, making.workspace_id, export.classes, existing, empty)
    for step in _class_steps(export.classes, existing, starters):
        cls, name = step.cls, step.name
        first = ref_key(cls.name) not in seen
        seen.add(ref_key(cls.name))
        if name != cls.name and first:
            plan.renamed[ref_key(cls.name)] = ref_key(name)
            if reserved_section(cls.name) is not None:
                plan.renamed_fields[ref_key(cls.name)] = frozenset(
                    ref_key(spec.name) for spec in cls.fields
                )
        if step.row is None:
            choice = choices.of_class(cls.ref)
            if choice == SKIP:
                making.skip(cls.fields)
                continue
            if choice == EXTRAS:
                making.extras.extend((name, spec, None, cls.ref) for spec in cls.fields)
                continue
            row = await _made_class(db, making.workspace_id, step)
            added = await _add_fields(
                db, making, row, [(spec, spec.name) for spec in cls.fields], required=True
            )
            for spec, item in zip(cls.fields, added, strict=True):
                making.place(spec.ref, item, row.id, origin=cls.ref)
            plan.classes[cls.ref] = row.id
            created[cls.ref] = row
            result["classes_created"] += 1
            continue
        row = step.row
        plan.classes[cls.ref] = row.id
        for ref, item in step.same.items():
            making.place(ref, item, row.id, origin=cls.ref)
        adding: list[OwnField] = []
        for spec, why in step.missing:
            choice = choices.of_field(spec.ref, why is None)
            if choice == SKIP:
                making.skip([spec])
                if why in ("type", "options"):
                    plan.skipped_here.add((ref_key(cls.name), ref_key(spec.name)))
            elif choice == EXTRAS:
                making.extras.append((row.name, spec, None, cls.ref))
            else:
                adding.append(spec)
        if adding:
            # Required, it would mark every Thing of the class already here.
            added = await _add_fields(
                db, making, row, [(spec, spec.name) for spec in adding], required=False
            )
            for spec, item in zip(adding, added, strict=True):
                making.place(spec.ref, item, row.id, origin=cls.ref)
            # The class changed: an editor that read it before cannot save over it.
            row.updated_at = utc_now()
            await db.flush()
    await _link_parents(db, making, export, created)


async def _link_parents(
    db: AsyncSession, making: _Making, export: OwnExport, created: dict[str, ThingClass]
) -> None:
    """Each class the run made extends what it extended in the export: the
    class made for it or found here, whichever order the export lists them
    in. A class here is never given a new parent; a parent that would make a
    loop, a chain too long or two fields of one name is left out."""

    for cls in export.classes:
        row = created.get(cls.ref)
        parent_id = making.plan.classes.get(cls.extends or "")
        if row is None or parent_id is None:
            continue
        try:
            # The class editor's checks, the classes linked so far included.
            await class_commands.check_lineage(
                db, making.workspace_id, row.id, parent_id, [spec.name for spec in cls.fields]
            )
        except ConflictError, NotFoundError:
            continue
        row.parent_id = parent_id
        await db.flush()


async def _resolve_block(
    db: AsyncSession,
    making: _Making,
    key: str,
    section: OwnBuiltin,
    empty: bool,
    held: set[str],
) -> None:
    workspace_id = making.workspace_id
    block = _block_of(key)
    rows = await class_state.builtin_rows(db, workspace_id)
    row = rows.get(key)
    placed = _placed_fields(block, row, section, empty, held, making.choices)
    adding: list[_Placed] = []
    for item in placed:
        if not item.new:
            continue
        choice = making.choices.of_field(item.spec.ref, item.fits)
        if choice == SKIP:
            making.skip([item.spec])
        elif choice == EXTRAS:
            making.extras.append((block.name, item.spec, key, None))
        else:
            adding.append(item)
    hidden = _hidden_columns(block, row, section, empty)
    existing = {name_key(item.name): item for item in row.fields} if row is not None else {}
    position = max((item.position for item in existing.values()), default=-1) + 1
    if row is None:
        if not adding and not hidden:
            return
        row = ThingClass(
            workspace_id=workspace_id, name=block.name, builtin_key=key, hidden_columns=hidden
        )
        db.add(row)
        await db.flush()
    for item in adding:
        # A block is on every Thing: required, it would mark all those already here.
        existing[name_key(item.name)] = _new_field(
            workspace_id, row.id, position, item.spec, item.name, item.spec.required and empty
        )
        db.add(existing[name_key(item.name)])
        making.linking.append((item.spec, existing[name_key(item.name)]))
        # The block changed: an editor that read it before cannot save over it.
        row.updated_at = utc_now()
        await db.flush()
        position += 1
    kept = {id(item) for item in adding}
    for item in placed:
        if not item.new or id(item) in kept:
            target = existing[name_key(item.name)]
            making.place(item.spec.ref, target, row.id, block=key, builtin=True)


async def _resolve_extras(
    db: AsyncSession,
    making: _Making,
    job_id: UUID,
    names: list[str],
    result: dict,
    keys: dict[str, str],
) -> None:
    """Imported extras: the class the run made before, or a new one, with every
    field sent there it has room for. None when nothing is. ``keys``: each
    export class's name as a query names it, by its ref, so that a list's
    ``server.ram`` follows the field to Imported extras."""

    if not making.extras:
        return
    workspace_id = making.workspace_id
    row = None
    if making.choices.extras_class_id is not None:
        row = await _class_by_id(db, workspace_id, making.choices.extras_class_id)
    if row is None:
        row = await _earlier_extras(db, workspace_id, job_id)
        made = row is None
        if made:
            row = ThingClass(
                workspace_id=workspace_id, name=_extras_name(names), description=EXTRAS_DESCRIPTION
            )
            db.add(row)
            await db.flush()
            await db.refresh(row, ["fields"])
            result["classes_created"] += 1
        job = await db.get(ThingImport, job_id)
        job.choices = {
            **(job.choices or {}),
            "extras_class_id": str(row.id),
            "extras_made": made or making.choices.extras_made,
        }
        making.extras_made = made
    here = {ref_key(item.name): item for item in row.fields}
    wanted = _extras_field_names([(owner, spec) for owner, spec, _b, _o in making.extras], here)
    adding: list[tuple[OwnField, str]] = []
    targets: list[tuple[OwnField, str, str | None, str | None]] = []
    room = FIELDS_MAX - len(row.fields)
    for (_owner, spec, block, origin), name in zip(making.extras, wanted, strict=True):
        found = here.get(ref_key(name))
        if found is None:
            if room <= 0:
                # No room: its values are left out, and said so.
                continue
            room -= 1
            adding.append((spec, name))
        targets.append((spec, name, block, origin))
    if adding:
        # Required, a field would mark every Thing that came for another one.
        for item in await _add_fields(db, making, row, adding, required=False, extras=True):
            here[ref_key(item.name)] = item
        row.updated_at = utc_now()
        await db.flush()
    for spec, name, block, origin in targets:
        making.place(spec.ref, here[ref_key(name)], row.id, block=block, origin=origin)
        owner = block if block is not None else keys.get(origin or "")
        if owner is not None:
            making.plan.moved[(owner, ref_key(spec.name))] = (ref_key(row.name), ref_key(name))


async def _may_follow(
    db: AsyncSession, workspace_id: UUID, item: ClassField, source: FieldSourceIn
) -> bool:
    """The class editor's own check of a field's source."""

    try:
        await follow.check_source(db, workspace_id, item.name, item.field_type, item.id, source)
    except InvalidInputError:
        return False
    return True


async def _link_sources(db: AsyncSession, making: _Making, export: OwnExport, result: dict) -> None:
    """Each field the run made follows what it did in the export: the column,
    or the field that one became here. A field that is not here, or that
    follows another itself, is followed by none: the field keeps the values
    it came with, and the import says so. Then which fields here follow what
    the export says (``ClassPlan.links``)."""

    await db.flush()
    plan = making.plan
    names = {cls.id: cls.name for cls in await _custom_classes(db, making.workspace_id)}
    lost: list[str] = []
    for spec, item in making.linking:
        if not spec.follows:
            continue
        source = plan.fields.get(spec.follows_ref or "")
        wanted = None
        if spec.follows_column is not None:
            wanted = FieldSourceIn(column=spec.follows_column)
        elif source is not None:
            wanted = FieldSourceIn(field_id=source.id)
        if wanted is None or not await _may_follow(db, making.workspace_id, item, wanted):
            owner = names.get(item.class_id)
            lost.append(f"{owner} · {item.name}" if owner else item.name)
            continue
        item.follows_field_id, item.follows_column = wanted.field_id, wanted.column
        await db.flush()
    if lost:
        result.setdefault("warnings", []).append(
            Notice(
                "follows_left_out",
                "Fields that follow nothing here, as the field they followed was not added or "
                f"follows another one here: {', '.join(lost)}"[:MAX_WARNING_LENGTH],
                len(lost),
            ).as_dict()
        )
    for spec in _fields_of(export):
        item = making.rows.get(spec.ref)
        if item is None or not follow.follows(item):
            continue
        source = making.rows.get(spec.follows_ref or "")
        plan.links[spec.ref] = spec.follows and (
            (item.follows_field_id, item.follows_column)
            == (source.id if source is not None else None, spec.follows_column)
        )


async def resolve_classes(
    db: AsyncSession, job: ImportJob, export: OwnExport, result: dict
) -> ClassPlan:
    """Find or make what the export's classes and built-in fields are here, as
    the start chose. The caller holds the tree lock and commits."""

    choices = Choices.of(job.choices)
    making = _Making(job.workspace_id, ClassPlan(), choices)
    empty = await _workspace_is_empty(db, job.workspace_id)
    await _resolve_custom(db, making, export, result, empty)
    held = _held_fields(export)
    for key, section in export.builtin.items():
        await _resolve_block(db, making, key, section, empty, held)
    names = [row.name for row in await _custom_classes(db, job.workspace_id)]
    keys = {cls.ref: ref_key(cls.name) for cls in export.classes}
    await _resolve_extras(db, making, job.id, names, result, keys)
    await _link_sources(db, making, export, result)
    # A run that carries on finds the classes it made: still made by this
    # import. Imported extras, once made, is among them, not of the export.
    extras = 1 if choices.extras_made or making.extras_made else 0
    result["classes_matched"] = max(
        0, len(making.plan.classes) - (result["classes_created"] - extras)
    )
    # A slot accepts classes that may come after it in the export; one not added
    # here, it accepts no more.
    plan = making.plan
    plan.names_kept = {cls.ref for cls in export.classes if cls.names_kept}
    for spec, item in making.made:
        item.set_accepts([plan.classes[ref] for ref in spec.accepts_refs if ref in plan.classes])
    defaults = [plan.classes[ref] for ref in export.default_classes if ref in plan.classes]
    if empty and not await workspace_defaults.default_class_ids(db, job.workspace_id):
        await workspace_defaults.set_default_classes(db, job.workspace_id, defaults)
    for entity in export.entities:
        if entity.slot_ref is not None and entity.parent_ref is not None:
            plan.slotted.setdefault(entity.parent_ref, set()).add(entity.slot_ref)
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
    """Its classes here, then Imported extras when it holds a value, a slot
    limit or a Thing in one of its fields."""

    wanted = [plan.classes[ref] for ref in entity.class_refs if ref in plan.classes]
    holds = [value.field_ref for value in entity.values]
    holds += [limit.field_ref for limit in entity.slot_limits]
    holds += sorted(plan.slotted.get(entity.ref, ()))
    for ref in holds:
        target = plan.fields.get(ref)
        if target is not None and not target.builtin and target.usable(entity):
            wanted.append(target.class_id)
    applied: set[UUID] = set()
    for class_id in wanted:
        if class_id in applied:
            continue
        db.add(
            ThingClassLink(
                workspace_id=workspace_id,
                thing_id=thing.id,
                class_id=class_id,
                position=len(applied),
            )
        )
        applied.add(class_id)
    return applied


def _add_values(
    db: AsyncSession,
    workspace_id: UUID,
    entity: OwnEntity,
    thing: Thing,
    plan: ClassPlan,
    applied: set[UUID],
) -> int:
    """The Thing's values of fields it has here; how many it could not keep.
    Those of a field the start chose to skip are left out without a word."""

    dropped = 0
    seen: set[UUID] = set()
    for value in entity.values:
        if value.field_ref in plan.skipped:
            continue
        target = plan.fields.get(value.field_ref)
        usable = target is not None and target.usable(entity)
        if usable and not target.builtin:
            usable = target.class_id in applied
        held = target.read(value) if usable and target.id not in seen else None
        if held is None:
            dropped += 1
            continue
        seen.add(target.id)
        db.add(
            ThingFieldValue(
                workspace_id=workspace_id,
                thing_id=thing.id,
                field_id=target.id,
                text_value=held.text,
                number_value=held.number,
            )
        )
    for limit in entity.slot_limits:
        if limit.field_ref in plan.skipped:
            continue
        target = plan.fields.get(limit.field_ref)
        if target is None or target.class_id not in applied or not target.usable(entity):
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


async def _keep_unfollowed(
    db: AsyncSession, workspace_id: UUID, entity: OwnEntity, thing: Thing, plan: ClassPlan
) -> None:
    """Its fields changed by hand follow no more here either: those the export
    names, where the field here follows what it did there; else each whose
    value differs from its source's."""

    named = [ref for ref in entity.unfollowed if plan.links.get(ref) is True]
    await follow.mark_unfollowed(db, workspace_id, thing.id, {plan.fields[ref].id for ref in named})
    held = [value.field_ref for value in entity.values if plan.links.get(value.field_ref) is False]
    await follow.keep_own(db, workspace_id, thing, {plan.fields[ref].id for ref in held})


def _add_archived(db: AsyncSession, workspace_id: UUID, entity: OwnEntity, thing: Thing) -> None:
    """Its archived values, matched here by their class's name: a class of
    that name applied later takes them back like the one they came from."""

    for kept in entity.archived_values:
        db.add(
            ThingArchivedValue(
                workspace_id=workspace_id,
                thing_id=thing.id,
                class_id=None,
                class_name=kept.class_name,
                class_key=name_key(kept.class_name),
                field_name=kept.field_name,
                field_key=name_key(kept.field_name),
                field_type=kept.type,
                unit=kept.unit,
                value=kept.value,
                reason=kept.reason,
                archived_at=kept.archived_at or utc_now(),
            )
        )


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
    # Out of a slot the start chose to skip, it is no news.
    if entity.slot_ref and slot_id is None and entity.slot_ref not in plan.skipped:
        progress.warn("slot_left_out", f"{entity.name}: not put in its slot, it does not fit here")
    thing = Thing(
        workspace_id=workspace_id,
        parent_id=parent_id,
        slot_field_id=slot_id,
        asset_id=asset_id,
        import_ref=entity.import_ref,
        name=entity.name,
        name_is_auto=entity.name_is_auto and not plan.names_kept.intersection(entity.class_refs),
        notes=entity.notes,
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
    photos, documents = thing_commit.add_files(db, workspace_id, thing, stored)
    if entity.purchases and thing.purchase_shown:
        # Each time it was bought, as exported, with its receipt when that came in.
        files = {item.ref: item.id for item in stored if item.role == DOCUMENT}
        await purchases.restore(db, thing, entity.purchases, files)
    else:
        # An export from before purchases: what it records is its first purchase.
        await purchases.follow_thing(db, thing)

    await thing_commit.add_tags(db, job, entity, thing, progress)
    applied = _add_classes(db, workspace_id, entity, thing, plan)
    dropped = _add_values(db, workspace_id, entity, thing, plan, applied)
    _add_archived(db, workspace_id, entity, thing)
    await _keep_unfollowed(db, workspace_id, entity, thing, plan)
    # A class it carries because another extends it is carried so here too.
    await db.flush()
    await class_links.sync_inherited(db, workspace_id, [thing.id])
    if dropped:
        progress.warn("value_left_out", f"{entity.name}: {dropped} of its values left out")
    await auto_names.refresh(db, workspace_id, [thing.id])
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
    if entity.updated_at is not None:
        # Last, and as it is: any later write of the row would make it today.
        await db.flush()
        await db.execute(
            update(Thing)
            .where(Thing.workspace_id == workspace_id, Thing.id == thing.id)
            .values(updated_at=entity.updated_at)
            .execution_options(synchronize_session=False)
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
    result["things"] += 1
    result["photos"] += photos
    result["documents"] += documents
    result["history"] += len(entity.events)
    result["maintenance"] += len(entity.maintenance)
    result["stored_bytes"] += sum(item.stored_bytes for item in stored)
