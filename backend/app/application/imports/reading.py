"""What every kind of export shares when it is read.

The archive is never extracted: only the entries of the kind's known layout
are read, each into memory with a bounded read, and nothing is ever written
under a name taken from it. Anything else (another folder, a ``../`` name, a
duplicate) is ignored or refused, and the archive as a whole may hold at most
so many entries and unpack to at most so many bytes. The entries are counted in
the central directory itself before ``zipfile`` builds an object for each, so
an archive of a million empty entries is refused at the cost of reading its
directory, not of indexing it.

JSON is parsed whole, and parsing costs far more memory than the bytes it reads
(measured: up to ~25 bytes of Python objects per byte for nested objects, ~13
for short strings or numbers). So an export's JSON files share one byte budget
and one budget of objects and arrays, counted before anything is parsed, and an
export holds at most ``max_things`` Things. One export is read at a time in the
process (``export_slot``).

The texts of an export are made safe here too, whatever it holds: PostgreSQL
text and JSONB refuse NUL, a lone surrogate cannot be encoded, and only a text
that fits a Thing's own bounds can be saved back.
"""

from __future__ import annotations

import asyncio
import json
import lzma
import math
import re
import struct
import weakref
import zipfile
import zlib
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Self

import anyio
from inator_backend_kit.datetimes import BOUNDED_DATE_MAX

from app.application.errors import (
    import_archive_too_large,
    import_export_too_complex,
    import_invalid_archive,
)
from app.application.text import one_line
from app.contracts.things import QUANTITY_MAX, TAGS_MAX
from app.ports.imports import ImportLimits

_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, anyio.CapacityLimiter] = (
    weakref.WeakKeyDictionary()
)
# The central directory read to count the entries: at most this much per
# allowed entry (an export's record is ~150 bytes: a 48-character name, a
# ZIP64 or timestamp extra field).
CENTRAL_DIRECTORY_BYTES_PER_ENTRY = 1024
_CENTRAL_RECORD = struct.Struct("<4s24xHHH12x")  # 46 bytes: the lengths that follow it
_CENTRAL_SIGNATURE = b"PK\x01\x02"

try:
    from compression.zstd import ZstdError
except ImportError:  # without the module ``zipfile`` refuses such entries (RuntimeError)
    ZstdError = zlib.error

# What reading one entry of a damaged archive raises: ``zipfile``'s own
# errors, a compressed stream that does not decompress (zlib, bzip2's
# ``OSError``, lzma, zstd), a name in the entry's header that does not
# decode, a compression method or version it does not implement.
_UNREADABLE_ENTRY = (
    zipfile.BadZipFile,
    RuntimeError,
    NotImplementedError,
    OSError,
    EOFError,
    ValueError,
    struct.error,
    zlib.error,
    lzma.LZMAError,
    ZstdError,
)
_SURROGATE = re.compile(r"[\ud800-\udfff]")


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
    too_large = import_archive_too_large(
        limits.max_entries, limits.max_uncompressed_bytes, entries=True
    )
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


class ExportArchive:
    """An opened export: its entry index, bounded reads of the known entries.

    A kind of export says what it is made of: the JSON files it knows, the
    pattern of its file entries (group 1 is what they are looked up by), the
    files it cannot go without and how to call it when a file is something else.
    """

    JSON_FILES: frozenset[str] = frozenset()
    ATTACHMENT_ENTRY: re.Pattern[str] = re.compile(r"(?!)")
    REQUIRED: tuple[str, ...] = ()
    EXPECTED = "an export"

    def __init__(self, path: Path, limits: ImportLimits) -> None:
        try:
            with path.open("rb") as handle:
                _count_entries(handle, limits)
            self._zip = zipfile.ZipFile(path)
        except (
            zipfile.BadZipFile,
            OSError,
            ValueError,
            struct.error,
            # An entry made by a newer zip version than ``zipfile`` reads.
            NotImplementedError,
        ) as error:
            raise import_invalid_archive("not_a_zip", self.EXPECTED) from error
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
        entries = len(infos) > limits.max_entries
        if entries or sum(info.file_size for info in infos) > limits.max_uncompressed_bytes:
            raise import_archive_too_large(
                limits.max_entries, limits.max_uncompressed_bytes, entries=entries
            )
        self.json_entries: dict[str, zipfile.ZipInfo] = {}
        self.attachment_entries: dict[str, zipfile.ZipInfo] = {}
        self.ignored_entries = 0
        for info in infos:
            name = info.filename
            attachment = self.ATTACHMENT_ENTRY.fullmatch(name)
            if name in self.JSON_FILES and not info.is_dir():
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
                raise import_invalid_archive("duplicate_entry", self.EXPECTED)
            target[key] = info
        if any(name not in self.json_entries for name in self.REQUIRED):
            raise import_invalid_archive("missing_manifest", self.EXPECTED)
        if sum(info.file_size for info in self.json_entries.values()) > limits.max_json_bytes:
            self._too_complex("THING_IMPORT_MAX_JSON_BYTES")

    def _too_complex(self, limit: str):
        raise import_export_too_complex(
            self._limits.max_json_bytes,
            self._limits.max_json_containers,
            self._limits.max_things,
            limit=limit,
        )

    def check_things(self, count: int) -> None:
        """What a run keeps in memory grows with the Things: at most ``max_things``."""

        if count > self._limits.max_things:
            self._too_complex("THING_IMPORT_MAX_THINGS")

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
        except _UNREADABLE_ENTRY as error:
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
                self._too_complex("THING_IMPORT_MAX_JSON_BYTES")
            raise import_invalid_archive(f"unreadable:{name}", self.EXPECTED) from error
        self._json_bytes_left -= len(data)
        # Every object or array the parse would build, and then some (a
        # bracket inside a string counts too): counted before it is built.
        self._json_containers_left -= data.count(b"{") + data.count(b"[")
        if self._json_containers_left < 0:
            self._too_complex("THING_IMPORT_MAX_JSON_CONTAINERS")
        try:
            return json.loads(data)
        except (ValueError, UnicodeDecodeError, RecursionError) as error:
            raise import_invalid_archive(f"bad_json:{name}", self.EXPECTED) from error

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
    # When it was added there: a Thinginator export's only.
    added_at: datetime | None = None


@dataclass
class Maintenance:
    """A maintenance entry: planned (no ``done_on``), done or skipped."""

    title: str
    notes: str | None
    cost: Decimal | None
    # None: the import's currency (Homebox records none).
    currency: str | None
    scheduled_on: date | None
    done_on: date | None
    created_at: datetime | None = None
    skipped_on: date | None = None
    # The id its Thing's export names its series by; Homebox has none.
    series: str | None = None

    @property
    def day(self) -> date | None:
        """The day it happened, or the one it is planned for."""

        return self.done_on or self.scheduled_on


@dataclass
class Entity:
    ref: str
    parent_ref: str | None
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
    # Purchase & warranty's Link; Homebox has none.
    link: str | None = None
    # What makes ``ref`` unique among everything ever imported into a workspace.
    ref_prefix: str = "homebox"
    # Without an asset id: gets the next free one. A source whose Things may
    # have none says which of them lost theirs.
    wants_number: bool = True
    # It came without a name: its class's name template names it.
    name_is_auto: bool = False

    @property
    def import_ref(self) -> str:
        return f"{self.ref_prefix}:{self.ref}"


@dataclass
class Notice:
    code: str
    message: str
    count: int = 1

    def as_dict(self) -> dict:
        return {"code": self.code, "message": self.message, "count": self.count}


def clean_text(value: Any) -> str:
    """A text of the export, safe to store: PostgreSQL text and JSONB refuse
    NUL (Homebox's SQLite store keeps it), and a lone surrogate (only a
    hand-edited export has one) cannot be encoded at all."""

    if not isinstance(value, str):
        return ""
    return _SURROGATE.sub("\ufffd", value.replace("\x00", "")).strip()


def str_id(value: Any) -> str | None:
    """An id of the export: Homebox writes them as strings; anything else is none."""

    return value if isinstance(value, str) and value else None


def line_text(value: Any, joined: list[str]) -> str:
    """A text of the export for a one-line field; ``joined`` collects the
    ones that were not one line."""

    text = clean_text(value)
    single = one_line(text).strip()
    if single != text:
        joined.append(text)
    return single


def short_text(
    value: Any, limit: int, cut: list[str], joined: list[str] | None = None
) -> str | None:
    text = clean_text(value) if joined is None else line_text(value, joined)
    if not text:
        return None
    if len(text) > limit:
        cut.append(text)
        return text[:limit].rstrip()
    return text


def day_of(value: Any) -> date | None:
    """The calendar day of a Homebox time; its zero time (year 1) is empty."""

    text = clean_text(value)
    if len(text) < 10:
        return None
    try:
        day = date.fromisoformat(text[:10])
    except ValueError:
        return None
    return day if day.year >= 1000 and day <= BOUNDED_DATE_MAX else None


def instant_of(value: Any) -> datetime | None:
    text = clean_text(value)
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
    moment = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    try:
        # The database stores it in UTC: year 9999 less an offset has no such moment.
        moment.astimezone(UTC)
    except OverflowError:
        return None
    return moment


def whole_quantity(value: Any, odd: list[Any]) -> int:
    """A whole quantity from 0 (out of stock) to ``QUANTITY_MAX``; one that
    was not is in ``odd``. Anything but a number is 1."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 1
    if isinstance(value, int):
        # Any size json reads (10**400 has no float).
        whole = min(max(value, 0), QUANTITY_MAX)
        if whole != value:
            odd.append(value)
        return whole
    if not math.isfinite(value):
        odd.append(value)
        return QUANTITY_MAX if value == math.inf else 0
    whole = min(max(round(value), 0), QUANTITY_MAX)
    if whole != value:
        odd.append(value)
    return whole


def distinct_tags(names: list[str], capped: list[str]) -> list[str]:
    """One tag per name whatever its case (the first spelling), at most ``TAGS_MAX``."""

    distinct = list({name.casefold(): name for name in reversed(names) if name}.values())[::-1]
    if len(distinct) > TAGS_MAX:
        capped.append(names[0])
    return distinct[:TAGS_MAX]


def object_rows(value: Any) -> list[dict]:
    return [row for row in value if isinstance(row, dict)] if isinstance(value, list) else []


def parents_first(entities: dict[str, Entity]) -> tuple[list[Entity], int, int]:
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


def clear_duplicate_asset_ids(entities: list[Entity]) -> int:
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
