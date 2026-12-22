"""What an export holds, read in one go before its first byte is sent.

Everything comes from one snapshot of the database (``REPEATABLE READ`` on
PostgreSQL), in pages, and is written out as JSON as it is read, so a page of
rows is all the objects it keeps. That JSON stays in memory until it is
compressed, so it is held to ``max_json_bytes``; the files are streamed and
count for nothing. What one import may read is no limit here: a backup of a
large workspace is still written, and the import that cannot read it in one go
says so and what to do.
"""

from __future__ import annotations

import io
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.classes.state import number_text
from app.application.exports import format as export_format
from app.application.files.presenters import PHOTO
from app.application.thing_query.catalog import named_classes, path_class, ref_key
from app.application.things import tags, tree
from app.application.things.presenters import json_value
from db.models import (
    THING_STATUSES,
    ClassField,
    ListItem,
    MaintenanceRule,
    MaintenanceSeries,
    Tag,
    Thing,
    ThingArchivedValue,
    ThingClass,
    ThingClassLink,
    ThingEvent,
    ThingFieldUnfollowed,
    ThingFieldValue,
    ThingFile,
    ThingList,
    ThingMaintenance,
    ThingPurchase,
    ThingSlotOverride,
    ThingTag,
)

_PAGE = 500


@dataclass(frozen=True, slots=True)
class ExportedFile:
    id: UUID
    entry: str
    size_bytes: int


@dataclass(slots=True)
class ExportSnapshot:
    workspace_id: UUID
    exported_at: datetime
    # The JSON files, ready to be written; ``files`` to read from the store.
    manifest: bytes
    things: bytes
    files: list[ExportedFile]
    file_name: str
    # The whole workspace's export only: a part of it carries no lists.
    lists: bytes | None = None


def _json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode()


def _pages(values: list) -> Iterable[list]:
    for start in range(0, len(values), _PAGE):
        yield values[start : start + _PAGE]


def _present(values: dict) -> dict:
    """Without what is empty: a Thing of few details costs few bytes to read back."""

    return {key: value for key, value in values.items() if value not in (None, [], "")}


# End in ``_id`` like a row's id, and are the number on a Thing's label.
_LABEL_NUMBERS = {"asset_id", "from_asset_id"}


def scrubbed(payload: Any) -> Any:
    """A history entry without the ids in it: its names and values say what happened."""

    if isinstance(payload, dict):
        return {
            key: scrubbed(value)
            for key, value in payload.items()
            if key != "id" and (not key.endswith("_id") or key in _LABEL_NUMBERS)
        }
    if isinstance(payload, list):
        return [scrubbed(value) for value in payload]
    return payload


# What history says for a Thing it names that is not in the export, when its
# names are asked to stay home.
OUTSIDE_THING = "another thing"


@dataclass(frozen=True, slots=True)
class Inside:
    """The Things an export holds: their ids, and their names as it writes them."""

    ids: frozenset[str]
    names: frozenset[str]

    def holds(self, ref: dict) -> bool:
        # History an import brought in names a Thing without its id (``scrubbed``
        # dropped it): only a name the export carries anyway may stay. An
        # archive may have put any JSON there; no Thing is named by a non-text.
        if "id" in ref:
            return str(ref["id"]) in self.ids
        name = ref["name"]
        return isinstance(name, str) and name in self.names


def _thing_ref(value: dict) -> bool:
    # How history names a Thing (``presenters.ref``, or after an import without
    # its id), by its whole shape: an entry's own payload (``created``,
    # ``duplicated``) carries a name and a status too, and more beside them.
    # History recorded before revision 0067 named a Thing with ``is_place``
    # in place of its status; a file or a class has neither.
    if "name" not in value:
        return False
    if "is_place" in value:
        # A ref's ``is_place`` was a bool; a change of it (``updated``) is a dict.
        return isinstance(value["is_place"], bool) and value.keys() <= {"id", "name", "is_place"}
    return value.get("status") in THING_STATUSES and value.keys() <= {"id", "name", "status"}


def outside_names_hidden(payload: Any, inside: Inside) -> Any:
    """A history entry in which a Thing the export does not hold is named by
    what it is, never by its name, nor by its label number (``from`` →
    ``from_asset_id``). Run before ``scrubbed``: that drops the ids."""

    if isinstance(payload, list):
        return [outside_names_hidden(value, inside) for value in payload]
    if not isinstance(payload, dict):
        return payload
    out = {key: outside_names_hidden(value, inside) for key, value in payload.items()}
    for key, value in payload.items():
        if isinstance(value, dict) and _thing_ref(value) and not inside.holds(value):
            out.pop(f"{key}_asset_id", None)
    if _thing_ref(payload) and not inside.holds(payload):
        out["name"] = OUTSIDE_THING
    return out


async def _ordered_ids(
    db: AsyncSession, workspace_id: UUID, root_ids: list[UUID] | None, with_contents: bool
) -> tuple[list[UUID], Inside]:
    """The Things to export, every parent before what it holds, by name at each level:
    all of them, or ``root_ids`` (with what they hold, for ``with_contents``)."""

    statement = select(Thing.id, Thing.parent_id, Thing.name_key, Thing.name).where(
        Thing.workspace_id == workspace_id
    )
    if root_ids is not None:
        roots = select(Thing.id).where(Thing.id.in_(root_ids))
        if with_contents:
            below = tree.descendants_cte(workspace_id, root_ids)
            statement = statement.where(Thing.id.in_(select(below.c.id).union(roots)))
        else:
            statement = statement.where(Thing.id.in_(root_ids))
    rows = (await db.execute(statement)).all()
    # One the workspace does not have fails the export whole: it would not hold what was asked.
    if root_ids is not None and not set(root_ids) <= {row.id for row in rows}:
        raise errors.thing_not_found()
    present = {row.id for row in rows}
    children: dict[UUID | None, list] = defaultdict(list)
    for row in rows:
        # The root's own parent stays out of its export.
        children[row.parent_id if row.parent_id in present else None].append(row)
    ordered: list[UUID] = []
    stack = sorted(children[None], key=lambda row: (row.name_key, row.id), reverse=True)
    while stack:
        row = stack.pop()
        ordered.append(row.id)
        stack.extend(
            sorted(
                children.get(row.id, []), key=lambda item: (item.name_key, item.id), reverse=True
            )
        )
    inside = Inside(
        ids=frozenset(str(row.id) for row in rows), names=frozenset(row.name for row in rows)
    )
    return ordered, inside


@dataclass(slots=True)
class _ClassIds:
    """The export's own ids of the classes it carries and of their fields."""

    classes: dict[UUID, str]
    fields: dict[UUID, str]


async def _listed_classes(db: AsyncSession, workspace_id: UUID) -> set[str]:
    """The classes the workspace's lists name in their searches, columns and
    sort, and its maintenance rules in their searches, by ``ref_key``: a list
    or rule that names one no Thing carries still reads after the export is
    imported."""

    rows = await db.execute(
        select(ThingList.q, ThingList.columns, ThingList.sort_field).where(
            ThingList.workspace_id == workspace_id
        )
    )
    names: set[str] = set()
    for q, columns, sort_field in rows:
        names |= named_classes(q)
        paths = [*(columns if isinstance(columns, list) else []), sort_field]
        names.update(name for name in map(path_class, paths) if name is not None)
    # A maintenance rule's search, read the same way.
    rules = await db.execute(
        select(MaintenanceRule.q).where(MaintenanceRule.workspace_id == workspace_id)
    )
    for (q,) in rules:
        names |= named_classes(q)
    return names


async def _classes_used(
    db: AsyncSession, workspace_id: UUID, ids: list[UUID], listed: set[str]
) -> tuple[list[ThingClass], list[ThingClass]]:
    """The custom classes on these Things and those ``listed`` names, with the
    classes their slots accept and those whose fields theirs follow (so a slot
    and a link keep their meaning), and the workspace's built-in rows."""

    used: set[UUID] = set()
    for page in _pages(ids):
        rows = await db.execute(
            select(ThingClassLink.class_id).where(
                ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id.in_(page)
            )
        )
        used.update(rows.scalars())
    every = list(
        (
            await db.execute(
                select(ThingClass)
                .where(ThingClass.workspace_id == workspace_id)
                .options(selectinload(ThingClass.fields))
                .order_by(ThingClass.name_key, ThingClass.id)
            )
        ).scalars()
    )
    custom = {row.id: row for row in every if row.builtin_key is None}
    owner = {item.id: row.id for row in custom.values() for item in row.fields}
    used.update(row.id for row in custom.values() if ref_key(row.name) in listed)
    pending = list(used)
    while pending:
        row = custom.get(pending.pop())
        # The class it extends goes with it.
        if row is not None and row.parent_id in custom and row.parent_id not in used:
            used.add(row.parent_id)
            pending.append(row.parent_id)
        for item in row.fields if row is not None else ():
            for needed in (*item.accepts_class_ids, owner.get(item.follows_field_id)):
                if needed is not None and needed not in used:
                    used.add(needed)
                    pending.append(needed)
    return (
        [row for row in custom.values() if row.id in used],
        [row for row in every if row.builtin_key is not None],
    )


def _class_ids(classes: list[ThingClass], builtin: list[ThingClass]) -> _ClassIds:
    fields = [item for row in [*classes, *builtin] for item in row.fields]
    return _ClassIds(
        classes={row.id: f"c{number}" for number, row in enumerate(classes, 1)},
        fields={item.id: f"f{number}" for number, item in enumerate(fields, 1)},
    )


def _source_out(item: ClassField, ids: _ClassIds) -> dict | None:
    """What the field follows; none for a field of a class the export of a part
    does not hold: none of its Things has a value there."""

    if item.follows_column is not None:
        return {"column": item.follows_column}
    source = ids.fields.get(item.follows_field_id)
    return {"field": source} if source is not None else None


def _field_out(item: ClassField, ids: _ClassIds) -> dict:
    return _present(
        {
            "id": ids.fields[item.id],
            "name": item.name,
            "type": item.field_type,
            "unit": item.unit,
            "required": item.required or None,
            "min": item.min_count or None,
            "max": item.max_count,
            "accepts": [ids.classes[i] for i in item.accepts_class_ids if i in ids.classes],
            "options": list(item.options or []) if item.field_type == "choice" else None,
            "default": item.default_value,
            "follows": _source_out(item, ids),
        }
    )


def _classes_out(classes: list[ThingClass], ids: _ClassIds) -> list[dict]:
    return [
        _present(
            {
                "id": ids.classes[row.id],
                "name": row.name,
                "description": row.description,
                "name_template": row.name_template,
                "fields": [_field_out(item, ids) for item in row.fields],
                # The class it extends, by its id in the export.
                "extends": ids.classes.get(row.parent_id),
                # Its Things are counted; left out when they are not.
                "counted": True if row.counted else None,
            }
        )
        for row in classes
    ]


def _builtin_out(builtin: list[ThingClass], ids: _ClassIds) -> dict:
    return {
        row.builtin_key: _present(
            {
                "hidden_fields": list(row.hidden_columns or []),
                "fields": [_field_out(item, ids) for item in row.fields],
            }
        )
        for row in builtin
    }


@dataclass(slots=True)
class _Page:
    """What belongs to one page of Things, by the Thing's id."""

    things: list[Thing]
    tags: dict[UUID, list[str]]
    classes: dict[UUID, list[UUID]]
    values: dict[UUID, list[ThingFieldValue]]
    # The fields changed by hand on the Thing, which follow no more there.
    unfollowed: dict[UUID, list[UUID]]
    limits: dict[UUID, list[ThingSlotOverride]]
    files: dict[UUID, list[ThingFile]]
    events: dict[UUID, list[ThingEvent]]
    archived: dict[UUID, list[ThingArchivedValue]]
    maintenance: dict[UUID, list[ThingMaintenance]]
    series: dict[UUID, list[MaintenanceSeries]]
    purchases: dict[UUID, list[ThingPurchase]]


async def _read_page(db: AsyncSession, workspace_id: UUID, page: list[UUID]) -> _Page:
    things = {
        row.id: row
        for row in (
            await db.execute(
                select(Thing).where(Thing.workspace_id == workspace_id, Thing.id.in_(page))
            )
        ).scalars()
    }
    out = _Page(
        # A page in the export's order.
        things=[things[thing_id] for thing_id in page if thing_id in things],
        tags=defaultdict(list),
        classes=defaultdict(list),
        values=defaultdict(list),
        unfollowed=defaultdict(list),
        limits=defaultdict(list),
        files=defaultdict(list),
        events=defaultdict(list),
        archived=defaultdict(list),
        maintenance=defaultdict(list),
        series=defaultdict(list),
        purchases=defaultdict(list),
    )
    for thing_id, name in await db.execute(
        select(ThingTag.thing_id, Tag.name)
        .join(Tag, Tag.id == ThingTag.tag_id)
        .where(ThingTag.workspace_id == workspace_id, ThingTag.thing_id.in_(page))
        .order_by(Tag.name_key)
    ):
        out.tags[thing_id].append(name)
    for thing_id, class_id in await db.execute(
        select(ThingClassLink.thing_id, ThingClassLink.class_id)
        .where(ThingClassLink.workspace_id == workspace_id, ThingClassLink.thing_id.in_(page))
        .order_by(ThingClassLink.position)
    ):
        out.classes[thing_id].append(class_id)
    for thing_id, field_id in await db.execute(
        select(ThingFieldUnfollowed.thing_id, ThingFieldUnfollowed.field_id)
        .where(
            ThingFieldUnfollowed.workspace_id == workspace_id,
            ThingFieldUnfollowed.thing_id.in_(page),
        )
        .order_by(ThingFieldUnfollowed.field_id)
    ):
        out.unfollowed[thing_id].append(field_id)
    grouped = (
        (ThingFieldValue, out.values, ThingFieldValue.field_id),
        (ThingSlotOverride, out.limits, ThingSlotOverride.field_id),
    )
    for model, target, order in grouped:
        rows = await db.execute(
            select(model)
            .where(model.workspace_id == workspace_id, model.thing_id.in_(page))
            .order_by(order)
        )
        for row in rows.scalars():
            target[row.thing_id].append(row)
    rows = await db.execute(
        select(ThingFile)
        .where(ThingFile.workspace_id == workspace_id, ThingFile.thing_id.in_(page))
        .order_by(ThingFile.position, ThingFile.created_at, ThingFile.id)
    )
    for row in rows.scalars():
        out.files[row.thing_id].append(row)
    rows = await db.execute(
        select(ThingEvent)
        .where(ThingEvent.workspace_id == workspace_id, ThingEvent.thing_id.in_(page))
        .order_by(ThingEvent.created_at, ThingEvent.id)
    )
    for row in rows.scalars():
        out.events[row.thing_id].append(row)
    rows = await db.execute(
        select(ThingArchivedValue)
        .where(
            ThingArchivedValue.workspace_id == workspace_id,
            ThingArchivedValue.thing_id.in_(page),
        )
        .order_by(ThingArchivedValue.archived_at, ThingArchivedValue.id)
    )
    for row in rows.scalars():
        out.archived[row.thing_id].append(row)
    rows = await db.execute(
        select(ThingMaintenance)
        .where(ThingMaintenance.workspace_id == workspace_id, ThingMaintenance.thing_id.in_(page))
        .order_by(ThingMaintenance.created_at, ThingMaintenance.id)
    )
    for row in rows.scalars():
        out.maintenance[row.thing_id].append(row)
    rows = await db.execute(
        select(MaintenanceSeries)
        .where(MaintenanceSeries.workspace_id == workspace_id, MaintenanceSeries.thing_id.in_(page))
        .order_by(MaintenanceSeries.created_at, MaintenanceSeries.id)
    )
    for row in rows.scalars():
        out.series[row.thing_id].append(row)
    rows = await db.execute(
        select(ThingPurchase)
        .where(ThingPurchase.workspace_id == workspace_id, ThingPurchase.thing_id.in_(page))
        .order_by(ThingPurchase.created_at, ThingPurchase.id)
    )
    for row in rows.scalars():
        out.purchases[row.thing_id].append(row)
    return out


def _series_refs(series: list[MaintenanceSeries]) -> dict[UUID, str]:
    """A Thing's series by the ids its export names them by: ``s1``, ``s2``…"""

    return {row.id: f"s{number}" for number, row in enumerate(series, 1)}


def _value_out(row: ThingFieldValue, ids: _ClassIds) -> dict | None:
    field = ids.fields.get(row.field_id)
    if field is None:
        return None
    if row.number_value is not None:
        return {"field": field, "number": number_text(row.number_value)}
    return {"field": field, "text": row.text_value or ""}


def _archived_out(row: ThingArchivedValue) -> dict:
    return _present(
        {
            "class": row.class_name,
            "field": row.field_name,
            "type": row.field_type,
            "unit": row.unit,
            "value": row.value,
            "reason": row.reason,
            "archived_at": row.archived_at.isoformat(),
        }
    )


def _limit_out(row: ThingSlotOverride, ids: _ClassIds) -> dict | None:
    field = ids.fields.get(row.field_id)
    if field is None:
        return None
    return {"field": field, "min": row.min_count, "max": row.max_count}


@dataclass(slots=True)
class _Writer:
    """Turns Things into their JSON, collecting the files they hold."""

    ids: _ClassIds
    local_ids: dict[UUID, str]
    files: list[ExportedFile]
    # A save's history entries name it as ``s1``, ``s2``: its id stays here.
    saves: dict[UUID, str] = field(default_factory=dict)
    # Where each file sits in the archive: a purchase names its receipt by it.
    entries: dict[UUID, str] = field(default_factory=dict)
    # The exported Things, when history may name no other Thing.
    inside: Inside | None = None

    def _payload_out(self, payload: Any) -> Any:
        if self.inside is not None:
            payload = outside_names_hidden(payload, self.inside)
        return scrubbed(payload)

    def _save_out(self, save_id: UUID | None) -> str | None:
        if save_id is None:
            return None
        return self.saves.setdefault(save_id, f"s{len(self.saves) + 1}")

    def _file_out(self, row: ThingFile) -> dict:
        entry = export_format.file_entry(len(self.files) + 1, row.content_type)
        self.files.append(ExportedFile(row.id, entry, row.size_bytes))
        self.entries[row.id] = entry
        return _present({"file": entry, "name": row.name, "kind": row.kind})

    def thing_out(self, thing: Thing, page: _Page) -> dict:
        files = page.files.get(thing.id, [])
        parent = self.local_ids.get(thing.parent_id)
        values = (_value_out(row, self.ids) for row in page.values.get(thing.id, []))
        limits = (_limit_out(row, self.ids) for row in page.limits.get(thing.id, []))
        series_refs = _series_refs(page.series.get(thing.id, []))
        out = _present(
            json_value(
                {
                    "id": self.local_ids[thing.id],
                    "parent": parent,
                    # A slot of the parent's class: only with the parent in the export.
                    "slot": self.ids.fields.get(thing.slot_field_id) if parent else None,
                    "name": thing.name,
                    # Named by its class's template: an import names it so too.
                    "name_is_auto": True if thing.name_is_auto else None,
                    "notes": thing.notes,
                    "status": thing.status,
                    "quantity": thing.quantity,
                    "manufacturer": thing.manufacturer,
                    "model": thing.model,
                    "serial_number": thing.serial_number,
                    "purchased_at": thing.purchased_at,
                    "price": thing.price,
                    "currency": thing.currency,
                    "vendor": thing.vendor,
                    "link": thing.link,
                    "warranty_until": thing.warranty_until,
                    "asset_id": thing.asset_id,
                    "created_at": thing.created_at.isoformat(),
                    "tags": page.tags.get(thing.id, []),
                    "classes": [
                        self.ids.classes[class_id]
                        for class_id in page.classes.get(thing.id, [])
                        if class_id in self.ids.classes
                    ],
                    "values": [value for value in values if value is not None],
                    "unfollowed": [
                        self.ids.fields[field_id]
                        for field_id in page.unfollowed.get(thing.id, [])
                        if field_id in self.ids.fields
                    ],
                    "slot_limits": [limit for limit in limits if limit is not None],
                    "archived_values": [
                        _archived_out(row) for row in page.archived.get(thing.id, [])
                    ],
                    "photos": [self._file_out(row) for row in files if row.role == PHOTO],
                    "documents": [self._file_out(row) for row in files if row.role != PHOTO],
                    "maintenance_series": [
                        _present(
                            {
                                "id": series_refs[row.id],
                                "title": row.title,
                                "notes": row.notes,
                                "cost": row.cost,
                                "currency": row.currency,
                                "every": row.every,
                                "unit": row.unit,
                                "anchor": row.anchor,
                                "starts_on": row.starts_on,
                            }
                        )
                        for row in page.series.get(thing.id, [])
                    ],
                    "maintenance": [
                        _present(
                            {
                                "title": row.title,
                                "notes": row.notes,
                                "cost": row.cost,
                                "currency": row.currency,
                                "scheduled_on": row.scheduled_on,
                                "done_on": row.done_on,
                                "skipped_on": row.skipped_on,
                                "series": series_refs.get(row.series_id),
                                "created_at": row.created_at.isoformat(),
                            }
                        )
                        for row in page.maintenance.get(thing.id, [])
                    ],
                    # Each time it was bought, in the order recorded; the Thing's own
                    # purchase fields are the one shown, if any is.
                    "purchases": [
                        _present(
                            {
                                "purchased_at": row.purchased_at,
                                "vendor": row.vendor,
                                "link": row.link,
                                "quantity": row.quantity,
                                "total": row.total,
                                "currency": row.currency,
                                "shown": True if row.shown else None,
                                # Its documents are written above.
                                "receipt": self.entries.get(row.receipt_file_id),
                                "created_at": row.created_at.isoformat(),
                            }
                        )
                        for row in page.purchases.get(thing.id, [])
                    ],
                    "events": [
                        _present(
                            {
                                "type": row.event_type,
                                "at": row.created_at.isoformat(),
                                "save": self._save_out(row.save_id),
                            }
                        )
                        | {"payload": self._payload_out(row.payload)}
                        for row in page.events.get(thing.id, [])
                    ],
                }
            )
        )
        # Whether they are false matters as much as true.
        out["details_shown"] = thing.details_shown
        out["purchase_shown"] = thing.purchase_shown
        return out


async def _lists_out(db: AsyncSession, workspace_id: UUID, local_ids: dict[UUID, str]) -> bytes:
    """The workspace's lists by name. A dynamic one as it is saved, its place
    filter by the place's export id (``null``: a place deleted since, which
    finds nothing); a static one's Things in its own order, with their notes."""

    lists = list(
        (
            await db.execute(
                select(ThingList)
                .where(ThingList.workspace_id == workspace_id)
                .order_by(ThingList.name_key, ThingList.id)
            )
        ).scalars()
    )
    items: dict[UUID, list[dict]] = defaultdict(list)
    rows = await db.execute(
        select(ListItem.list_id, ListItem.thing_id, ListItem.note)
        .where(ListItem.workspace_id == workspace_id)
        .order_by(ListItem.list_id, ListItem.position, ListItem.id)
    )
    for list_id, thing_id, note in rows:
        # A Thing deleted goes with its items: every one is in the export.
        if thing_id in local_ids:
            items[list_id].append(_present({"thing": local_ids[thing_id], "note": note}))
    out = []
    for row in lists:
        entry = {
            "name": row.name,
            "kind": row.kind,
            "view": row.view,
            "columns": list(row.columns or []),
            "sort": row.sort,
        } | _present(
            {
                "pins": list(row.pins or []),
                "sort_field": row.sort_field,
                "direction": row.direction,
                "description": row.description,
            }
        )
        if row.kind == "static":
            entry["items"] = items.get(row.id, [])
        else:
            entry |= _present({"q": row.q, "status": row.status, "tag": row.tag})
            if row.place_id is not None:
                entry["place"] = local_ids.get(row.place_id)
        out.append(entry)
    document: dict = {"lists": out}
    rules = (
        await db.execute(
            select(MaintenanceRule.name, MaintenanceRule.q, MaintenanceRule.muted)
            .where(MaintenanceRule.workspace_id == workspace_id)
            .order_by(func.lower(MaintenanceRule.name), MaintenanceRule.id)
        )
    ).all()
    if rules:
        # Each maintenance rule's name and search, and ``muted`` only when it is
        # (an older reader takes the rest); its snoozes and ignores stay here.
        document["maintenance_rules"] = [
            {"name": name, "q": q} | ({"muted": True} if muted else {}) for name, q, muted in rules
        ]
    return _json(document)


async def read_snapshot(
    db: AsyncSession,
    workspace_id: UUID,
    root_ids: list[UUID] | None,
    with_contents: bool,
    max_json_bytes: int,
    *,
    app_version: str,
    default_currency: str,
    hide_outside_names: bool = False,
) -> ExportSnapshot:
    """Everything an export holds, or ``export_too_large`` before anything is sent.
    ``hide_outside_names``: history names no Thing the export does not hold."""

    ordered, inside = await _ordered_ids(db, workspace_id, root_ids, with_contents)
    # Lists travel with the whole workspace's export only.
    listed = await _listed_classes(db, workspace_id) if root_ids is None else set()
    classes, builtin = await _classes_used(db, workspace_id, ordered, listed)
    ids = _class_ids(classes, builtin)
    local_ids = {thing_id: f"t{number}" for number, thing_id in enumerate(ordered, 1)}
    writer = _Writer(
        ids=ids,
        local_ids=local_ids,
        files=[],
        inside=inside if hide_outside_names else None,
    )
    body = io.BytesIO()
    head = {"classes": _classes_out(classes, ids), "builtin": _builtin_out(builtin, ids)}
    body.write(_json(head)[:-1] + b',"things":[')
    first_name = None
    written = 0
    carried: set[str] = set()
    for page in _pages(ordered):
        rows = await _read_page(db, workspace_id, page)
        for names in rows.tags.values():
            carried.update(names)
        for thing in rows.things:
            if first_name is None:
                first_name = thing.name
            body.write((b"," if written else b"") + _json(writer.thing_out(thing, rows)))
            written += 1
            if body.tell() > max_json_bytes:
                raise errors.export_too_large(max_json_bytes)
    # The Things' tags and every tag above one (version 4): where each sits,
    # its icon and colour, by name.
    tag_tree = [
        _present({"name": spec.name, "parent": spec.parent, "icon": spec.icon, "color": spec.color})
        for spec in await tags.specs_of(db, workspace_id, sorted(carried))
    ]
    body.write(b'],"tags":' + _json(tag_tree) + b"}")
    things = body.getvalue()
    lists = await _lists_out(db, workspace_id, local_ids) if root_ids is None else None
    exported_at = datetime.now(UTC)
    manifest = _json(
        {
            "format": export_format.FORMAT,
            "version": export_format.VERSION,
            # Which export a re-import is, never a row of the database.
            "export_id": str(uuid4()),
            "exported_at": exported_at.isoformat(),
            "app_version": app_version,
            "default_currency": default_currency,
        }
    )
    if len(things) + len(manifest) + len(lists or b"") > max_json_bytes:
        raise errors.export_too_large(max_json_bytes)
    return ExportSnapshot(
        workspace_id=workspace_id,
        exported_at=exported_at,
        manifest=manifest,
        things=things,
        files=writer.files,
        file_name=_file_name(root_ids, first_name, exported_at),
        lists=lists,
    )


def _file_name(root_ids: list[UUID] | None, first_name: str | None, exported_at: datetime) -> str:
    """The whole workspace's export by the day, one Thing's by its name, several by their count."""

    day = exported_at.date().isoformat()
    if root_ids is None:
        return f"thinginator-export-{day}.zip"
    if len(root_ids) > 1:
        return f"{len(root_ids)} things {day}.zip"
    root_name = first_name or ""
    safe = "".join(char if char.isalnum() or char in " -_" else " " for char in root_name)
    return f"{' '.join(safe.split())[:80] or 'thing'} {day}.zip"
