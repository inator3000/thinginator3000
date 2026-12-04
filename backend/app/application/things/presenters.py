from __future__ import annotations

from collections.abc import Collection, Iterable
from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import builtin_fields, thing_query
from app.application.classes import state
from app.application.files import presenters as files
from app.application.settings.commands import default_currency
from app.application.things import columns, tree, value
from app.contracts.asset_ids import asset_label
from db.models import ClassField, Thing, ThingClass, ThingEvent

# Things of one slot a Thing's page shows; ``count`` tells how many there are.
SLOT_CHILDREN_SHOWN = 100


def ref(thing: Thing | None) -> dict | None:
    """How a response or the history names a Thing: its id, name and status
    (a file or a class has no status)."""

    if thing is None:
        return None
    return {"id": thing.id, "name": thing.name, "status": thing.status}


def path_step(thing: Thing) -> dict:
    """An ancestor on a path."""

    return ref(thing)


def class_ref(cls: ThingClass | None) -> dict | None:
    return None if cls is None else {"id": cls.id, "name": cls.name}


def field_ref(cls: ThingClass, item: ClassField) -> dict:
    return {"id": item.id, "name": item.name, "class": class_ref(cls)}


def slot_ref(cls: ThingClass, item: ClassField, parent: Thing | None) -> dict:
    """A slot as the Thing in it sees it: the field, and the Thing it is a slot of."""

    return {**field_ref(cls, item), "parent": ref(parent)}


def _summary(
    thing: Thing,
    path: list[Thing],
    children_count: tuple[int, int],
    classes: state.ThingClasses,
    cover: dict | None,
    hidden: list[str],
) -> dict:
    return {
        "id": thing.id,
        "parent_id": thing.parent_id,
        "name": thing.name,
        "name_is_auto": thing.name_is_auto,
        "asset_id": thing.asset_id,
        "asset_label": asset_label(thing.asset_id),
        "status": thing.status,
        "quantity": thing.quantity,
        "manufacturer": thing.manufacturer,
        "model": thing.model,
        "serial_number": thing.serial_number,
        "purchased_at": thing.purchased_at,
        "price": thing.price,
        "currency": thing.currency,
        "warranty_until": thing.warranty_until,
        "tags": [tag.name for tag in thing.tags],
        "path": [path_step(ancestor) for ancestor in path],
        "children_count": children_count[0],
        "inside_count": children_count[1],
        "slot_field_id": thing.slot_field_id,
        # The classes it was given; those they extend are carried, not named.
        "classes": [class_ref(cls) for cls in classes.own()],
        # Counted (a consumable): one of its classes, or one they extend, is.
        "counted": any(cls.counted for cls in classes.classes),
        "missing_required": classes.missing_required(),
        "hidden_fields": hidden,
        "cover": cover,
        "created_at": thing.created_at,
        "updated_at": thing.updated_at,
    }


async def summaries(
    db: AsyncSession,
    workspace_id: UUID,
    things: list[Thing],
    field_paths: list[str] | None = None,
) -> list[dict]:
    """List items: each Thing with its path and how many Things it holds, and
    with ``field_paths`` its value of each of those class fields (``fields``)."""

    ids = [thing.id for thing in things]
    thing_paths = await tree.paths(db, workspace_id, ids)
    counts = await tree.children_counts(db, workspace_id, ids)
    classes = await state.load(db, workspace_id, ids)
    covers = await files.covers(db, workspace_id, ids)
    hidden = await state.hidden_columns(db, workspace_id)
    out = [
        _summary(
            thing,
            thing_paths[thing.id],
            counts[thing.id],
            classes[thing.id],
            covers.get(thing.id),
            hidden,
        )
        for thing in things
    ]
    if field_paths is not None:
        catalog = await thing_query.load_catalog(db, workspace_id) if field_paths else None
        summed = [path for path in field_paths if thing_query.is_total_path(path)]
        totals = (
            await thing_query.column_values(db, workspace_id, things, summed, catalog)
            if catalog and summed
            else {}
        )
        for thing, item in zip(things, out, strict=True):
            item["fields"] = (
                {
                    **columns.field_values(catalog, field_paths, classes[thing.id]),
                    **totals.get(thing.id, {}),
                }
                if catalog
                else {}
            )
    return out


def off_class(item: ClassField, class_ids: Collection[UUID]) -> bool:
    """A Thing of ``class_ids`` in the slot is of none of the classes it asks
    for (allowed, flagged); a slot asking for none takes anything."""

    accepted = item.accepts_class_ids
    return bool(accepted) and not set(accepted) & set(class_ids)


async def accepted_refs(db: AsyncSession, workspace_id: UUID, item: ClassField) -> list[dict]:
    """The classes a slot asks for, in its order."""

    if not item.accepts_class_ids:
        return []
    rows = await db.execute(
        select(ThingClass).where(
            ThingClass.workspace_id == workspace_id, ThingClass.id.in_(item.accepts_class_ids)
        )
    )
    found = {cls.id: cls for cls in rows.scalars()}
    return [class_ref(found[i]) for i in item.accepts_class_ids if i in found]


async def _accepts_refs(
    db: AsyncSession, workspace_id: UUID, classes: list[ThingClass]
) -> dict[UUID, dict]:
    ids = {i for cls in classes for item in cls.fields for i in item.accepts_class_ids}
    known = {cls.id: cls for cls in classes if cls.id in ids}
    missing = ids - known.keys()
    if missing:
        rows = await db.execute(
            select(ThingClass).where(
                ThingClass.workspace_id == workspace_id, ThingClass.id.in_(missing)
            )
        )
        known.update({cls.id: cls for cls in rows.scalars()})
    return {class_id: class_ref(cls) for class_id, cls in known.items()}


async def _slot_children(
    db: AsyncSession, workspace_id: UUID, thing: Thing, slot_ids: list[UUID]
) -> dict[UUID, list[Thing]]:
    result: dict[UUID, list[Thing]] = {slot_id: [] for slot_id in slot_ids}
    if not slot_ids:
        return result
    rows = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(
                Thing.workspace_id == workspace_id,
                Thing.parent_id == thing.id,
                Thing.slot_field_id.in_(slot_ids),
            )
            .order_by(Thing.name_key, Thing.id)
        )
    ).scalars()
    for child in rows:
        if len(result[child.slot_field_id]) < SLOT_CHILDREN_SHOWN:
            result[child.slot_field_id].append(child)
    return result


async def _sources(
    db: AsyncSession, workspace_id: UUID, fields: Iterable[ClassField]
) -> dict[UUID, dict]:
    """What each of ``fields`` that follows a source follows, named as the
    class editor names it ("Motherboard → BIOS Version"). A field whose source
    is gone follows nothing."""

    # follow presents its changes with this module: imported once needed.
    from app.application.classes import follow

    fields = list(fields)
    ids = {item.follows_field_id for item in fields if item.follows_field_id is not None}
    names = await follow.source_names(db, workspace_id, ids)
    out = {}
    for item in fields:
        if item.follows_column is not None:
            name = follow.source_name_of_column(item.follows_column)
            out[item.id] = {"field_id": None, "column": item.follows_column, "name": name}
        elif item.follows_field_id in names:
            name = names[item.follows_field_id]
            out[item.id] = {"field_id": item.follows_field_id, "column": None, "name": name}
    return out


def _follow_out(item: ClassField, sources: dict[UUID, dict], unfollowed: set[UUID]) -> dict:
    """What the field follows, and whether it was changed by hand on the Thing."""

    source = sources.get(item.id)
    return {"follows": source, "unfollowed": source is not None and item.id in unfollowed}


async def _applied_classes(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    classes: state.ThingClasses,
    unfollowed: set[UUID],
) -> list[dict]:
    accepts = await _accepts_refs(db, workspace_id, classes.classes)
    slot_ids = [
        item.id for cls in classes.classes for item in cls.fields if item.field_type == "item"
    ]
    children = await _slot_children(db, workspace_id, thing, slot_ids)
    all_children = [child for rows in children.values() for child in rows]
    child_summaries = {
        summary["id"]: summary for summary in await summaries(db, workspace_id, all_children)
    }
    child_classes = await state.class_ids_of(db, workspace_id, [c.id for c in all_children])
    sources = await _sources(db, workspace_id, (i for cls in classes.classes for i in cls.fields))

    def field_out(item: ClassField) -> dict:
        out = {
            "id": item.id,
            "name": item.name,
            "type": item.field_type,
            "unit": item.unit,
            "options": item.options or [],
            "required": item.required,
            "value": None,
            "missing": classes.is_missing(item),
            "slot": None,
            **_follow_out(item, sources, unfollowed),
        }
        if item.field_type != "item":
            out["value"] = classes.value_text(item)
            return out
        low, high = classes.limits(item)
        count = classes.slot_counts.get(item.id, 0)
        inside = children[item.id]
        out["slot"] = {
            "min": low,
            "max": high,
            "class_min": item.min_count,
            "class_max": item.max_count,
            "overridden": item.id in classes.overrides,
            "count": count,
            "missing": max(0, low - count),
            "free": None if high is None else max(0, high - count),
            "accepts_classes": [accepts[i] for i in item.accepts_class_ids if i in accepts],
            "children": [child_summaries[child.id] for child in inside],
            "off_class_ids": [
                child.id for child in inside if off_class(item, child_classes[child.id])
            ],
        }
        return out

    # Each class it was given, the fields of the classes it extends first
    # ("from Storage"); a class two of them extend shows under the first.
    shown: set[UUID] = set()
    blocks = []
    for own in classes.own():
        fields = []
        for cls in classes.lineage(own):
            if cls.id in shown:
                continue
            shown.add(cls.id)
            inherited = cls.id != own.id
            fields += [
                {**field_out(item), "from_class": class_ref(cls) if inherited else None}
                for item in cls.fields
            ]
        blocks.append(
            {"id": own.id, "name": own.name, "description": own.description, "fields": fields}
        )
    return blocks


async def _builtin_fields(
    db: AsyncSession,
    workspace_id: UUID,
    thing: Thing,
    classes: state.ThingClasses,
    unfollowed: set[UUID],
) -> dict:
    """The custom fields of each built-in class with the Thing's values; a
    block it hides has none, and nothing in it is missing."""

    rows = await state.builtin_rows(db, workspace_id)
    sources = await _sources(db, workspace_id, (i for row in rows.values() for i in row.fields))
    out = {}
    for key, flag in state.BUILTIN_FLAGS.items():
        shown = getattr(thing, flag)
        row = rows.get(key)
        out[key] = [
            {
                "id": item.id,
                "name": item.name,
                "type": item.field_type,
                "unit": item.unit,
                "options": item.options or [],
                "required": item.required,
                "value": classes.value_text(item) if shown else None,
                "missing": shown and classes.is_missing(item),
                "slot": None,
                **_follow_out(item, sources, unfollowed),
            }
            for item in (row.fields if row is not None else [])
        ]
    return out


async def _builtin_order(db: AsyncSession, workspace_id: UUID) -> dict:
    """Each built-in class's fields in the workspace's order (``builtin_fields.order_of``)."""

    rows = await state.builtin_rows(db, workspace_id)
    out = {}
    for spec in builtin_fields.BLOCK_SPECS:
        row = rows.get(spec.key)
        out[spec.key] = builtin_fields.order_of(
            spec,
            [str(item.id) for item in row.fields] if row is not None else [],
            row.field_order if row is not None else None,
        )
    return out


async def _own_slot(db: AsyncSession, workspace_id: UUID, thing: Thing) -> dict | None:
    if thing.slot_field_id is None:
        return None
    row = (
        await db.execute(
            select(ClassField, ThingClass)
            .join(
                ThingClass,
                (ThingClass.id == ClassField.class_id)
                & (ThingClass.workspace_id == ClassField.workspace_id),
            )
            .where(ClassField.workspace_id == workspace_id, ClassField.id == thing.slot_field_id)
        )
    ).one()
    item, cls = row
    accepts = await accepted_refs(db, workspace_id, item)
    mine = await state.class_ids_of(db, workspace_id, [thing.id]) if accepts else {}
    return {
        "field_id": item.id,
        "field_name": item.name,
        "class_id": cls.id,
        "class_name": cls.name,
        "accepts_classes": accepts,
        "off_class": bool(accepts) and off_class(item, mine[thing.id]),
    }


async def detail(db: AsyncSession, workspace_id: UUID, thing: Thing) -> dict:
    (summary,) = await summaries(db, workspace_id, [thing])
    descendants = await tree.descendants_counts(db, workspace_id, [thing.id])
    classes = (await state.load(db, workspace_id, [thing.id]))[thing.id]
    first = thing.currency or await default_currency(db, workspace_id)
    contents = await value.contents_values(
        db, workspace_id, [thing.id], first_currency={thing.id: first}
    )
    # follow and archive present their changes with this module: imported once needed.
    from app.application.classes import follow
    from app.application.things import archive

    unfollowed = await follow.unfollowed(db, workspace_id, thing.id)
    return {
        **summary,
        "notes": thing.notes,
        "serial_number": thing.serial_number,
        "details_shown": thing.details_shown,
        "purchase_shown": thing.purchase_shown,
        "vendor": thing.vendor,
        "link": thing.link,
        "descendants_count": descendants[thing.id],
        "contents_value": contents[thing.id],
        "applied_classes": await _applied_classes(db, workspace_id, thing, classes, unfollowed),
        "builtin_fields": await _builtin_fields(db, workspace_id, thing, classes, unfollowed),
        "builtin_order": await _builtin_order(db, workspace_id),
        "slot": await _own_slot(db, workspace_id, thing),
        **await files.file_counts(db, workspace_id, thing.id),
        "archived_values": await archive.thing_archive(db, workspace_id, thing.id, classes),
    }


def _ref_id(value: object) -> UUID | None:
    """The id of a reference an entry holds; ``None`` for anything else (an
    imported entry may hold anything)."""

    try:
        return UUID(str(value["id"]))  # type: ignore[index]
    except TypeError, KeyError, ValueError:
        return None


# Where each entry names a Thing: a key of its payload, or a key and the key
# of the slot it holds (``slot_changed``'s ``from``/``to`` ``parent``, none in
# entries written before the parent was recorded). The Thing it was put in
# (``parent``), came from or went to (``from``/``to``), was duplicated or
# split from (``from``, ``thing``), went with (``container``), and the Thing
# installed, taken out or deleted (``child``).
_THING_REFS: dict[str, tuple[tuple[str, ...], ...]] = {
    "created": (("parent",),),
    "duplicated": (("from",), ("parent",)),
    "split_into": (("thing",), ("to",)),
    "split_from": (("thing",), ("parent",)),
    "moved": (("from",), ("to",)),
    "status_changed": (("container",),),
    "child_deleted": (("child",),),
    "slot_filled": (("child",),),
    "slot_cleared": (("child",),),
    "slot_changed": (("from", "parent"), ("to", "parent")),
}

# The entries that name a class: the one applied, taken off or whose fields went.
_CLASS_EVENTS = frozenset(
    {
        "class_applied",
        "class_removed",
        "class_fields_removed",
        "values_archived",
        "values_restored",
        "archived_values_deleted",
    }
)


def _payload_ids(event: ThingEvent, paths: Iterable[tuple[str, ...]]) -> set[UUID]:
    found: set[UUID] = set()
    for path in paths:
        ref: object = event.payload
        for key in path:
            ref = ref.get(key) if isinstance(ref, dict) else None
        if (ref_id := _ref_id(ref)) is not None:
            found.add(ref_id)
    return found


def linked_thing_ids(event: ThingEvent) -> set[UUID]:
    """The Things an entry names, which History links to while they are here."""

    return _payload_ids(event, _THING_REFS.get(event.event_type, ()))


def linked_class_ids(event: ThingEvent) -> set[UUID]:
    """The class an entry names (applied, taken off, its fields removed), which
    History links to while it is in the workspace."""

    return _payload_ids(event, (("class",),) if event.event_type in _CLASS_EVENTS else ())


def event_out(
    event: ThingEvent,
    present: Collection[UUID] = (),
    present_classes: Collection[UUID] = (),
) -> dict:
    """``present``/``present_classes``: the Things and classes still in the
    workspace, of those the page's entries name."""

    return {
        "id": event.id,
        "thing_id": event.thing_id,
        "event_type": event.event_type,
        "payload": event.payload,
        "save_id": event.save_id,
        "created_by_id": event.created_by_id,
        "created_at": event.created_at,
        "linkable_thing_ids": sorted(linked_thing_ids(event) & set(present), key=str),
        "linkable_class_ids": sorted(linked_class_ids(event) & set(present_classes), key=str),
    }


def json_value(value):
    """An event payload value as JSON keeps it: ids, dates and amounts as text."""

    if isinstance(value, UUID | date | Decimal):
        return str(value) if not isinstance(value, date) else value.isoformat()
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [json_value(item) for item in value]
    return value
