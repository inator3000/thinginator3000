"""Request and response schemas of imports (Homebox's collection export)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel
from pydantic import Field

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
    # The class it is, or will be: differs from ``exported_name`` when a class
    # of that name has other fields.
    name: str
    # A class of that name with the same fields is there already.
    matched: bool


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


class ImportDeletedOut(StrictResponseModel):
    ok: bool


__all__ = [
    "ConflictPolicy",
    "ImportBuiltinPlanOut",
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
