"""Request and response schemas of imports (Homebox's collection export)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel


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


class ImportPreviewOut(StrictResponseModel):
    """What the archive holds, measured when it was uploaded."""

    counts: ImportCountsOut
    # Tags no Thing of the workspace has yet (the others are reused, whatever their case).
    new_tags: int
    # Things a previous run of this export already imported: they are left alone.
    already_imported: int
    # Things whose asset id a Thing of the workspace already holds.
    asset_id_conflicts: int
    custom_fields: int
    # Homebox's own photo thumbnails; Thinginator makes its own.
    skipped_thumbnails: int
    exported_at: str | None
    warnings: list[ImportWarningOut]


class ImportResultOut(StrictResponseModel):
    """What the run did so far."""

    places: int
    things: int
    photos: int
    documents: int
    maintenance: int
    tags_created: int
    already_imported: int
    renumbered: int
    skipped_conflicts: int
    files_skipped: int
    warnings: list[ImportWarningOut]


class ImportOut(StrictResponseModel):
    id: UUID
    source: str
    status: ImportStatus
    file_name: str
    size_bytes: int
    conflict_policy: ConflictPolicy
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
    conflict_policy: ConflictPolicy = ConflictPolicy.RENUMBER


class ImportDeletedOut(StrictResponseModel):
    ok: bool


__all__ = [
    "ConflictPolicy",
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
