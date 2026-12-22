"""Thinginator's own export (``app.application.exports``) read back into Things.

The archive comes from anywhere: every value is taken as it is found and made
to fit, so a hand-edited file can never stop an import or leave a Thing nobody
can save. What cannot be used is left out with a warning. Which classes, fields
and history a Thing brings is read here; what they become in this workspace is
``own_commit``'s.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from uuid import UUID

from pydantic import ValidationError

from app.application.builtin_fields import every_field
from app.application.classes import values as field_values
from app.application.classes.follow import COLUMN_FIELD_TYPES
from app.application.classes.state import number_text
from app.application.errors import (
    InvalidInputError,
    import_invalid_archive,
    import_unsupported_version,
)
from app.application.exports import format as export_format
from app.application.imports.homebox import HomeboxExport
from app.application.imports.reading import (
    Attachment,
    Entity,
    ExportArchive,
    Maintenance,
    Notice,
    clean_text,
    clear_duplicate_asset_ids,
    day_of,
    distinct_tags,
    instant_of,
    line_text,
    object_rows,
    parents_first,
    short_text,
    str_id,
    whole_quantity,
)
from app.application.lists.commands import MAX_LISTS
from app.application.maintenance.recurrence import ANCHORS, UNITS
from app.application.text import one_line
from app.application.things.builtin import BLOCKS
from app.application.things.field_values import MAX_NUMBER
from app.application.things.purchases import unit_price
from app.application.things.tags import TagSpec, with_ancestors
from app.contracts import lists as list_contract
from app.contracts import maintenance as maintenance_contract
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.card_icon import ICON_MAX_LENGTH, is_card_icon
from app.contracts.classes import (
    CHOICE_OPTION_LENGTH,
    CHOICE_OPTIONS_MAX,
    FieldType,
    ref_key,
)
from app.contracts.currencies import is_currency
from app.contracts.links import web_link
from app.contracts.lists import (
    DEFAULT_COLUMNS,
    MANUAL,
    MAX_COLUMNS,
    MAX_ITEMS,
    MAX_PINS,
    ListIn,
)
from app.contracts.maintenance import MAINTENANCE_MAX, MAINTENANCE_SERIES_MAX
from app.contracts.name_templates import (
    TEMPLATE_MAX_LENGTH,
    UNTITLED,
    field_names,
    unknown_tokens,
    without_tokens,
)
from app.contracts.purchases import PURCHASE_MAX
from app.contracts.things import (
    NAME_MAX_LENGTH,
    NOTES_MAX_LENGTH,
    TAG_MAX_LENGTH,
    TEXT_MAX_LENGTH,
)
from app.ports.imports import ImportLimits
from db.models import (
    DOCUMENT_KINDS,
    TAG_COLORS,
    THING_STATUSES,
    name_key,
    utc_now,
)

TAG_COLOR_NAMES = frozenset(TAG_COLORS)

SOURCE = "thinginator"
PRICE_LIMIT = Decimal(10**12)  # Numeric(14, 2)
# A purchase's ``total`` (Numeric(20, 2)): any price of one times any quantity.
TOTAL_LIMIT = Decimal(10**18)
# The contract's bounds of a class (``contracts.classes``) and of what one
# Thing carries (``contracts.things``).
CLASS_NAME_MAX = 120
FIELD_NAME_MAX = 80
UNIT_MAX = 16
DESCRIPTION_MAX = 2000
FIELDS_MAX = 64
SLOT_MIN_MAX = 100
SLOT_MAX_MAX = 1000
ACCEPTS_MAX = 32
THING_CLASSES_MAX = 16
THING_VALUES_MAX = 128
VALUE_MAX = 2000
# Named in a preview and kept for a run; a household has far fewer.
CLASSES_MAX = 500
# Each is placed against the whole tree, in one transaction.
UNUSED_TAGS_MAX = 2000
EVENT_PAYLOAD_MAX_BYTES = 64 * 1024
EVENT_PAYLOAD_MAX_DEPTH = 16

_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_THING_ID = re.compile(r"t[1-9][0-9]{0,8}")
_FILE_ENTRY = re.compile(r"(files/[1-9][0-9]{0,8}(?:\.[a-z]{3,4})?)")
# A class's or a field's id in the export: the preview names it back.
_REF = re.compile(r"[A-Za-z0-9_-]{1,64}")
_EVENT_TYPE = re.compile(r"[a-z_]{1,32}")
_SAVE = re.compile(r"s[1-9][0-9]{0,8}")
# The history entries one save writes with the same ``save_id``.
SAVED_KINDS = ("updated", "fields_changed")
# The class field types an import brings; a field of another is left out,
# with its values. A built-in block takes all but slots.
IMPORTED_TYPES = tuple(kind.value for kind in FieldType)
BUILTIN_TYPES = tuple(kind for kind in IMPORTED_TYPES if kind != FieldType.ITEM)
# The columns a field may follow, by the type of field that may.
FOLLOWED_COLUMNS = {
    item.column: COLUMN_FIELD_TYPES[item.type]
    for item in every_field()
    if item.type in COLUMN_FIELD_TYPES
}
# The history entry Homebox imports wrote per maintenance entry until 0014.
HISTORY_MAINTENANCE = "maintenance"


class OwnArchive(ExportArchive):
    # ``missing.json`` is known and never read: the files it names are counted
    # where a Thing lists them.
    JSON_FILES = frozenset(
        {
            export_format.MANIFEST_ENTRY,
            export_format.THINGS_ENTRY,
            export_format.LISTS_ENTRY,
            export_format.MISSING_ENTRY,
        }
    )
    ATTACHMENT_ENTRY = _FILE_ENTRY
    EXPECTED = "a Thinginator export"


@dataclass
class OwnPurchase:
    """One time a Thing was bought (``thing_purchases``)."""

    purchased_at: date | None
    vendor: str | None
    link: str | None
    quantity: int
    total: Decimal | None
    currency: str | None
    created_at: datetime | None
    # The Thing's own purchase fields read as this one.
    shown: bool = False
    # The document that is its receipt, by its entry in the archive.
    receipt: str | None = None


@dataclass
class OwnField:
    ref: str
    name: str
    type: str
    unit: str | None = None
    required: bool = False
    min_count: int = 0
    max_count: int | None = None
    # Older exports name one class (``"accepts": "c3"``), newer ones a list.
    accepts_refs: list[str] = field(default_factory=list)
    # A choice's options (at least one), as its menu lists them.
    options: list[str] = field(default_factory=list)
    # The value a Thing starts with, as the field stores it.
    default: str | None = None
    # What it follows, one of the two at most: a field of the export or a column.
    follows_ref: str | None = None
    follows_column: str | None = None

    @property
    def follows(self) -> bool:
        return self.follows_ref is not None or self.follows_column is not None


@dataclass
class OwnClass:
    ref: str
    name: str
    description: str | None
    fields: list[OwnField]
    name_template: str | None = None
    # The export's id of the class it extends.
    extends: str | None = None
    # Its Things are counted (``true`` in the export; anything else is not).
    counted: bool = False
    # Its template named a field the import leaves out (one it cannot read):
    # those tokens are gone, and its Things keep the names they came with.
    names_kept: bool = False


@dataclass
class OwnBuiltin:
    hidden: list[str]
    fields: list[OwnField]


@dataclass
class OwnValue:
    field_ref: str
    text: str
    number: Decimal | None = None


@dataclass
class OwnSlotLimit:
    field_ref: str
    min_count: int
    max_count: int | None


@dataclass
class OwnEvent:
    type: str
    at: datetime | None
    payload: dict
    # The export's name for the save that wrote it (``s1``): entries of one save share it.
    save: str | None = None


@dataclass
class OwnArchivedValue:
    """A value the Thing kept from a field it lost (``things.archive``)."""

    class_name: str
    field_name: str
    type: str
    unit: str | None
    value: str
    reason: str
    archived_at: datetime | None


@dataclass
class OwnEntity(Entity):
    currency: str | None = None
    updated_at: datetime | None = None
    details_shown: bool = True
    purchase_shown: bool = True
    class_refs: list[str] = field(default_factory=list)
    values: list[OwnValue] = field(default_factory=list)
    # The fields changed by hand on it, which follow no more there.
    unfollowed: list[str] = field(default_factory=list)
    slot_ref: str | None = None
    slot_limits: list[OwnSlotLimit] = field(default_factory=list)
    events: list[OwnEvent] = field(default_factory=list)
    maintenance_series: list[OwnSeries] = field(default_factory=list)
    purchases: list[OwnPurchase] = field(default_factory=list)
    archived_values: list[OwnArchivedValue] = field(default_factory=list)


@dataclass
class OwnSeries:
    """A Thing's repeating maintenance: its rule and template."""

    ref: str
    title: str
    notes: str | None
    cost: Decimal | None
    currency: str | None
    every: int
    unit: str
    anchor: str
    starts_on: date


@dataclass
class OwnListItem:
    thing_ref: str
    note: str | None = None


@dataclass
class OwnList:
    """A list of the export, its name and settings as the contract takes them
    (``ListIn``); a static one's Things by their export ids, in its order."""

    name: str
    kind: str
    view: str
    columns: list[str]
    sort: str
    description: str | None = None
    sort_field: str | None = None
    direction: str | None = None
    q: str = ""
    status: str | None = None
    tag: str | None = None
    # A dynamic list's place filter: none, or the place's export id; a place
    # that is not among the export's Things (``place_gone``) finds nothing.
    place_ref: str | None = None
    place_gone: bool = False
    items: list[OwnListItem] = field(default_factory=list)
    # The columns held at the table's left edge after Name; an export from before has none.
    pins: list[str] = field(default_factory=list)


@dataclass
class OwnRule:
    """A maintenance rule of the export: its name, search and whether it is muted."""

    name: str
    q: str
    muted: bool = False


@dataclass
class OwnExport(HomeboxExport):
    classes: list[OwnClass] = field(default_factory=list)
    builtin: dict[str, OwnBuiltin] = field(default_factory=dict)
    app_version: str | None = None
    export_id: str = ""
    lists: list[OwnList] = field(default_factory=list)
    rules: list[OwnRule] = field(default_factory=list)
    # The classes a new Thing gets, by their export ids.
    default_classes: list[str] = field(default_factory=list)


@dataclass
class _Left:
    """What was left out or changed to fit, one count per kind: each is one warning."""

    joined: list[str] = field(default_factory=list)
    cut: list[str] = field(default_factory=list)
    quantities: list[Any] = field(default_factory=list)
    capped: list[str] = field(default_factory=list)
    prices: int = 0
    details: int = 0
    things: int = 0
    classes: int = 0
    fields: int = 0
    values: int = 0
    events: int = 0
    maintenance: int = 0
    purchases: int = 0
    files_missing: int = 0
    files_again: int = 0
    lists: int = 0
    list_details: int = 0
    list_items: int = 0
    list_items_missing: int = 0
    list_places_missing: int = 0
    rules: int = 0
    tags: int = 0
    # The export is from before fields' defaults and links were in the file.
    no_defaults: bool = False

    def notices(self, archive: OwnArchive, orphans: int, cyclic: int, duplicates: int) -> list:
        candidates = (
            ("thing_left_out", "Things without a usable id were left out", self.things),
            ("class_left_out", "Classes that could not be read were left out", self.classes),
            ("field_left_out", "Class fields that could not be read were left out", self.fields),
            ("value_left_out", "Field values that could not be used were left out", self.values),
            ("event_left_out", "History entries that could not be read were left out", self.events),
            (
                "maintenance_left_out",
                f"Maintenance entries past {MAINTENANCE_MAX} on a thing were left out",
                self.maintenance,
            ),
            (
                "purchase_left_out",
                f"Purchases past {PURCHASE_MAX} on a thing were left out",
                self.purchases,
            ),
            ("price_dropped", "Prices that could not be used were left out", self.prices),
            ("detail_left_out", "Details that could not be used were left out", self.details),
            ("parent_missing", "Things whose parent is not in the export: at the top", orphans),
            ("parent_cycle", "Things whose parents form a loop: at the top", cyclic),
            ("asset_id_duplicate", "Asset ids used twice: later things get new ones", duplicates),
            ("quantity_rounded", "Quantities out of range were changed", len(self.quantities)),
            ("text_shortened", "Texts longer than allowed were shortened", len(self.cut)),
            ("text_joined", "Texts on several lines were made one line", len(self.joined)),
            ("tags_capped", "Things with too many tags keep the first ones", len(self.capped)),
            (
                "tag_left_out",
                f"Tags no thing has, past the first {UNUSED_TAGS_MAX}, were left out",
                self.tags,
            ),
            ("list_left_out", "Lists that could not be read were left out", self.lists),
            (
                "rule_left_out",
                "Maintenance rules that could not be read were left out",
                self.rules,
            ),
            (
                "list_detail_left_out",
                "List settings that could not be used were left out",
                self.list_details,
            ),
            (
                "list_item_left_out",
                f"List items named twice or past {MAX_ITEMS} on a list were left out",
                self.list_items,
            ),
            (
                "list_item_missing",
                "List items whose thing is not in the export were left out",
                self.list_items_missing,
            ),
            (
                "list_place_missing",
                "Lists whose place is not in the export find nothing",
                self.list_places_missing,
            ),
            (
                "defaults_not_in_file",
                (
                    "An earlier version made this export: it does not say which default "
                    "values the classes' fields have, nor which fields follow another. "
                    "Set those here by hand"
                ),
                int(self.no_defaults),
            ),
            ("attachment_missing", "Files listed but missing from the ZIP", self.files_missing),
            ("attachment_duplicate", "Files listed twice: imported once", self.files_again),
            (
                "entry_ignored",
                "Files in the ZIP outside the layout: ignored",
                archive.ignored_entries,
            ),
        )
        return [Notice(code, message, count) for code, message, count in candidates if count]


def _int_in(value: Any, low: int, high: int) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if low <= value <= high else None


def _read_manifest(archive: OwnArchive) -> dict:
    manifest = archive.read_json(export_format.MANIFEST_ENTRY)
    if not isinstance(manifest, dict) or manifest.get("format") != export_format.FORMAT:
        raise import_invalid_archive("not_this_format", archive.EXPECTED)
    version = manifest.get("version")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        raise import_invalid_archive("bad_version", archive.EXPECTED)
    if version > export_format.VERSION:
        raise import_unsupported_version(_capped_int(version), export_format.VERSION)
    return manifest


def _capped_int(version: int) -> int:
    # Any size json reads goes in an answer's params as a number it can hold.
    return min(version, 2**31 - 1)


def _ref(value: Any) -> str | None:
    """The export's id of a class or a field; one of another shape is none."""

    return value if isinstance(value, str) and _REF.fullmatch(value) else None


def _export_id(manifest: dict, archive: OwnArchive) -> str:
    value = manifest.get("export_id")
    if not isinstance(value, str) or not _UUID.fullmatch(value):
        raise import_invalid_archive("bad_export_id", archive.EXPECTED)
    return value


def _read_field(
    raw: dict, seen: set[str], left: _Left, allowed: tuple[str, ...]
) -> OwnField | None:
    ref = _ref(raw.get("id"))
    name = short_text(raw.get("name"), FIELD_NAME_MAX, left.cut, left.joined)
    kind = raw.get("type")
    if ref is None or ref in seen or not name or kind not in allowed:
        left.fields += 1
        return None
    seen.add(ref)
    out = OwnField(ref=ref, name=name, type=kind)
    if kind == "item":
        out.min_count = _int_in(raw.get("min"), 0, SLOT_MIN_MAX) or 0
        out.max_count = _int_in(raw.get("max"), 1, SLOT_MAX_MAX)
        if out.max_count is not None and out.max_count < out.min_count:
            out.max_count = None
        accepts = raw.get("accepts")
        listed = accepts if isinstance(accepts, list) else [accepts]
        out.accepts_refs = list(dict.fromkeys(ref for ref in map(_ref, listed) if ref))[
            :ACCEPTS_MAX
        ]
    else:
        out.required = raw.get("required") is True
        if kind == "number":
            out.unit = short_text(raw.get("unit"), UNIT_MAX, left.cut, left.joined)
        if kind == "choice":
            out.options = _options(raw.get("options"))
            if not out.options:
                # A choice without its list would hold anything.
                left.fields += 1
                return None
        out.default = _read_default(raw.get("default"), out, left)
        _read_source(raw.get("follows"), out, left)
    return out


def _read_default(raw: Any, item: OwnField, left: _Left) -> str | None:
    if raw is None:
        return None
    text = clean_text(raw)
    if text and len(text) <= VALUE_MAX:
        try:
            return field_values.read(_shape(item), text).text
        except InvalidInputError:
            pass
    left.details += 1
    return None


def _read_source(raw: Any, item: OwnField, left: _Left) -> None:
    if raw is None:
        return
    source = raw if isinstance(raw, dict) else {}
    column = source.get("column")
    if isinstance(column, str) and FOLLOWED_COLUMNS.get(column) == item.type:
        item.follows_column = column
        return
    # Whether that field is one it may follow is known once all are read.
    item.follows_ref = _ref(source.get("field"))
    left.details += item.follows_ref is None


def _settle_sources(fields: dict[str, OwnField], left: _Left) -> None:
    """Each field follows one of its own type that follows nothing itself; a
    choice is never part of a link. Any other link is left out."""

    for item in fields.values():
        if item.follows_ref is None:
            continue
        source = fields.get(item.follows_ref)
        if (
            source is None
            or source is item
            or source.type != item.type
            or item.type == "choice"
            or source.follows
        ):
            item.follows_ref = None
            left.details += 1


def _options(raw: Any) -> list[str]:
    """A choice's options as the export lists them; one that is not a line of
    text a choice takes, or names another again, is left out, never cut: a
    value naming it then names nothing."""

    options: list[str] = []
    keys: set[str] = set()
    for value in raw if isinstance(raw, list) else []:
        if not isinstance(value, str):
            continue
        text = clean_text(value).strip()
        if not text or len(text) > CHOICE_OPTION_LENGTH or one_line(text) != text:
            continue
        if text.casefold() in keys or len(options) >= CHOICE_OPTIONS_MAX:
            continue
        keys.add(text.casefold())
        options.append(text)
    return options


def _read_fields(
    rows: Any, seen: set[str], left: _Left, allowed: tuple[str, ...]
) -> list[OwnField]:
    fields: list[OwnField] = []
    names: set[str] = set()
    for raw in object_rows(rows):
        item = _read_field(raw, seen, left, allowed)
        if item is None:
            continue
        # Two the search reads as one (``Size (in)``, ``size in``): the first.
        key = ref_key(item.name)
        if key in names or len(fields) >= FIELDS_MAX:
            left.fields += 1
            continue
        names.add(key)
        fields.append(item)
    return fields


def _read_classes(rows: Any, seen: set[str], left: _Left) -> list[OwnClass]:
    classes: list[OwnClass] = []
    refs: set[str] = set()
    names: set[str] = set()
    for raw in object_rows(rows):
        ref = _ref(raw.get("id"))
        name = short_text(raw.get("name"), CLASS_NAME_MAX, left.cut, left.joined)
        if ref is None or ref in refs or not name or name.casefold() in names:
            left.classes += 1
            continue
        if len(classes) >= CLASSES_MAX:
            left.classes += 1
            continue
        refs.add(ref)
        names.add(name.casefold())
        fields = _read_fields(raw.get("fields"), seen, left, IMPORTED_TYPES)
        template = short_text(raw.get("name_template"), TEMPLATE_MAX_LENGTH, left.cut, left.joined)
        classes.append(
            OwnClass(
                ref=ref,
                name=name,
                description=short_text(raw.get("description"), DESCRIPTION_MAX, left.cut),
                fields=fields,
                name_template=template,
                extends=_ref(raw.get("extends")),
                counted=raw.get("counted") is True,
            )
        )
    by_ref = {cls.ref: cls for cls in classes}
    for cls in classes:
        # A template may name the fields of the classes it extends.
        chain, current = [cls], by_ref.get(cls.extends or "")
        while current is not None and current not in chain:
            chain.append(current)
            current = by_ref.get(current.extends or "")
        if cls.extends is not None and cls.extends not in by_ref:
            cls.extends = None
        if cls.name_template:
            names = field_names([spec for one in chain for spec in one.fields])
            unknown = unknown_tokens(cls.name_template, names)
            if unknown:
                cls.name_template = without_tokens(cls.name_template, unknown)
                cls.names_kept = True
    return classes


def _read_builtin(raw: Any, seen: set[str], left: _Left) -> dict[str, OwnBuiltin]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, OwnBuiltin] = {}
    for block in BLOCKS.values():
        section = raw.get(block.key.value)
        if not isinstance(section, dict):
            continue
        hideable = {item.column for item in block.fields if item.hideable}
        hidden = section.get("hidden_fields")
        out[block.key.value] = OwnBuiltin(
            hidden=[
                column
                for column in (hidden if isinstance(hidden, list) else [])
                if isinstance(column, str) and column in hideable
            ],
            fields=_read_fields(section.get("fields"), seen, left, BUILTIN_TYPES),
        )
    return out


def _clean_payload(value: Any, depth: int = 0) -> Any:
    """A history entry's JSON, with every text safe to store. Far deeper than any
    entry the app writes is refused (``ValueError``): the walk and JSONB have limits."""

    if depth > EVENT_PAYLOAD_MAX_DEPTH:
        raise ValueError("too deep")
    if isinstance(value, str):
        return clean_text(value)[:NOTES_MAX_LENGTH]
    if isinstance(value, dict):
        return {
            clean_text(str(key))[:TEXT_MAX_LENGTH]: _clean_payload(item, depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_clean_payload(item, depth + 1) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        # JSON has no such number; PostgreSQL's JSONB refuses it.
        return None
    if isinstance(value, int) and abs(value) > 2**63:
        return None
    return value


def _read_events(rows: Any, left: _Left) -> list[OwnEvent]:
    events: list[OwnEvent] = []
    for raw in object_rows(rows):
        kind = raw.get("type")
        payload = raw.get("payload", {})
        if (
            not isinstance(kind, str)
            or not _EVENT_TYPE.fullmatch(kind)
            or not isinstance(payload, dict)
        ):
            left.events += 1
            continue
        try:
            cleaned = _clean_payload(payload)
        except ValueError:
            left.events += 1
            continue
        if len(json.dumps(cleaned, ensure_ascii=False).encode()) > EVENT_PAYLOAD_MAX_BYTES:
            left.events += 1
            continue
        save = raw.get("save")
        # Only field edits are kept together by their save, as this app writes them.
        if kind not in SAVED_KINDS:
            save = None
        events.append(
            OwnEvent(
                type=kind,
                at=instant_of(raw.get("at")),
                payload=cleaned,
                # One that is not an export's save name only leaves the entry on its own.
                save=save if isinstance(save, str) and _SAVE.fullmatch(save) else None,
            )
        )
    return events


def _read_price(
    raw: dict, default_currency: str | None, left: _Left, limit: Decimal = PRICE_LIMIT
) -> tuple[Decimal | None, str | None]:
    value = raw.get("price")
    named = raw.get("currency")
    own_currency = named if isinstance(named, str) and is_currency(named) else None
    if named is not None and own_currency is None:
        left.details += 1
    if value is None:
        return None, own_currency
    try:
        price = Decimal(str(value)).quantize(Decimal("0.01"))
    except InvalidOperation, ValueError:
        left.prices += 1
        return None, None
    currency = own_currency or default_currency
    if not price.is_finite() or price < 0 or price >= limit or currency is None:
        left.prices += 1
        return None, None
    return price, currency


def _read_purchases(
    rows: Any, documents: list[Attachment], default_currency: str | None, left: _Left
) -> list[OwnPurchase]:
    """The Thing's ``purchases``, at most ``PURCHASE_MAX``; a quantity below
    one is one. A receipt is one of its ``documents``."""

    entries = {document.ref for document in documents}
    purchases: list[OwnPurchase] = []
    for raw in object_rows(rows):
        if len(purchases) >= PURCHASE_MAX:
            left.purchases += 1
            continue
        total, currency = _read_price(
            {"price": raw.get("total"), "currency": raw.get("currency")},
            default_currency,
            left,
            TOTAL_LIMIT,
        )
        quantity = max(whole_quantity(raw.get("quantity", 1), left.quantities), 1)
        one = unit_price(total, quantity)
        if one is not None and one >= PRICE_LIMIT:
            # Its price of one would not fit the Thing's price.
            left.prices += 1
            total, currency = None, None
        row = OwnPurchase(
            purchased_at=day_of(raw.get("purchased_at")),
            vendor=short_text(raw.get("vendor"), TEXT_MAX_LENGTH, left.cut, left.joined),
            link=_link(raw.get("link")),
            quantity=quantity,
            total=total,
            currency=currency,
            created_at=instant_of(raw.get("created_at")),
            shown=raw.get("shown") is True,
        )
        receipt = raw.get("receipt")
        if isinstance(receipt, str) and receipt in entries:
            row.receipt = receipt
        left.details += sum(
            kept is None and raw.get(key) not in (None, "")
            for key, kept in (
                ("receipt", row.receipt),
                ("purchased_at", row.purchased_at),
                ("vendor", row.vendor),
                ("link", row.link),
                ("created_at", row.created_at),
            )
        )
        purchases.append(row)
    return purchases


def _history_maintenance(entry: OwnEvent, default_currency: str | None, left: _Left) -> Maintenance:
    """A ``maintenance`` history entry, as Homebox imports wrote them before
    maintenance entries existed (migration 0014 turned those of a database
    into entries; an export made before it still carries them): an entry, by
    0014's rules. ``scheduled`` true: planned for ``date``; else done on it;
    no ``date``: planned for no day."""

    payload = entry.payload
    cost, currency = _read_price(
        {"price": payload.get("cost"), "currency": payload.get("currency")}, default_currency, left
    )
    day = day_of(payload.get("date"))
    planned = payload.get("scheduled") is True
    title = short_text(payload.get("name"), NAME_MAX_LENGTH, left.cut, left.joined)
    # Homebox dated these on the entry's own day, a planned one's in the future.
    at = min(entry.at, utc_now()) if entry.at else None
    return Maintenance(
        title=title or "Maintenance",
        notes=short_text(payload.get("description"), NOTES_MAX_LENGTH, left.cut),
        cost=cost,
        currency=currency,
        scheduled_on=day if planned else None,
        done_on=None if planned else day,
        created_at=at,
    )


def _read_series(
    rows: Any, named: set[str], default_currency: str | None, left: _Left
) -> list[OwnSeries]:
    """The Thing's repeating series an entry names (``named``), at most
    ``MAINTENANCE_SERIES_MAX``; one whose rule cannot be read is left out, its
    entries kept as one-offs."""

    series: list[OwnSeries] = []
    for raw in object_rows(rows):
        ref = str_id(raw.get("id"))
        if ref not in named:
            # No entry names it: it takes no place under the cap.
            left.details += 1
            continue
        every = _int_in(raw.get("every"), 1, 999)
        unit, anchor = raw.get("unit"), raw.get("anchor")
        starts_on = day_of(raw.get("starts_on"))
        if (
            ref is None
            or any(row.ref == ref for row in series)
            or every is None
            or unit not in UNITS
            or anchor not in ANCHORS
            or starts_on is None
            or len(series) >= MAINTENANCE_SERIES_MAX
        ):
            left.details += 1
            continue
        cost, currency = _read_price(
            {"price": raw.get("cost"), "currency": raw.get("currency")}, default_currency, left
        )
        title = short_text(raw.get("title"), NAME_MAX_LENGTH, left.cut, left.joined)
        series.append(
            OwnSeries(
                ref=ref,
                title=title or "Maintenance",
                notes=short_text(raw.get("notes"), NOTES_MAX_LENGTH, left.cut),
                cost=cost,
                currency=currency,
                every=every,
                unit=unit,
                anchor=anchor,
                starts_on=starts_on,
            )
        )
    return series


def _read_maintenance(
    rows: Any,
    history: list[OwnEvent],
    default_currency: str | None,
    left: _Left,
    series: list[OwnSeries] = (),
) -> list[Maintenance]:
    """The Thing's ``maintenance`` rows, then its old ``maintenance`` history
    entries, at most ``MAINTENANCE_MAX`` together. An entry keeps its series
    if the Thing has it; a series' second open entry becomes a one-off."""

    known = {row.ref for row in series}
    opened: set[str] = set()
    entries: list[Maintenance] = []
    for raw in object_rows(rows):
        if len(entries) >= MAINTENANCE_MAX:
            left.maintenance += 1
            continue
        cost, currency = _read_price(
            {"price": raw.get("cost"), "currency": raw.get("currency")}, default_currency, left
        )
        title = short_text(raw.get("title"), NAME_MAX_LENGTH, left.cut, left.joined)
        entry = Maintenance(
            title=title or "Maintenance",
            notes=short_text(raw.get("notes"), NOTES_MAX_LENGTH, left.cut),
            cost=cost,
            currency=currency,
            scheduled_on=day_of(raw.get("scheduled_on")),
            done_on=day_of(raw.get("done_on")),
            created_at=instant_of(raw.get("created_at")),
            skipped_on=day_of(raw.get("skipped_on")),
            series=str_id(raw.get("series")),
        )
        if entry.done_on is not None and entry.skipped_on is not None:
            # Done and skipped at once: done.
            entry.skipped_on = None
        if entry.series not in known or (
            entry.done_on is None and entry.skipped_on is None and entry.series in opened
        ):
            entry.series = None
        elif entry.done_on is None and entry.skipped_on is None:
            opened.add(entry.series)
        left.details += sum(
            kept is None and raw.get(key) not in (None, "")
            for key, kept in (
                ("title", title),
                ("notes", entry.notes),
                ("scheduled_on", entry.scheduled_on),
                ("done_on", entry.done_on),
                ("skipped_on", entry.skipped_on),
                ("series", entry.series),
                ("created_at", entry.created_at),
            )
        )
        entries.append(entry)
    for entry in history:
        if len(entries) >= MAINTENANCE_MAX:
            left.maintenance += 1
            continue
        entries.append(_history_maintenance(entry, default_currency, left))
    return entries


def _read_values(rows: Any, fields: dict[str, OwnField], left: _Left) -> list[OwnValue]:
    values: list[OwnValue] = []
    seen: set[str] = set()
    for raw in object_rows(rows):
        ref = str_id(raw.get("field"))
        item = fields.get(ref)
        if (
            item is None
            or item.type == "item"
            or item.ref in seen
            or len(values) >= THING_VALUES_MAX
        ):
            left.values += 1
            continue
        if item.type == "number":
            number = _number(raw.get("number"))
            if number is None:
                left.values += 1
                continue
            values.append(OwnValue(item.ref, number_text(number), number))
        elif item.type in READ_TYPES:
            # A day, a yes/no, one of the options: as a Thing's form reads it.
            text = raw.get("text")
            try:
                read = field_values.read(_shape(item), text if isinstance(text, str) else "")
            except InvalidInputError:
                left.values += 1
                continue
            values.append(OwnValue(item.ref, read.text))
        else:
            # A link that is not an http(s) address is left out, never cut:
            # half an address leads somewhere else.
            text = (
                _link(raw.get("text"))
                if item.type == "url"
                else short_text(raw.get("text"), VALUE_MAX, left.cut, left.joined)
            )
            if not text:
                left.values += 1
                continue
            values.append(OwnValue(item.ref, text))
        seen.add(item.ref)
    return values


def _read_unfollowed(rows: Any, fields: dict[str, OwnField], left: _Left) -> list[str]:
    refs: list[str] = []
    for value in rows if isinstance(rows, list) else []:
        item = fields.get(value) if isinstance(value, str) else None
        if item is None or value in refs:
            left.details += 1
        elif item.follows:
            refs.append(value)
    return refs


ARCHIVE_REASONS = (
    "class_removed",
    "class_deleted",
    "field_deleted",
    "type_changed",
    "option_removed",
)
VALUE_TYPES = ("text", "number", "url", "date", "choice", "boolean")


def _read_archived(rows: Any, left: _Left) -> list[OwnArchivedValue]:
    """A Thing's ``archived_values``: kept as they were written, never read as
    a field's value (they are matched to one by name, here as there)."""

    out: list[OwnArchivedValue] = []
    for raw in object_rows(rows):
        class_name = short_text(raw.get("class"), 120, left.cut, left.joined)
        field_name = short_text(raw.get("field"), 80, left.cut, left.joined)
        value = clean_text(raw.get("value"))
        kind = raw.get("type")
        if (
            not class_name
            or not field_name
            or not value
            or kind not in VALUE_TYPES
            or len(out) >= THING_VALUES_MAX
        ):
            left.values += 1
            continue
        reason = raw.get("reason")
        out.append(
            OwnArchivedValue(
                class_name=class_name,
                field_name=field_name,
                type=kind,
                unit=short_text(raw.get("unit"), UNIT_MAX, left.cut, left.joined),
                value=value[:VALUE_MAX],
                reason=reason if reason in ARCHIVE_REASONS else "class_removed",
                archived_at=instant_of(raw.get("archived_at")),
            )
        )
    return out


READ_TYPES = ("date", "boolean", "choice")
_NO_ID = UUID(int=0)


def _shape(item: OwnField) -> field_values.FieldShape:
    return field_values.FieldShape(_NO_ID, item.name, item.type, item.options)


def _link(value: Any) -> str | None:
    """A Thing's Link as the export has it, if it is still an http(s) address."""

    return web_link(value) if isinstance(value, str) else None


def _number(value: Any) -> Decimal | None:
    try:
        number = Decimal(str(value)).quantize(Decimal("0.000001"))
    except InvalidOperation, ValueError:
        return None
    return number if number.is_finite() and abs(number) < MAX_NUMBER else None


def _read_limits(rows: Any, fields: dict[str, OwnField], left: _Left) -> list[OwnSlotLimit]:
    limits: list[OwnSlotLimit] = []
    seen: set[str] = set()
    for raw in object_rows(rows):
        ref = str_id(raw.get("field"))
        item = fields.get(ref)
        low = _int_in(raw.get("min"), 0, SLOT_MIN_MAX)
        high = _int_in(raw.get("max"), 1, SLOT_MAX_MAX)
        if (
            item is None
            or item.type != "item"
            or item.ref in seen
            or low is None
            or (raw.get("max") is not None and high is None)
            or (high is not None and high < low)
        ):
            left.values += 1
            continue
        seen.add(item.ref)
        limits.append(OwnSlotLimit(item.ref, low, high))
    return limits


def _past(value: Any) -> datetime | None:
    """A moment of the export that has been: one yet to come is now."""

    moment = instant_of(value)
    return min(moment, utc_now()) if moment is not None else None


def _read_files(rows: Any, archive: OwnArchive, listed: set[str], left: _Left) -> list[Attachment]:
    out: list[Attachment] = []
    for raw in object_rows(rows):
        entry = str_id(raw.get("file"))
        if not archive.has_attachment(entry):
            left.files_missing += 1
            continue
        if entry in listed:
            left.files_again += 1
            continue
        listed.add(entry)
        kind = raw.get("kind")
        if kind is not None and kind not in DOCUMENT_KINDS:
            left.details += 1
            kind = "other"
        out.append(
            Attachment(
                ref=entry,
                title=clean_text(raw.get("name")),
                kind=kind,
                primary=False,
                created_at="",
                added_at=_past(raw.get("added_at")),
            )
        )
    return out


def _read_thing(
    raw: dict,
    ref: str,
    export_id: str,
    default_currency: str | None,
    classes: set[str],
    fields: dict[str, OwnField],
    archive: OwnArchive,
    listed: set[str],
    left: _Left,
) -> OwnEntity:
    cut, joined = left.cut, left.joined
    status = raw.get("status")
    asset_id = _int_in(raw.get("asset_id"), 1, MAX_ASSET_ID)
    price, currency = _read_price(raw, default_currency, left)
    tags = raw.get("tags")
    names = [
        line_text(tag, joined)[:TAG_MAX_LENGTH].strip()
        for tag in (tags if isinstance(tags, list) else [])
    ]
    class_refs: list[str] = []
    for value in raw.get("classes") if isinstance(raw.get("classes"), list) else []:
        if value in class_refs:
            continue
        if isinstance(value, str) and value in classes and len(class_refs) < THING_CLASSES_MAX:
            class_refs.append(value)
        else:
            left.details += 1
    left.details += sum(
        raw.get(key) is not None and not isinstance(raw.get(key), kind)
        for key, kind in (
            ("details_shown", bool),
            ("purchase_shown", bool),
            ("tags", list),
            ("classes", list),
            ("photos", list),
            ("documents", list),
            ("values", list),
            ("unfollowed", list),
            ("slot_limits", list),
            ("archived_values", list),
            ("events", list),
            ("maintenance", list),
            ("maintenance_series", list),
            ("purchases", list),
            ("parent", str),
            ("slot", str),
        )
    )
    left.details += sum(
        not isinstance(tag, str) for tag in (tags if isinstance(tags, list) else [])
    )
    left.details += raw.get("name") is not None and not isinstance(raw.get("name"), str)
    quantity = raw.get("quantity")
    left.details += quantity is not None and (
        isinstance(quantity, bool) or not isinstance(quantity, (int, float))
    )
    if status is not None and status not in THING_STATUSES:
        left.details += 1
    events = _read_events(raw.get("events"), left)
    named = {str_id(row.get("series")) for row in object_rows(raw.get("maintenance"))}
    series = _read_series(raw.get("maintenance_series"), named, default_currency, left)
    maintenance = _read_maintenance(
        raw.get("maintenance"),
        [entry for entry in events if entry.type == HISTORY_MAINTENANCE],
        default_currency,
        left,
        series,
    )
    # A series lives in its entries: one no imported entry names is left out.
    used = {entry.series for entry in maintenance if entry.series is not None}
    left.details += sum(row.ref not in used for row in series)
    name = short_text(raw.get("name"), NAME_MAX_LENGTH, cut, joined)
    # Photos first: a file listed as both is a photo.
    photos = _read_files(raw.get("photos"), archive, listed, left)
    documents = _read_files(raw.get("documents"), archive, listed, left)
    entity = OwnEntity(
        ref=ref,
        parent_ref=str_id(raw.get("parent")),
        name=name or UNTITLED,
        # Named by its class's template there, or with no name: named so here.
        name_is_auto=raw.get("name_is_auto") is True or not name,
        notes=short_text(raw.get("notes"), NOTES_MAX_LENGTH, cut),
        status=status if status in THING_STATUSES else "owned",
        quantity=whole_quantity(raw.get("quantity", 1), left.quantities),
        manufacturer=short_text(raw.get("manufacturer"), TEXT_MAX_LENGTH, cut, joined),
        model=short_text(raw.get("model"), TEXT_MAX_LENGTH, cut, joined),
        serial_number=short_text(raw.get("serial_number"), TEXT_MAX_LENGTH, cut, joined),
        purchased_at=day_of(raw.get("purchased_at")),
        price=price,
        vendor=short_text(raw.get("vendor"), TEXT_MAX_LENGTH, cut, joined),
        link=_link(raw.get("link")),
        warranty_until=day_of(raw.get("warranty_until")),
        asset_id=asset_id,
        created_at=instant_of(raw.get("created_at")),
        tags=distinct_tags(names, left.capped),
        photos=photos,
        documents=documents,
        ref_prefix=f"{SOURCE}:{export_id}",
        currency=currency,
        updated_at=_past(raw.get("updated_at")),
        details_shown=raw.get("details_shown") is not False,
        purchase_shown=raw.get("purchase_shown") is not False,
        class_refs=class_refs,
        values=_read_values(raw.get("values"), fields, left),
        unfollowed=_read_unfollowed(raw.get("unfollowed"), fields, left),
        slot_ref=str_id(raw.get("slot")),
        slot_limits=_read_limits(raw.get("slot_limits"), fields, left),
        archived_values=_read_archived(raw.get("archived_values"), left),
        events=[entry for entry in events if entry.type != HISTORY_MAINTENANCE],
        maintenance=maintenance,
        maintenance_series=[row for row in series if row.ref in used],
        purchases=_read_purchases(raw.get("purchases"), documents, default_currency, left),
        wants_number=asset_id is not None,
    )
    left.details += sum(
        kept is None and raw.get(key) not in (None, "")
        for key, kept in (
            ("notes", entity.notes),
            ("manufacturer", entity.manufacturer),
            ("model", entity.model),
            ("serial_number", entity.serial_number),
            ("vendor", entity.vendor),
            ("link", entity.link),
            ("purchased_at", entity.purchased_at),
            ("warranty_until", entity.warranty_until),
            ("asset_id", entity.asset_id),
            ("created_at", entity.created_at),
            ("updated_at", entity.updated_at),
        )
    )
    return entity


def _read_columns(value: Any, left: _Left) -> list[str]:
    columns: list[str] = []
    for column in value if isinstance(value, list) else []:
        if (
            isinstance(column, str)
            and list_contract.COLUMN.fullmatch(column)
            and column not in columns
            and len(columns) < MAX_COLUMNS
        ):
            columns.append(column)
        else:
            left.list_details += 1
    left.list_details += value is not None and not isinstance(value, list)
    return columns


def _read_pins(value: Any, columns: list[str], left: _Left) -> list[str]:
    """The first pins a list can keep (distinct columns among those it shows,
    its ``columns`` or the default ones, not Name, two at most); the others
    are left out and counted."""

    pins: list[str] = []
    for column in value if isinstance(value, list) else []:
        if (
            isinstance(column, str)
            and column != "name"
            and list_contract.COLUMN.fullmatch(column)
            and column not in pins
            and column in (columns or DEFAULT_COLUMNS)
            and len(pins) < MAX_PINS
        ):
            pins.append(column)
        else:
            left.list_details += 1
    left.list_details += value is not None and not isinstance(value, list)
    return pins


def _read_items(rows: Any, things: set[str], left: _Left) -> list[OwnListItem]:
    items: list[OwnListItem] = []
    seen: set[str] = set()
    for raw in object_rows(rows):
        ref = str_id(raw.get("thing"))
        if ref is None or ref not in things:
            left.list_items_missing += 1
            continue
        if ref in seen or len(items) >= MAX_ITEMS:
            left.list_items += 1
            continue
        seen.add(ref)
        note = short_text(raw.get("note"), list_contract.NOTE_MAX_LENGTH, left.cut, left.joined)
        left.list_details += note is None and raw.get("note") not in (None, "")
        items.append(OwnListItem(ref, note))
    return items


# The one-way sorts an export made before 0068_sorts_added_changed may keep,
# as that migration moved the lists the database held: newest first.
_ONE_WAY_SORTS = {"created_desc": "added", "updated_desc": "changed"}


def _sort(raw: dict) -> tuple[Any, Any]:
    """The list's sort and direction, an older one-way sort read as the
    migration reads it."""

    sort, direction = raw.get("sort"), raw.get("direction")
    if isinstance(sort, str) and sort in _ONE_WAY_SORTS and direction in (None, "desc"):
        return _ONE_WAY_SORTS[sort], "desc"
    return sort, direction


def _settings(raw: dict, kind: Any, name: str, left: _Left) -> ListIn | None:
    """The list's name, kind, search, filters, view, columns and sort, as the
    contract takes them. A sort it refuses becomes the kind's own; a filter or
    a view it refuses is left out."""

    cut, joined = left.cut, left.joined
    columns = _read_columns(raw.get("columns"), left)
    sort, direction = _sort(raw)
    values = {
        "kind": kind,
        "name": name,
        "view": raw.get("view", "rows"),
        "columns": columns,
        "pins": _read_pins(raw.get("pins"), columns, left),
        "sort": sort,
        "sort_field": raw.get("sort_field"),
        "direction": direction,
    }
    if kind == "dynamic":
        values |= {
            "q": short_text(raw.get("q"), list_contract.QUERY_MAX_LENGTH, cut, joined) or "",
            "status": raw.get("status"),
            "tag": short_text(raw.get("tag"), list_contract.TAG_MAX_LENGTH, cut, joined),
        }
        left.list_details += sum(
            values[key] in (None, "") and raw.get(key) not in (None, "") for key in ("q", "tag")
        )
        if values["status"] is not None and values["status"] not in THING_STATUSES:
            values["status"] = None
            left.list_details += 1
    if values["view"] not in ("rows", "cards", "table"):
        values["view"] = "rows"
        left.list_details += 1
    try:
        settings = ListIn.model_validate(values)
        # Only a static list has an order of its own.
        if kind == "static" or settings.sort != MANUAL:
            return settings
    except ValidationError:
        pass
    if any(values[key] is not None for key in ("sort", "sort_field", "direction")):
        left.list_details += 1
    try:
        return ListIn.model_validate(values | {"sort": None, "sort_field": None, "direction": None})
    except ValidationError:
        return None


def _read_list(raw: dict, things: set[str], left: _Left) -> OwnList | None:
    kind = raw.get("kind")
    name = short_text(raw.get("name"), list_contract.NAME_MAX_LENGTH, left.cut, left.joined)
    if kind not in ("dynamic", "static") or not name:
        return None
    settings = _settings(raw, kind, name, left)
    if settings is None:
        return None
    out = OwnList(
        name=settings.name,
        kind=kind,
        view=settings.view.value,
        columns=list(settings.columns),
        pins=list(settings.pins),
        sort=str(settings.sort),
        sort_field=settings.sort_field,
        direction=settings.direction.value if settings.direction else None,
        description=short_text(
            raw.get("description"), list_contract.DESCRIPTION_MAX_LENGTH, left.cut
        ),
    )
    if kind == "static":
        out.items = _read_items(raw.get("items"), things, left)
        left.list_details += raw.get("items") is not None and not isinstance(raw.get("items"), list)
        return out
    out.q = settings.q
    out.status = settings.status.value if settings.status else None
    out.tag = settings.tag
    if "place" in raw:
        ref = str_id(raw.get("place"))
        out.place_ref = ref if ref in things else None
        # Deleted since it was saved (``null``), or not in this export: still finds nothing.
        out.place_gone = out.place_ref is None
        left.list_places_missing += raw["place"] is not None and out.place_gone
    return out


def _read_lists(document: Any, things: set[str], left: _Left) -> list[OwnList]:
    lists: list[OwnList] = []
    names: set[str] = set()
    rows = document.get("lists") if isinstance(document, dict) else None
    for raw in object_rows(rows):
        item = _read_list(raw, things, left)
        if item is None or name_key(item.name) in names or len(lists) >= MAX_LISTS:
            left.lists += 1
            continue
        names.add(name_key(item.name))
        lists.append(item)
    left.lists += sum(not isinstance(row, dict) for row in rows) if isinstance(rows, list) else 0
    return lists


def _read_rules(document: Any, left: _Left) -> list[OwnRule]:
    """``lists.json``'s ``maintenance_rules``: a name and a search each, muted
    only when it says ``"muted": true``; one whose search is too long or on
    several lines is left out, not cut."""

    rows = document.get("maintenance_rules") if isinstance(document, dict) else None
    if not isinstance(rows, list):
        return []
    out: list[OwnRule] = []
    for raw in rows:
        name = q = None
        if isinstance(raw, dict):
            name = short_text(
                raw.get("name"), maintenance_contract.RULE_NAME_MAX_LENGTH, left.cut, left.joined
            )
            text = raw.get("q")
            if isinstance(text, str) and "\n" not in text and "\r" not in text:
                text = clean_text(text)
                if 0 < len(text) <= maintenance_contract.RULE_QUERY_MAX_LENGTH:
                    q = text
        if not name or not q or len(out) >= maintenance_contract.RULES_MAX:
            left.rules += 1
            continue
        out.append(OwnRule(name=name, q=q, muted=raw.get("muted") is True))
    return out


def read_export(archive: OwnArchive) -> OwnExport:
    """Every Thing of the archive to create, parents first, and what could not
    be used as warnings."""

    manifest = _read_manifest(archive)
    export_id = _export_id(manifest, archive)
    document = archive.read_json(export_format.THINGS_ENTRY)
    if not isinstance(document, dict):
        raise import_invalid_archive("bad_things", archive.EXPECTED)
    raw_things = object_rows(document.get("things"))
    archive.check_things(len(raw_things))
    left = _Left()
    seen_fields: set[str] = set()
    classes = _read_classes(document.get("classes"), seen_fields, left)
    builtin = _read_builtin(document.get("builtin"), seen_fields, left)
    fields = {
        item.ref: item
        for group in (*(row.fields for row in classes), *(row.fields for row in builtin.values()))
        for item in group
    }
    _settle_sources(fields, left)
    left.no_defaults = manifest["version"] < export_format.DEFAULTS_VERSION and any(
        item.type != "item" for item in fields.values()
    )
    currency = manifest.get("default_currency")
    default_currency = currency if isinstance(currency, str) and is_currency(currency) else None
    class_refs = {row.ref for row in classes}
    listed: set[str] = set()
    entities: dict[str, Entity] = {}
    for raw in raw_things:
        ref = str_id(raw.get("id"))
        if ref is None or not _THING_ID.fullmatch(ref) or ref in entities:
            left.things += 1
            continue
        entities[ref] = _read_thing(
            raw, ref, export_id, default_currency, class_refs, fields, archive, listed, left
        )
    rules: list[OwnRule] = []
    if manifest["version"] >= export_format.LISTS_VERSION:
        lists_document = archive.read_json(export_format.LISTS_ENTRY)
        lists = _read_lists(lists_document, set(entities), left)
        rules = _read_rules(lists_document, left)
    else:
        lists = []
        archive.ignored_entries += export_format.LISTS_ENTRY in archive.json_entries
    ordered, orphans, cyclic = parents_first(entities)
    duplicates = clear_duplicate_asset_ids(ordered)
    carried = [tag for entity in ordered for tag in entity.tags]
    specs = _read_tag_tree(document.get("tags"), left)
    unused = _unused_tags(specs, carried, left)
    tag_tree = with_ancestors([*carried, *unused], specs)
    return OwnExport(
        entities=ordered,
        warnings=left.notices(archive, orphans, cyclic, duplicates),
        exported_at=short_text(manifest.get("exported_at"), 64, []),
        skipped_thumbnails=0,
        custom_fields=0,
        classes=classes,
        builtin=builtin,
        app_version=short_text(manifest.get("app_version"), 64, []),
        export_id=export_id,
        lists=lists,
        rules=rules,
        tag_tree=tag_tree,
        unused_tags=unused,
        default_classes=_read_default_classes(document.get("default_classes"), class_refs, left),
    )


def _read_default_classes(rows: Any, classes: set[str], left: _Left) -> list[str]:
    listed = rows if isinstance(rows, list) else []
    refs = [ref for ref in map(_ref, listed) if ref in classes]
    left.details += len(listed) - len(refs) + (rows is not None and not isinstance(rows, list))
    return list(dict.fromkeys(refs))


def _unused_tags(specs: list[TagSpec], carried: list[str], left: _Left) -> list[str]:
    """The tags the export names that no Thing of it carries."""

    known = {name_key(name) for name in carried}
    unused = {name_key(spec.name): spec.name for spec in specs if name_key(spec.name) not in known}
    left.tags += max(len(unused) - UNUSED_TAGS_MAX, 0)
    return list(unused.values())[:UNUSED_TAGS_MAX]


def _drawn_icon(icon: str) -> bool:
    # A lone surrogate is no icon, and could not be measured.
    return len(icon) <= ICON_MAX_LENGTH and clean_text(icon) == icon and is_card_icon(icon)


def _read_tag_tree(raw: Any, left: _Left) -> list[TagSpec]:
    """``things.json``'s ``tags`` (version 4): what it says of each tag, by name.
    An icon or a colour this app does not draw is left out; an older export
    has none, and its tags come in at the top as before."""

    specs = []
    for row in object_rows(raw):
        name = line_text(row.get("name"), left.joined)[:TAG_MAX_LENGTH].strip()
        if not name:
            continue
        parent = line_text(row.get("parent"), left.joined)[:TAG_MAX_LENGTH].strip()
        icon = row.get("icon")
        color = row.get("color")
        specs.append(
            TagSpec(
                name=name,
                parent=parent or None,
                icon=icon if isinstance(icon, str) and _drawn_icon(icon) else None,
                color=color if isinstance(color, str) and color in TAG_COLOR_NAMES else None,
            )
        )
    return specs


def open_export(
    path: Path, limits: ImportLimits, _currency: str | None = None
) -> tuple[OwnArchive, OwnExport]:
    """Run under ``reading.export_slot``. Prices name their own currency."""

    archive = OwnArchive(path, limits)
    try:
        return archive, read_export(archive)
    except BaseException:
        archive.close()
        raise
