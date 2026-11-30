"""Request and response schemas of imports (Homebox's collection export)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel
from pydantic import Field, StringConstraints

from app.contracts.things import CurrencyCode, ThingTags


class ImportStatus(StrEnum):
    # Uploaded and previewed: nothing is imported until it is started.
    READY = "ready"
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    # Stopped before the end (``error`` says why): what was imported stays,
    # and starting it again carries on without importing anything twice.
    FAILED = "failed"


class ConflictPolicy(StrEnum):
    # An imported Thing whose asset id another Thing holds gets the next free
    # number; nothing already there changes (the default).
    RENUMBER = "renumber"
    # Such a Thing is not imported; what it held goes to the nearest place
    # above it that was imported.
    SKIP = "skip"


class ImportChoice(StrEnum):
    """What a class or field a Thinginator export would add here becomes."""

    # Added to this workspace: a class of its own, a field of the workspace's
    # class of that name or of a built-in block.
    ADD = "add"
    # Left out: its Things come without it, their values in it are not imported.
    SKIP = "skip"
    # A field of one new class, ``Imported extras``, that holds every field sent there.
    EXTRAS = "extras"


class ImportWarningOut(StrictResponseModel):
    code: str
    message: str
    count: int


class ImportCountsOut(StrictResponseModel):
    places: int
    things: int
    photos: int
    documents: int
    tags: int
    maintenance: int
    # History entries a Thinginator export brings.
    history: int = 0
    # Lists a Thinginator export of a whole workspace brings: saved searches and static lists.
    lists: int = 0


class ImportClassPlanOut(StrictResponseModel):
    """What one class of a Thinginator export becomes here."""

    exported_name: str
    # The class it is, or will be: the workspace's class of that name as it
    # writes it, or a number after it when the search would read it as another
    # class or a built-in section.
    name: str
    # The workspace has a class of that name: it is that class.
    matched: bool


class ImportAdditionOut(StrictResponseModel):
    """A class or field a Thinginator export would add to this workspace, and
    what it carries. Its choice goes with the start under ``ref``."""

    # ``class``: a class the workspace has none of that name of. ``field``: a
    # field the workspace's class of that name, or a built-in block, lacks.
    kind: Literal["class", "field"]
    # The export's id of the class or field: its key in the start's ``choices``.
    ref: str
    # The class it is, or is of, as named here; a built-in block's name.
    class_name: str
    # A field row's name; null for a class.
    field_name: str | None = None
    builtin: bool = False
    # False: it cannot be added (a field of that name with another type or
    # unit is there, a choice without all its options, or the class has no
    # room left): ``skip`` or ``extras`` only, and ``extras`` when the start
    # names neither.
    can_add: bool = True
    # Why it cannot: ``type`` (a field of that name with another type or unit is
    # there), ``options`` (a choice of that name is there without some of its
    # options: ``missing_options``) or ``full`` (its class has no room for
    # another field).
    why: Literal["type", "options", "full"] | None = None
    # For ``options``: the export's options the choice here has not.
    missing_options: list[str] = Field(default_factory=list)
    # The values it carries, in how many of the Things to import.
    values: int
    things: int
    # A class's fields: how many it would send to Imported extras.
    fields: int = 0
    # Of the fields it would send to Imported extras, how many Imported extras
    # (the class an earlier import made) has already, of their kind: they take
    # none of ``extras_fields_max``.
    extras_reused: int = 0
    # The export's ids of the classes its slots accept: one that is not added
    # is left out of what they accept.
    accepts: list[str] = Field(default_factory=list)


class ImportBuiltinPlanOut(StrictResponseModel):
    """What a Thinginator export changes in one of the workspace's built-in blocks."""

    block: str
    # The custom fields it adds.
    fields: list[str]
    # The fields it hides: only in a workspace with no Things yet.
    hidden: list[str]


class ImportPreviewOut(StrictResponseModel):
    """What the archive holds, measured when it was uploaded."""

    counts: ImportCountsOut
    # Tags no Thing of the workspace has yet (the others are reused, whatever their case).
    new_tags: int
    # Things a previous run of this export already imported: they are left alone.
    already_imported: int
    # Things whose asset id a Thing of the workspace already holds.
    asset_id_conflicts: int
    # Of those, the ones whose asset id a Thing of the same name (whatever its
    # case) holds: most likely the same thing, as in an export of this
    # workspace brought back. A taken asset id alone says nothing of that.
    known_things: int = 0
    custom_fields: int
    # Homebox's own photo thumbnails; Thinginator makes its own.
    skipped_thumbnails: int
    exported_at: str | None
    warnings: list[ImportWarningOut]
    # A Thinginator export only: its classes, what it changes in the built-in
    # blocks, and the version that made it.
    classes: list[ImportClassPlanOut] = Field(default_factory=list)
    builtin: list[ImportBuiltinPlanOut] = Field(default_factory=list)
    app_version: str | None = None
    # Every class and field it would add, in the export's order, built-in
    # blocks last; and the name the class of Imported extras would get, with
    # how many new fields it can still take (0: it is full; what a row finds
    # there already, ``extras_reused``, takes none).
    additions: list[ImportAdditionOut] = Field(default_factory=list)
    extras_name: str | None = None
    extras_fields_max: int = 0


class ImportResultOut(StrictResponseModel):
    """What the run did so far."""

    places: int
    things: int
    photos: int
    documents: int
    maintenance: int
    history: int
    classes_created: int
    classes_matched: int
    # Lists made, and lists of the same name and settings found here already.
    lists_created: int = 0
    lists_matched: int = 0
    # Maintenance rules made, and rules of the same name and search found here already.
    rules_created: int = 0
    rules_matched: int = 0
    tags_created: int
    already_imported: int
    renumbered: int
    skipped_conflicts: int
    files_skipped: int
    # Photos (with their thumbnails) and documents written to the file store.
    stored_bytes: int
    warnings: list[ImportWarningOut]


class ImportOut(StrictResponseModel):
    id: UUID
    source: str
    status: ImportStatus
    file_name: str
    size_bytes: int
    conflict_policy: ConflictPolicy
    # What the export's prices are in; null until it is started.
    currency: str | None
    # Tags every imported Thing gets next to its own; empty until it is started.
    tags: list[str]
    # The Thing the export's top-level Things go into; null = the top level.
    destination_id: UUID | None
    preview: ImportPreviewOut
    result: ImportResultOut
    # Things handled so far, of ``total`` (imported, skipped or found from a previous run).
    done: int
    total: int
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ImportListOut(StrictResponseModel):
    # Newest first.
    items: list[ImportOut]


ExportRef = Annotated[str, StringConstraints(min_length=1, max_length=200)]
# A class or field an export would add, by its id in the preview's ``additions``.
CHOICES_MAX = 40_000


class ImportChoicesIn(StrictRequestModel):
    """What each class and field the preview lists becomes; one not named is
    added (``extras`` when it cannot be)."""

    classes: dict[ExportRef, ImportChoice] = Field(default_factory=dict, max_length=CHOICES_MAX)
    fields: dict[ExportRef, ImportChoice] = Field(default_factory=dict, max_length=CHOICES_MAX)


class ImportStartIn(StrictRequestModel):
    # What a Thing whose asset id is taken here gets: a new number
    # (``renumber``) or left out (``skip``). Omitted: ``renumber``, or for an
    # import that stopped, the policy it ran with. Unlike the currency and
    # tags it may change when a run carries on.
    conflict_policy: ConflictPolicy | None = None
    # What the export's purchase prices, sale prices and maintenance costs are
    # in (Homebox records no currency). Omitted: the workspace's default, or
    # for an import that stopped, the currency it started with.
    currency: CurrencyCode | None = None
    # Tags every Thing this run creates gets next to its Homebox tags (one per
    # name whatever its case; a workspace tag of that name is reused), before
    # them where a Thing would hold more than 32. Things a previous run
    # imported are left alone. Omitted: none, or for an import that stopped,
    # the tags it started with. Once Things are imported, the currency and tags
    # stay: a different value is a 409.
    tags: ThingTags | None = None
    # The Thing the export's top-level Things go into, a place usually; omitted:
    # the top level, or for an import that stopped, where it was going. It stays
    # once Things are imported, like the currency and tags.
    destination_id: UUID | None = None
    # A Thinginator export's classes and fields (``additions`` of the preview):
    # add, skip or send to Imported extras. Omitted: all added, or for an
    # import that stopped, what it started with; once Things are imported a
    # different choice is a 409, like the currency.
    choices: ImportChoicesIn | None = None


class ImportDeletedOut(StrictResponseModel):
    ok: bool


__all__ = [
    "ConflictPolicy",
    "ImportAdditionOut",
    "ImportBuiltinPlanOut",
    "ImportChoice",
    "ImportChoicesIn",
    "ImportClassPlanOut",
    "ImportCountsOut",
    "ImportDeletedOut",
    "ImportListOut",
    "ImportOut",
    "ImportPreviewOut",
    "ImportResultOut",
    "ImportStartIn",
    "ImportStatus",
    "ImportWarningOut",
]
