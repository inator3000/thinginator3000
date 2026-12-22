"""A Thing's files, checked and written to the store before its transaction.

Each photo is decoded and each document's type found from its bytes; one
that is not what it should be, is over a Thing's photo or document limit, or
would take what the import has stored (originals and thumbnails, over all
its attempts) past what the archive may unpack to, is skipped with a warning.
Staged files are removed again when staging stops part way, and when the
Thing's commit did not apply (``commit_check``).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

import anyio
from inator_backend_kit import uuid7
from inator_backend_kit.errors import ApplicationError
from inator_backend_kit.file_storage import CommitCheck
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files import media
from app.application.files.presenters import DOCUMENT, PHOTO
from app.application.imports import homebox
from app.application.imports.run_state import RunProgress, SessionFactory
from app.ports.files import FileLimits, FileStore, Variant
from db.models import ThingFile

# An attachment's bytes, or None when it was skipped (with a warning).
ReadAttachment = Callable[[homebox.Attachment, str, homebox.Entity], Awaitable[bytes | None]]


@dataclass
class StagedFile:
    id: UUID
    role: str
    name: str
    content_type: str
    size_bytes: int
    sha256: str
    width: int | None = None
    height: int | None = None
    kind: str | None = None
    # What its archive names it by.
    ref: str = ""
    # When it was added, when the export says so; else now.
    added_at: datetime | None = None
    # Bytes written to the store: the original and its thumbnail.
    stored_bytes: int = 0


@dataclass
class FileStaging:
    store: FileStore
    file_limits: FileLimits
    workspace_id: UUID
    progress: RunProgress
    # The most bytes the import may write to the store.
    budget: int

    async def stage(self, entity: homebox.Entity, read: ReadAttachment) -> list[StagedFile]:
        staged: list[StagedFile] = []
        try:
            # A photo or document that is skipped takes no place under the limit.
            for attachment in entity.photos:
                if sum(item.role == PHOTO for item in staged) >= self.file_limits.photos_max:
                    self.progress.skipped(entity, attachment, "over the photo limit of a thing")
                    continue
                data = await read(attachment, "photo", entity)
                if data is None:
                    continue
                try:
                    processed = await media.decode_photo(data)
                except ApplicationError:
                    self.progress.skipped(entity, attachment, "not a JPEG, PNG, WebP or AVIF photo")
                    continue
                item = StagedFile(
                    id=uuid7(),
                    role=PHOTO,
                    name=media.clean_name(attachment.title, "photo"),
                    content_type=processed.content_type,
                    size_bytes=len(data),
                    sha256=media.sha256(data),
                    width=processed.width,
                    height=processed.height,
                    ref=attachment.ref,
                    added_at=attachment.added_at,
                )
                contents = {Variant.ORIGINAL: data, Variant.THUMBNAIL: processed.thumbnail}
                if not self._within_budget(entity, attachment, staged, contents):
                    continue
                await self._write(item, contents)
                staged.append(item)
            for attachment in entity.documents:
                if sum(item.role == DOCUMENT for item in staged) >= self.file_limits.documents_max:
                    self.progress.skipped(entity, attachment, "over the document limit of a thing")
                    continue
                data = await read(attachment, "document", entity)
                if data is None:
                    continue
                try:
                    content_type = await anyio.to_thread.run_sync(media.document_type, data)
                except ApplicationError:
                    self.progress.skipped(entity, attachment, "not a PDF, photo or text file")
                    continue
                item = StagedFile(
                    id=uuid7(),
                    role=DOCUMENT,
                    name=media.clean_name(attachment.title, "document"),
                    content_type=content_type,
                    size_bytes=len(data),
                    sha256=media.sha256(data),
                    kind=attachment.kind,
                    ref=attachment.ref,
                    added_at=attachment.added_at,
                )
                contents = {Variant.ORIGINAL: data}
                if not self._within_budget(entity, attachment, staged, contents):
                    continue
                await self._write(item, contents)
                staged.append(item)
        except BaseException:
            with anyio.CancelScope(shield=True):
                await self.discard(staged)
            raise
        return staged

    def _within_budget(
        self,
        entity: homebox.Entity,
        attachment: homebox.Attachment,
        staged: list[StagedFile],
        contents: dict[Variant, bytes],
    ) -> bool:
        size = sum(len(value) for value in contents.values())
        pending = sum(item.stored_bytes for item in staged)
        if self.progress.result["stored_bytes"] + pending + size <= self.budget:
            return True
        self.progress.skipped(
            entity,
            attachment,
            "over what one import may store "
            f"({self.budget // (1024 * 1024)} MiB, the archive's unpacked limit)",
        )
        return False

    async def _write(self, item: StagedFile, contents: dict[Variant, bytes]) -> None:
        item.stored_bytes = sum(len(value) for value in contents.values())
        self.store.check_free_space()
        await anyio.to_thread.run_sync(self.store.write, self.workspace_id, item.id, contents)

    async def discard(self, staged: list[StagedFile]) -> None:
        for item in staged:
            await anyio.to_thread.run_sync(self.store.remove, self.workspace_id, item.id)

    def remove(self, staged: list[StagedFile]) -> None:
        for item in staged:
            self.store.remove(self.workspace_id, item.id)

    def commit_check(
        self, session_factory: SessionFactory, staged: list[StagedFile]
    ) -> CommitCheck:
        """Whether a Thing's failed commit applied: by its transaction, or
        (no id captured, SQLite) by any of its files' rows."""

        workspace_id, ids = self.workspace_id, [item.id for item in staged]

        async def rows_exist(fresh: AsyncSession) -> bool:
            found = await fresh.scalar(
                select(ThingFile.id)
                .where(ThingFile.workspace_id == workspace_id, ThingFile.id.in_(ids))
                .limit(1)
            )
            return found is not None

        return CommitCheck(session_factory, rows_exist)
