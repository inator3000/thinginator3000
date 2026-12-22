"""Homebox's collection export (a ZIP, schema version 1) read into Things.

The archive is never extracted: only the entries of the known layout are
read, each into memory with a bounded read, and nothing is ever written
under a name taken from it. JSON files sit at the top level; an attachment's
bytes at ``attachments/<attachment id>``. Anything else (another folder, a
``../`` name, a duplicate) is ignored or refused, and the archive as a whole
may hold at most so many entries and unpack to at most so many bytes. The
entries are counted in the central directory itself before ``zipfile``
builds an object for each, so an archive of a million empty entries is
refused at the cost of reading its directory, not of indexing it. An
attachment listed twice is imported once, for the first Thing that lists it.

The mapping (Homebox 0.27): an entity is a Thing, a location like any other
(its type's ``is_location`` is not read); ``entity_children`` holds the
entity's *parent* id (ent's column for the ``children`` edge), so nesting is
kept and a location holds what it held. Homebox's zero dates
(``0001-01-01``) are empty. Details Thinginator has no field for go into the
notes: the description, warranty details, lifetime warranty, insured, the
sale and every custom field as ``Name: value``. Archived or sold means gone.
What does not fit a Thing's own bounds (``contracts.things``) is clamped to
them with a warning, so every imported Thing can be saved back as it is: a
name, a tag or a detail written on several lines is made one line.

The JSON files are parsed whole, and parsing costs far more memory than the
bytes it reads (measured: up to ~25 bytes of Python objects per byte for
nested objects, ~13 for short strings or numbers). So the JSON files of an
export share one byte budget and one budget of objects and arrays
(``ImportLimits.max_json_bytes`` / ``max_json_containers``), counted before
anything is parsed, and an export holds at most ``max_things`` entities, so
what a read keeps afterwards stays small too. One export is read at a time in
the process (``export_slot``): the upload holds it through its preview, the
worker while it parses; the worker's export stays with its run.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from app.application.errors import import_invalid_archive
from app.application.imports.homebox_tags import icon_left_out, tag_specs
from app.application.imports.reading import (
    Attachment,
    Entity,
    ExportArchive,
    Maintenance,
    Notice,
)
from app.application.imports.reading import clean_text as _text
from app.application.imports.reading import clear_duplicate_asset_ids as _duplicate_asset_ids
from app.application.imports.reading import day_of as _date
from app.application.imports.reading import distinct_tags as _tags
from app.application.imports.reading import instant_of as _instant
from app.application.imports.reading import line_text as _line
from app.application.imports.reading import object_rows as _rows
from app.application.imports.reading import parents_first as _parents_first
from app.application.imports.reading import short_text as _short
from app.application.imports.reading import str_id as _id
from app.application.imports.reading import whole_quantity as _quantity
from app.application.things.tags import TagSpec, with_ancestors
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.maintenance import MAINTENANCE_MAX
from app.contracts.name_templates import UNTITLED
from app.contracts.things import (
    NAME_MAX_LENGTH,
    NOTES_MAX_LENGTH,
    TAG_MAX_LENGTH,
    TAGS_MAX,
    TEXT_MAX_LENGTH,
)
from app.ports.imports import ImportLimits
from db.models import name_key

SOURCE = "homebox"
SCHEMA_VERSION = 1
JSON_FILES = frozenset(
    {
        "manifest.json",
        "entities.json",
        "entity_types.json",
        "attachments.json",
        "tags.json",
        "tag_entities.json",
        "entity_fields.json",
        "maintenance_entries.json",
        "entity_templates.json",
        "template_fields.json",
        "notifiers.json",
    }
)
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ATTACHMENT_ENTRY = re.compile(rf"attachments/({_UUID.pattern})")

PHOTO = "photo"
DOCUMENT_KINDS = {"manual": "manual", "receipt": "receipt", "warranty": "warranty"}
# Homebox keeps its own thumbnail of each photo as an attachment; Thinginator
# makes its own from the photo.
THUMBNAIL = "thumbnail"

PRICE_LIMIT = Decimal(10**12)  # Numeric(14, 2)
# Custom types named one by one in the preview; the rest in one line.
CUSTOM_TYPES_LISTED = 10


@dataclass
class HomeboxExport:
    # Parents before their children.
    entities: list[Entity]
    warnings: list[Notice]
    exported_at: str | None
    skipped_thumbnails: int
    custom_fields: int
    # The tags the Things carry and every tag above one, parents first: where
    # each sits, its icon and colour (``tags.fill_tag_tree`` after the last Thing).
    tag_tree: list[TagSpec] = field(default_factory=list)
    # Of those, the ones no Thing carries that are made all the same.
    unused_tags: list[str] = field(default_factory=list)

    @property
    def maintenance_count(self) -> int:
        return sum(len(entity.maintenance) for entity in self.entities)


def _money(value: Any) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        return None
    try:
        amount = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation, ValueError:
        return None
    if not amount.is_finite() or amount <= 0:
        return None
    return amount


class HomeboxArchive(ExportArchive):
    JSON_FILES = JSON_FILES
    ATTACHMENT_ENTRY = _ATTACHMENT_ENTRY
    REQUIRED = ("manifest.json", "entities.json")
    EXPECTED = "a Homebox collection export"


def _flag(value: Any) -> bool:
    return value is True or value == 1


def _number_text(value: Any) -> str:
    amount = Decimal(str(value))
    try:
        return str(amount.quantize(Decimal(1))) if amount == amount.to_integral() else str(amount)
    except InvalidOperation:
        # Too many digits for the context (1e30): as Python writes it.
        return repr(value)


def _field_line(row: dict) -> str | None:
    name = _text(row.get("name"))
    kind = row.get("type")
    if kind == "number":
        value = row.get("number_value")
        number = isinstance(value, (int, float)) and not isinstance(value, bool)
        text = _number_text(value) if number else ""
    elif kind == "boolean":
        text = "Yes" if _flag(row.get("boolean_value")) else "No"
    elif kind == "time":
        day = _date(row.get("time_value"))
        text = day.isoformat() if day else ""
    else:
        text = _text(row.get("text_value"))
    if not name or not text:
        return None
    return f"{name}: {text}"


def _sale(raw: dict, currency: str | None) -> str | None:
    to = _text(raw.get("sold_to"))
    on = _date(raw.get("sold_date"))
    price = _money(raw.get("sold_price"))
    notes = _text(raw.get("sold_notes"))
    if not (to or on or price or notes):
        return None
    line = "Sold"
    if to:
        line += f" to {to}"
    if on:
        line += f" on {on.isoformat()}"
    if price:
        line += f" for {price} {currency}" if currency else f" for {price}"
    if notes:
        line += f"\nSale notes: {notes}"
    return line


def _notes(raw: dict, field_lines: list[str], currency: str | None) -> str | None:
    blocks = [text for text in (_text(raw.get("notes")), _text(raw.get("description"))) if text]
    details = []
    if _flag(raw.get("lifetime_warranty")):
        details.append("Lifetime warranty")
    warranty = _text(raw.get("warranty_details"))
    if warranty:
        details.append(f"Warranty: {warranty}")
    if _flag(raw.get("insured")):
        details.append("Insured")
    sale = _sale(raw, currency)
    if sale:
        details.append(sale)
    if details:
        blocks.append("\n".join(details))
    if field_lines:
        blocks.append("\n".join(field_lines))
    return "\n\n".join(blocks) or None


def _attachment_kind(kind: Any) -> str | None:
    if not isinstance(kind, str):
        return "other"
    if kind == PHOTO:
        return PHOTO
    if kind == THUMBNAIL:
        return None
    return DOCUMENT_KINDS.get(kind, "other")


def _table(archive: HomeboxArchive, name: str) -> list[dict]:
    """The rows of one JSON file of the export; whatever is not an object is skipped."""

    return _rows(archive.read_json(name))


@dataclass
class _Fitted:
    """Values changed to fit a Thing's bounds, one entry per change: each list
    is one warning, its length the count."""

    joined: list[str] = field(default_factory=list)
    cut: list[str] = field(default_factory=list)
    odd_quantities: list[Any] = field(default_factory=list)
    capped: list[str] = field(default_factory=list)
    dropped_prices: list[str] = field(default_factory=list)
    maintenance_capped: list[str] = field(default_factory=list)


@dataclass
class _AttachmentPlan:
    """The attachments to import, by the id of the entity that lists them."""

    photos_of: defaultdict[str, list[Attachment]] = field(default_factory=lambda: defaultdict(list))
    documents_of: defaultdict[str, list[Attachment]] = field(
        default_factory=lambda: defaultdict(list)
    )
    skipped_thumbnails: int = 0
    missing_files: int = 0
    listed_again: int = 0


@dataclass
class _Details:
    """What the export's side tables hold for each entity, by its id."""

    tags_of: dict[str | None, list[str]]
    tag_tree: list[TagSpec]
    tag_icons_left_out: int
    fields_of: dict[str | None, list[str]]
    custom_fields: int
    maintenance_of: dict[str | None, list[Maintenance]]
    attachments: _AttachmentPlan


@dataclass
class _EntityCounts:
    """What the entities bring that a Thing has no place for."""

    # Every type the export defines beyond Homebox's two, used or not.
    custom_types: dict[str, int]
    unknown_types: int = 0
    location_overrides: int = 0
    missing_asset_ids: int = 0


def read_export(archive: HomeboxArchive, currency: str | None = None) -> HomeboxExport:
    """Every entity of the archive as a Thing to create, parents first, and
    what could not be carried over as warnings."""

    manifest = _read_manifest(archive)
    raw_entities = _table(archive, "entities.json")
    archive.check_things(len(raw_entities))
    types = _read_types(archive)
    fitted = _Fitted()
    details = _read_details(archive, fitted)
    entities, counts = _map_entities(raw_entities, types, details, currency, fitted)
    ordered, orphans, cyclic = _parents_first(entities)
    duplicates = _duplicate_asset_ids(ordered)
    warnings = [
        *_custom_type_notices(counts.custom_types),
        *_notices(archive, fitted, details.attachments, counts, orphans, cyclic, duplicates),
        *_ignored_tables(archive),
    ]
    if details.tag_icons_left_out:
        warnings.append(
            Notice(
                "tag_icons_left_out",
                "Tag icons Thinginator has no match for were left out",
                details.tag_icons_left_out,
            )
        )
    return HomeboxExport(
        entities=ordered,
        warnings=warnings,
        exported_at=_short(manifest.get("exportedAt"), 64, []),
        skipped_thumbnails=details.attachments.skipped_thumbnails,
        custom_fields=details.custom_fields,
        tag_tree=details.tag_tree,
    )


def _read_manifest(archive: HomeboxArchive) -> dict:
    manifest = archive.read_json("manifest.json")
    if not isinstance(manifest, dict) or manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise import_invalid_archive("unsupported_schema_version", archive.EXPECTED)
    return manifest


def _read_types(archive: HomeboxArchive) -> dict[str | None, dict]:
    types = {_id(row.get("id")): row for row in _table(archive, "entity_types.json")}
    types.pop(None, None)
    return types


def _read_details(archive: HomeboxArchive, fitted: _Fitted) -> _Details:
    tags_of, tag_tree, icons_left_out = _read_tags(archive, fitted)
    fields_of, custom_fields = _read_fields(archive)
    return _Details(
        tags_of=tags_of,
        tag_tree=tag_tree,
        tag_icons_left_out=icons_left_out,
        fields_of=fields_of,
        custom_fields=custom_fields,
        maintenance_of=_read_maintenance(archive, fitted),
        attachments=_read_attachments(archive),
    )


def _read_tags(
    archive: HomeboxArchive, fitted: _Fitted
) -> tuple[dict[str | None, list[str]], list[TagSpec], int]:
    """Each entity's tag names: ``tags.json`` joined through ``tag_entities.json``;
    the tags they name and every tag above one, parents first; and how many
    tags have an icon with no match here."""

    rows = _table(archive, "tags.json")
    names = {
        _id(row.get("id")): _line(row.get("name"), fitted.joined)[:TAG_MAX_LENGTH].strip()
        for row in rows
    }
    names.pop(None, None)
    tags_of: dict[str | None, list[str]] = defaultdict(list)
    for row in _table(archive, "tag_entities.json"):
        name = names.get(_id(row.get("tag_id")))
        if name:
            tags_of[_id(row.get("entity_id"))].append(name)
    specs = tag_specs(rows, lambda row: names.get(_id(row.get("id")), ""))
    used = with_ancestors((name for listed in tags_of.values() for name in listed), specs)
    used_keys = {name_key(spec.name) for spec in used}
    icons_left_out = sum(
        1
        for row in rows
        if name_key(names.get(_id(row.get("id")), "")) in used_keys and icon_left_out(row)
    )
    return tags_of, used, icons_left_out


def _read_fields(archive: HomeboxArchive) -> tuple[dict[str | None, list[str]], int]:
    """Each entity's custom fields as ``Name: value`` lines, and how many there are."""

    fields_of: dict[str | None, list[str]] = defaultdict(list)
    count = 0
    for row in _table(archive, "entity_fields.json"):
        line = _field_line(row)
        if line:
            fields_of[_id(row.get("entity_fields"))].append(line)
            count += 1
    return fields_of, count


def _read_maintenance(
    archive: HomeboxArchive, fitted: _Fitted
) -> dict[str | None, list[Maintenance]]:
    """Each entity's maintenance entries in the export's order: done on its
    completed date, else planned for its scheduled date (or for no day)."""

    maintenance_of: dict[str | None, list[Maintenance]] = defaultdict(list)
    for row in _table(archive, "maintenance_entries.json"):
        done_on = _date(row.get("date"))
        scheduled_on = _date(row.get("scheduled_date"))
        maintenance_of[_id(row.get("entity_id"))].append(
            Maintenance(
                title=_short(row.get("name"), NAME_MAX_LENGTH, fitted.cut, fitted.joined)
                or "Maintenance",
                notes=_short(row.get("description"), NOTES_MAX_LENGTH, fitted.cut),
                cost=_cost(row.get("cost"), fitted),
                currency=None,
                scheduled_on=scheduled_on,
                done_on=done_on,
            )
        )
    return maintenance_of


def _cost(value: Any, fitted: _Fitted) -> Decimal | None:
    cost = _money(value)
    if cost is not None and cost >= PRICE_LIMIT:
        fitted.dropped_prices.append(str(value))
        return None
    return cost


def _read_attachments(archive: HomeboxArchive) -> _AttachmentPlan:
    plan = _AttachmentPlan()
    # An attachment is one entry of the ZIP: listed again (for the same Thing
    # or another), it would be read, decoded and stored once per listing.
    listed: set[str] = set()
    for row in _table(archive, "attachments.json"):
        kind = _attachment_kind(row.get("type"))
        if kind is None:
            plan.skipped_thumbnails += 1
            continue
        attachment_id = _id(row.get("id"))
        owner = _id(row.get("entity_attachments"))
        if attachment_id is None or owner is None:
            continue
        if not archive.has_attachment(attachment_id):
            plan.missing_files += 1
            continue
        if attachment_id in listed:
            plan.listed_again += 1
            continue
        listed.add(attachment_id)
        attachment = Attachment(
            ref=attachment_id,
            title=_text(row.get("title")),
            kind=kind,
            primary=_flag(row.get("primary")),
            created_at=_text(row.get("created_at")),
        )
        (plan.photos_of if kind == PHOTO else plan.documents_of)[owner].append(attachment)
    return plan


def _map_entities(
    raw_entities: list[dict],
    types: dict[str | None, dict],
    details: _Details,
    currency: str | None,
    fitted: _Fitted,
) -> tuple[dict[str, Entity], _EntityCounts]:
    """The export's entities by id, in its order; one without a UUID id, or
    with the id of an earlier one, is left out."""

    counts = _EntityCounts(
        custom_types={
            _text(row.get("name")) or "unnamed": 0
            for row in types.values()
            if not _text(row.get("name")).startswith("global.")
        }
    )
    entities: dict[str, Entity] = {}
    for raw in raw_entities:
        ref = _id(raw.get("id"))
        if ref is None or not _UUID.fullmatch(ref) or ref in entities:
            continue
        entities[ref] = _map_entity(ref, raw, types, details, currency, fitted, counts)
    return entities, counts


def _map_entity(
    ref: str,
    raw: dict,
    types: dict[str | None, dict],
    details: _Details,
    currency: str | None,
    fitted: _Fitted,
    counts: _EntityCounts,
) -> Entity:
    entity_type = types.get(_id(raw.get("entity_type_entities")))
    if entity_type is None:
        counts.unknown_types += 1
    elif not _text(entity_type.get("name")).startswith("global."):
        custom = _text(entity_type.get("name")) or "unnamed"
        counts.custom_types[custom] = counts.custom_types.get(custom, 0) + 1
    if raw.get("entity_location_entities"):
        counts.location_overrides += 1
    asset_id = raw.get("asset_id")
    if (
        isinstance(asset_id, bool)
        or not isinstance(asset_id, int)
        or not 1 <= asset_id <= MAX_ASSET_ID
    ):
        asset_id = None
        counts.missing_asset_ids += 1
    cut, joined = fitted.cut, fitted.joined
    attachments = details.attachments
    name = _short(raw.get("name"), NAME_MAX_LENGTH, cut, joined)
    entity = Entity(
        ref=ref,
        parent_ref=_id(raw.get("entity_children")),
        name=name or UNTITLED,
        # With no name: named by its class's template (Homebox's have none: by its maker and model).
        name_is_auto=not name,
        notes=_short(_notes(raw, details.fields_of.get(ref, []), currency), NOTES_MAX_LENGTH, cut),
        status="gone" if _flag(raw.get("archived")) or _sale(raw, None) else "owned",
        quantity=_quantity(raw.get("quantity", 1), fitted.odd_quantities),
        manufacturer=_short(raw.get("manufacturer"), TEXT_MAX_LENGTH, cut, joined),
        model=_short(raw.get("model_number"), TEXT_MAX_LENGTH, cut, joined),
        serial_number=_short(raw.get("serial_number"), TEXT_MAX_LENGTH, cut, joined),
        purchased_at=_date(raw.get("purchase_date")),
        price=_money(raw.get("purchase_price")),
        vendor=_short(raw.get("purchase_from"), TEXT_MAX_LENGTH, cut, joined),
        warranty_until=_date(raw.get("warranty_expires")),
        asset_id=asset_id,
        created_at=_instant(raw.get("created_at")),
        tags=_tags(details.tags_of.get(ref, []), fitted.capped),
        photos=sorted(
            attachments.photos_of.get(ref, []), key=lambda item: (not item.primary, item.created_at)
        ),
        documents=sorted(attachments.documents_of.get(ref, []), key=lambda item: item.created_at),
        maintenance=_capped_maintenance(details.maintenance_of.get(ref, []), ref, fitted),
    )
    if entity.price is not None and entity.price >= PRICE_LIMIT:
        entity.price = None
        fitted.dropped_prices.append(ref)
    return entity


def _capped_maintenance(entries: list[Maintenance], ref: str, fitted: _Fitted) -> list[Maintenance]:
    if len(entries) > MAINTENANCE_MAX:
        fitted.maintenance_capped.append(ref)
    return entries[:MAINTENANCE_MAX]


def _custom_type_notices(custom_types: dict[str, int]) -> list[Notice]:
    """One warning per custom type, the first ``CUSTOM_TYPES_LISTED`` by name;
    the rest in one."""

    notices = []
    ordered = sorted(custom_types.items())
    for name, count in ordered[:CUSTOM_TYPES_LISTED]:
        name = name[:TEXT_MAX_LENGTH]
        notices.append(
            Notice(
                "custom_type",
                f"Homebox type “{name}” is not carried over: its things are imported "
                "as plain things"
                if count
                else f"Homebox type “{name}” is not carried over (no thing uses it)",
                count,
            )
        )
    if rest := ordered[CUSTOM_TYPES_LISTED:]:
        notices.append(
            Notice(
                "custom_type",
                f"{len(rest)} more Homebox types are not carried over: their things are "
                "imported as plain things",
                sum(count for _name, count in rest),
            )
        )
    return notices


def _notices(
    archive: HomeboxArchive,
    fitted: _Fitted,
    attachments: _AttachmentPlan,
    counts: _EntityCounts,
    orphans: int,
    cyclic: int,
    duplicates: int,
) -> list[Notice]:
    """One warning per kind of change the import makes, with how often; none
    for a kind that did not occur."""

    candidates = (
        ("unknown_type", "Things of an unknown Homebox type become items", counts.unknown_types),
        (
            "asset_id_missing",
            "Things without an asset id in Homebox get the next free number",
            counts.missing_asset_ids,
        ),
        (
            "asset_id_duplicate",
            "Asset ids used twice in the export: the later things get new numbers",
            duplicates,
        ),
        (
            "location_override",
            "Things with their own location inside another item: kept inside that item",
            counts.location_overrides,
        ),
        (
            "parent_missing",
            "Things whose parent is not in the export: imported at the top level",
            orphans,
        ),
        (
            "parent_cycle",
            "Things whose parents form a loop: imported at the top level",
            cyclic,
        ),
        (
            "quantity_rounded",
            "Quantities that are not a whole number from 0 to 1,000,000 were changed",
            len(fitted.odd_quantities),
        ),
        (
            "text_shortened",
            (
                "Texts longer than a thing allows (names and details 200 characters, "
                "notes 20,000) were shortened"
            ),
            len(fitted.cut),
        ),
        (
            "text_joined",
            "Names, tags and details written on several lines or with tabs were made one line",
            len(fitted.joined),
        ),
        (
            "tags_capped",
            f"Things with more than {TAGS_MAX} tags keep the first {TAGS_MAX}",
            len(fitted.capped),
        ),
        (
            "price_dropped",
            "Prices too large to keep were left out",
            len(fitted.dropped_prices),
        ),
        (
            "maintenance_capped",
            (
                f"Things with more than {MAINTENANCE_MAX} maintenance entries keep the first"
                f" {MAINTENANCE_MAX}"
            ),
            len(fitted.maintenance_capped),
        ),
        (
            "attachment_missing",
            "Attachments listed in the export but missing from the ZIP: skipped",
            attachments.missing_files,
        ),
        (
            "attachment_duplicate",
            (
                "Attachments listed more than once: imported once, with the first thing "
                "that lists them"
            ),
            attachments.listed_again,
        ),
        (
            "entry_ignored",
            "Files in the ZIP outside the export's layout: ignored",
            archive.ignored_entries,
        ),
    )
    return [Notice(code, message, count) for code, message, count in candidates if count]


def _ignored_tables(archive: HomeboxArchive) -> list[Notice]:
    """Homebox's templates and notifiers, read only to say they are left out."""

    notices = []
    for name, label in (
        ("entity_templates.json", "templates"),
        ("notifiers.json", "notifiers"),
    ):
        count = len(_table(archive, name))
        if count:
            notices.append(Notice(f"{label}_ignored", f"Homebox {label} are not imported", count))
    return notices


def open_export(
    path: Path, limits: ImportLimits, currency: str | None = None
) -> tuple[HomeboxArchive, HomeboxExport]:
    """Run under ``export_slot``. ``currency`` is what the export's prices are
    in (Homebox records none): a sale written into the notes names it."""

    archive = HomeboxArchive(path, limits)
    try:
        return archive, read_export(archive, currency)
    except BaseException:
        archive.close()
        raise
