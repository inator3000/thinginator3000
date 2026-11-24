"""The file store and the file limits as the application sees them."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from inator_backend_kit.file_storage import StoredObject


class Variant(StrEnum):
    """The stored objects of one file: the bytes as uploaded, a photo's
    thumbnail, and its preview (made when a public link first shows it)."""

    ORIGINAL = "orig"
    THUMBNAIL = "thumb"
    PREVIEW = "preview"


@dataclass(frozen=True, slots=True)
class FileLimits:
    """Per-file size and per-Thing counts, built once from the deployment settings."""

    max_bytes: int
    photos_max: int
    documents_max: int


class FileStore(Protocol):
    """Where a Thing's files live, addressed only by server-generated ids."""

    def check_free_space(self) -> None:
        """Raise the kit's ``InsufficientStorageError`` below the disk reserve."""

    def write(self, workspace_id: UUID, file_id: UUID, contents: Mapping[Variant, bytes]) -> None:
        """Store each variant atomically; on failure none of them stays behind."""

    def read(self, workspace_id: UUID, file_id: UUID, variant: Variant) -> bytes | None: ...

    def open(self, workspace_id: UUID, file_id: UUID, variant: Variant) -> StoredObject | None:
        """The variant opened for streaming (the caller closes it), or ``None``."""

    def remove(self, workspace_id: UUID, file_id: UUID) -> None:
        """Remove every variant; a missing one is already gone."""

    def copy(self, workspace_id: UUID, source_id: UUID, target_id: UUID) -> bool:
        """Store the variants ``source_id`` has under ``target_id`` too, as a
        file of its own: removing either leaves the other. ``False`` (and
        nothing stored) when the source's original is not there; on a
        failure none of the target's variants stays behind."""


__all__ = ["FileLimits", "FileStore", "StoredObject", "Variant"]
