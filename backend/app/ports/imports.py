"""Uploaded export archives and the import limits as the application sees them."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class ImportLimits:
    """The largest upload, how far its ZIP may unpack (entries, bytes), how
    much JSON its data files may hold (bytes, objects and arrays) and how many
    Things it may bring."""

    max_bytes: int
    max_entries: int
    max_uncompressed_bytes: int
    max_json_bytes: int
    max_json_containers: int
    max_things: int


class ArchiveWriter(Protocol):
    """One archive being received: chunks go to a temporary file, ``commit``
    puts it under its real name, ``abort`` removes what was written."""

    def write(self, chunk: bytes) -> None: ...

    def commit(self) -> None: ...

    def abort(self) -> None: ...


class ImportArchives(Protocol):
    """Where uploaded archives wait for their import, by server-generated ids only."""

    def check_room(self, incoming_bytes: int) -> None:
        """Raise the kit's ``InsufficientStorageError`` unless ``incoming_bytes``
        more still leave the file store's reserve free."""

    def writer(self, workspace_id: UUID, import_id: UUID) -> ArchiveWriter: ...

    def path(self, workspace_id: UUID, import_id: UUID) -> Path: ...

    def remove(self, workspace_id: UUID, import_id: UUID) -> None:
        """Remove the archive; a missing one is already gone."""


__all__ = ["ArchiveWriter", "ImportArchives", "ImportLimits"]
