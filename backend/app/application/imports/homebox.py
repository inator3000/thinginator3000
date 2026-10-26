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

The mapping (Homebox 0.27): an entity is a Thing; an entity of a location
type is a place; ``entity_children`` holds the entity's *parent* id (ent's
column for the ``children`` edge), so nesting is kept. Homebox's zero dates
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

import asyncio
import json
import math
import re
import struct
import weakref
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Self

import anyio

from app.application.errors import (
    import_archive_too_large,
    import_export_too_complex,
    import_invalid_archive,
)
from app.application.text import one_line
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.things import (
    NAME_MAX_LENGTH,
    NOTES_MAX_LENGTH,
    QUANTITY_MAX,
    TAG_MAX_LENGTH,
    TAGS_MAX,
    TEXT_MAX_LENGTH,
)
from app.ports.imports import ImportLimits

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
_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, anyio.CapacityLimiter] = (
    weakref.WeakKeyDictionary()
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
# The central directory read to count the entries: at most this much per
# allowed entry (a Homebox entry's record is ~150 bytes: a 48-character name,
# a ZIP64 or timestamp extra field).
CENTRAL_DIRECTORY_BYTES_PER_ENTRY = 1024
_CENTRAL_RECORD = struct.Struct("<4s24xHHH12x")  # 46 bytes: the lengths that follow it
_CENTRAL_SIGNATURE = b"PK\x01\x02"


class AttachmentUnreadable(Exception):
    """An attachment entry that cannot be read (bad CRC, encrypted, unknown
    compression) or is larger than allowed: skipped with a warning."""


def _count_entries(handle, limits: ImportLimits) -> None:
    """Refuse an archive with more than ``max_entries`` entries before
    ``zipfile`` indexes it (~600 bytes of objects per entry, built for all of
    them first).

    The central directory is found the way ``zipfile`` finds it (its own
    end-record reader; ZIP64 and data prepended to the archive included) and
    walked record by record over the same bytes ``zipfile`` then parses, so
    the count cannot be understated: the end record's own entry count is not
    what ``zipfile`` reads. A directory larger than
    ``CENTRAL_DIRECTORY_BYTES_PER_ENTRY`` per allowed entry is refused
    without reading it.
    """

    end = zipfile._EndRecData(handle)  # zipfile's own end-record reader
    if not end:
        raise zipfile.BadZipFile("no end of central directory record")
    size = end[zipfile._ECD_SIZE]
    too_large = import_archive_too_large(limits.max_entries, limits.max_uncompressed_bytes)
    if (
        end[zipfile._ECD_ENTRIES_TOTAL] > limits.max_entries
        or size > limits.max_entries * CENTRAL_DIRECTORY_BYTES_PER_ENTRY
    ):
        raise too_large
    # Where zipfile starts reading it: the end record's place less its size.
    # ``_ECD_LOCATION`` is the ZIP64 record's place on Python 3.14 (3.13 kept
    # the classic record's and subtracted later); the ZIP64 tests, with and
    # without data before the archive, fail on an interpreter that differs.
    start = end[zipfile._ECD_LOCATION] - size
    if start < 0:
        raise zipfile.BadZipFile("bad offset for the central directory")
    handle.seek(start)
    directory = handle.read(size)
    at = count = 0
    while at < size:
        header = directory[at : at + _CENTRAL_RECORD.size]
        if len(header) != _CENTRAL_RECORD.size:
            raise zipfile.BadZipFile("truncated central directory")
        signature, name, extra, comment = _CENTRAL_RECORD.unpack(header)
        if signature != _CENTRAL_SIGNATURE:
            raise zipfile.BadZipFile("bad central directory record")
        count += 1
        if count > limits.max_entries:
            raise too_large
        at += _CENTRAL_RECORD.size + name + extra + comment


class HomeboxArchive:
    """An opened export: its entry index, bounded reads of the known entries."""

    def __init__(self, path: Path, limits: ImportLimits) -> None:
        try:
            with path.open("rb") as handle:
                _count_entries(handle, limits)
            self._zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError, ValueError, struct.error) as error:
            raise import_invalid_archive("not_a_zip") from error
        try:
            self._index(limits)
        except BaseException:
            self._zip.close()
            raise

    def _index(self, limits: ImportLimits) -> None:
        self._limits = limits
        self._json_bytes_left = limits.max_json_bytes
        self._json_containers_left = limits.max_json_containers
        infos = self._zip.infolist()
        if len(infos) > limits.max_entries or (
            sum(info.file_size for info in infos) > limits.max_uncompressed_bytes
        ):
            raise import_archive_too_large(limits.max_entries, limits.max_uncompressed_bytes)
        self.json_entries: dict[str, zipfile.ZipInfo] = {}
        self.attachment_entries: dict[str, zipfile.ZipInfo] = {}
        self.ignored_entries = 0
        for info in infos:
            name = info.filename
            attachment = _ATTACHMENT_ENTRY.fullmatch(name)
            if name in JSON_FILES and not info.is_dir():
                target, key = self.json_entries, name
            elif attachment and not info.is_dir():
                target, key = self.attachment_entries, attachment.group(1)
            else:
                # Folders, other files, names with ``..`` or a leading ``/``:
                # never read, never written anywhere.
                if not info.is_dir():
                    self.ignored_entries += 1
                continue
            if key in target:
                raise import_invalid_archive("duplicate_entry")
            target[key] = info
        if "manifest.json" not in self.json_entries or "entities.json" not in self.json_entries:
            raise import_invalid_archive("missing_manifest")
        if sum(info.file_size for info in self.json_entries.values()) > limits.max_json_bytes:
            self._too_complex()

    def _too_complex(self):
        raise import_export_too_complex(
            self._limits.max_json_bytes, self._limits.max_json_containers, self._limits.max_things
        )

    def check_things(self, count: int) -> None:
        """What a run keeps in memory grows with the Things: at most ``max_things``."""

        if count > self._limits.max_things:
            self._too_complex()

    def close(self) -> None:
        self._zip.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()

    def _read(self, info: zipfile.ZipInfo, limit: int) -> bytes:
        # The declared size is checked first; the read is bounded as well,
        # whatever the header claims.
        if info.file_size > limit:
            raise AttachmentUnreadable("too_large")
        try:
            with self._zip.open(info) as handle:
                data = handle.read(limit + 1)
        except (zipfile.BadZipFile, RuntimeError, NotImplementedError, OSError, EOFError) as error:
            raise AttachmentUnreadable("unreadable") from error
        if len(data) > limit:
            raise AttachmentUnreadable("too_large")
        return data

    def read_json(self, name: str) -> Any:
        info = self.json_entries.get(name)
        if info is None:
            return [] if name != "manifest.json" else {}
        try:
            data = self._read(info, self._json_bytes_left)
        except AttachmentUnreadable as error:
            if str(error) == "too_large":
                self._too_complex()
            raise import_invalid_archive(f"unreadable:{name}") from error
        self._json_bytes_left -= len(data)
        # Every object or array the parse would build, and then some (a
        # bracket inside a string counts too): counted before it is built.
        self._json_containers_left -= data.count(b"{") + data.count(b"[")
        if self._json_containers_left < 0:
            self._too_complex()
        try:
            return json.loads(data)
        except (ValueError, UnicodeDecodeError, RecursionError) as error:
            raise import_invalid_archive(f"bad_json:{name}") from error

    def has_attachment(self, attachment_id: str) -> bool:
        return attachment_id in self.attachment_entries

    def read_attachment(self, attachment_id: str, max_bytes: int) -> bytes:
        info = self.attachment_entries.get(attachment_id)
        if info is None:
            raise AttachmentUnreadable("missing")
        return self._read(info, max_bytes)


@dataclass
class Attachment:
    ref: str
    title: str
    # ``photo`` or a document kind (manual, receipt, warranty, other).
    kind: str
    primary: bool
    created_at: str


@dataclass
class Maintenance:
    name: str
    description: str
    on: date | None
    scheduled: bool
    cost: Decimal | None


@dataclass
class Entity:
    ref: str
    parent_ref: str | None
    is_place: bool
    name: str
    notes: str | None
    status: str
    quantity: int
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    purchased_at: date | None
    price: Decimal | None
    vendor: str | None
    warranty_until: date | None
    asset_id: int | None
    created_at: datetime | None
    tags: list[str] = field(default_factory=list)
    photos: list[Attachment] = field(default_factory=list)
    documents: list[Attachment] = field(default_factory=list)
    maintenance: list[Maintenance] = field(default_factory=list)

    @property
    def import_ref(self) -> str:
        return f"{SOURCE}:{self.ref}"


@dataclass
class Notice:
    code: str
    message: str
    count: int = 1

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "count": self.count}


@dataclass
class HomeboxExport:
    # Parents before their children.
    entities: list[Entity]
    warnings: list[Notice]
    exported_at: str | None
    skipped_thumbnails: int
    custom_fields: int

    @property
    def maintenance_count(self) -> int:
        return sum(len(entity.maintenance) for entity in self.entities)


_SURROGATE = re.compile(r"[\ud800-\udfff]")


def _text(value: Any) -> str:
    """A text of the export, safe to store: PostgreSQL text and JSONB refuse
    NUL (Homebox's SQLite store keeps it), and a lone surrogate (only a
    hand-edited export has one) cannot be encoded at all."""

    if not isinstance(value, str):
        return ""
    return _SURROGATE.sub("\ufffd", value.replace("\x00", "")).strip()


def _id(value: Any) -> str | None:
    """An id of the export: Homebox writes them as strings; anything else is none."""

    return value if isinstance(value, str) and value else None


def _line(value: Any, joined: list[str]) -> str:
    """A text of the export for a one-line field; ``joined`` collects the
    ones that were not one line."""

    text = _text(value)
    single = one_line(text).strip()
    if single != text:
        joined.append(text)
    return single


def _short(value: Any, limit: int, cut: list[str], joined: list[str] | None = None) -> str | None:
    text = _text(value) if joined is None else _line(value, joined)
    if not text:
        return None
    if len(text) > limit:
        cut.append(text)
        return text[:limit].rstrip()
    return text


def _date(value: Any) -> date | None:
    """The calendar day of a Homebox time; its zero time (year 1) is empty."""

    text = _text(value)
    if len(text) < 10:
        return None
    try:
        day = date.fromisoformat(text[:10])
    except ValueError:
        return None
    return day if day.year >= 1000 else None


def _instant(value: Any) -> datetime | None:
    text = _text(value)
    if not text:
        return None
    # Go writes nanoseconds; Python reads at most microseconds.
    text = re.sub(r"(\.\d{6})\d+", r"\1", text).replace("Z", "+00:00")
    try:
        moment = datetime.fromisoformat(text)
    except ValueError:
        return None
    if moment.year < 1000:
        return None
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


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


def _quantity(value: Any, odd: list[Any]) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1
    if isinstance(value, int):
        # Any size json reads (10**400 has no float).
        whole = min(max(value, 1), QUANTITY_MAX)
        if whole != value:
            odd.append(value)
        return whole
    if not math.isfinite(value):
        odd.append(value)
        return QUANTITY_MAX if value == math.inf else 1
    whole = min(max(round(value), 1), QUANTITY_MAX)
    if whole != value:
        odd.append(value)
    return whole


def _tags(names: list[str], capped: list[str]) -> list[str]:
    """One tag per name whatever its case (the first spelling), at most ``TAGS_MAX``."""

    distinct = list({name.casefold(): name for name in reversed(names) if name}.values())[::-1]
    if len(distinct) > TAGS_MAX:
        capped.append(names[0])
    return distinct[:TAGS_MAX]


def _attachment_kind(kind: Any) -> str | None:
    if not isinstance(kind, str):
        return "other"
    if kind == PHOTO:
        return PHOTO
    if kind == THUMBNAIL:
        return None
    return DOCUMENT_KINDS.get(kind, "other")


def _rows(value: Any) -> list[dict]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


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
    return HomeboxExport(
        entities=ordered,
        warnings=warnings,
        exported_at=_short(manifest.get("exportedAt"), 64, []),
        skipped_thumbnails=details.attachments.skipped_thumbnails,
        custom_fields=details.custom_fields,
    )


def _read_manifest(archive: HomeboxArchive) -> dict:
    manifest = archive.read_json("manifest.json")
    if not isinstance(manifest, dict) or manifest.get("schemaVersion") != SCHEMA_VERSION:
        raise import_invalid_archive("unsupported_schema_version")
    return manifest


def _read_types(archive: HomeboxArchive) -> dict[str | None, dict]:
    types = {_id(row.get("id")): row for row in _table(archive, "entity_types.json")}
    types.pop(None, None)
    return types


def _read_details(archive: HomeboxArchive, fitted: _Fitted) -> _Details:
    tags_of = _read_tags(archive, fitted)
    fields_of, custom_fields = _read_fields(archive)
    return _Details(
        tags_of=tags_of,
        fields_of=fields_of,
        custom_fields=custom_fields,
        maintenance_of=_read_maintenance(archive),
        attachments=_read_attachments(archive),
    )


def _read_tags(archive: HomeboxArchive, fitted: _Fitted) -> dict[str | None, list[str]]:
    """Each entity's tag names: ``tags.json`` joined through ``tag_entities.json``."""

    names = {
        _id(row.get("id")): _line(row.get("name"), fitted.joined)
        for row in _table(archive, "tags.json")
    }
    names.pop(None, None)
    tags_of: dict[str | None, list[str]] = defaultdict(list)
    for row in _table(archive, "tag_entities.json"):
        name = names.get(_id(row.get("tag_id")))
        if name:
            tags_of[_id(row.get("entity_id"))].append(name[:TAG_MAX_LENGTH].strip())
    return tags_of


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


def _read_maintenance(archive: HomeboxArchive) -> dict[str | None, list[Maintenance]]:
    maintenance_of: dict[str | None, list[Maintenance]] = defaultdict(list)
    for row in _table(archive, "maintenance_entries.json"):
        done_on = _date(row.get("date"))
        scheduled_on = _date(row.get("scheduled_date"))
        maintenance_of[_id(row.get("entity_id"))].append(
            Maintenance(
                name=_text(row.get("name")) or "Maintenance",
                description=_text(row.get("description")),
                on=done_on or scheduled_on,
                scheduled=done_on is None and scheduled_on is not None,
                cost=_money(row.get("cost")),
            )
        )
    return maintenance_of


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
    entity = Entity(
        ref=ref,
        parent_ref=_id(raw.get("entity_children")),
        is_place=bool(entity_type and _flag(entity_type.get("is_location"))),
        name=_short(raw.get("name"), NAME_MAX_LENGTH, cut, joined) or "Unnamed",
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
        maintenance=sorted(
            details.maintenance_of.get(ref, []), key=lambda item: item.on or date.min
        ),
    )
    if entity.price is not None and entity.price >= PRICE_LIMIT:
        entity.price = None
        fitted.dropped_prices.append(ref)
    return entity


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
            "Quantities that are not a whole number of at least 1 were rounded",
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


def _parents_first(entities: dict[str, Entity]) -> tuple[list[Entity], int, int]:
    """Entities with every parent before its children; one whose parent is
    missing, or whose parents loop, goes to the top level."""

    children: dict[str | None, list[Entity]] = defaultdict(list)
    orphans = 0
    for entity in entities.values():
        if entity.parent_ref is not None and entity.parent_ref not in entities:
            entity.parent_ref = None
            orphans += 1
        children[entity.parent_ref].append(entity)
    ordered: list[Entity] = []
    seen: set[str] = set()

    def walk(roots: list[Entity]) -> None:
        stack = list(reversed(roots))
        while stack:
            entity = stack.pop()
            if entity.ref in seen:
                continue
            seen.add(entity.ref)
            ordered.append(entity)
            stack.extend(reversed(children.get(entity.ref, [])))

    walk(children.get(None, []))
    cyclic = 0
    for entity in entities.values():
        if entity.ref not in seen:
            # Only a loop of parents is never reached from the top level.
            entity.parent_ref = None
            cyclic += 1
            walk([entity])
    return ordered, orphans, cyclic


def _duplicate_asset_ids(entities: list[Entity]) -> int:
    seen: set[int] = set()
    duplicates = 0
    for entity in entities:
        if entity.asset_id is None:
            continue
        if entity.asset_id in seen:
            entity.asset_id = None
            duplicates += 1
        else:
            seen.add(entity.asset_id)
    return duplicates


def export_slot() -> anyio.CapacityLimiter:
    """One export read at a time in the process: the upload holds it through
    its preview, the worker while it parses. Waiting holds no worker thread."""

    loop = asyncio.get_running_loop()
    slot = _SLOTS.get(loop)
    if slot is None:
        slot = _SLOTS[loop] = anyio.CapacityLimiter(1)
    return slot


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
