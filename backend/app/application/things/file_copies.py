"""A new Thing's copies of another's files (a split's, a duplicate's).

Each copy is a file of its own (``FileStore.copy``: the bytes, never a hard
link), under its own id, so removing either Thing's file later leaves the
other's. The copies keep the source's positions: the same order, the same cover.

Copying bytes takes time (an fsync per variant; 40 files of 25 MiB take
seconds), so it happens before the workspace's tree lock: ``FileCopies.stage``
stores the copies first, and ``copy_files``, under the lock, adds rows for the
source's files that are still there, copies only a file added in between and
removes a staged copy whose source went in between.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

import anyio
from inator_backend_kit import uuid7
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ports.files import FileStore
from db.models import ThingFile


@dataclass
class FileCopies:
    """The files stored for a new Thing: removed again when its transaction
    is known not to have committed."""

    store: FileStore
    workspace_id: UUID
    ids: list[UUID] = field(default_factory=list)
    # Source file id → its copy, stored by ``stage`` and not named by a row yet.
    staged: dict[UUID, UUID] = field(default_factory=dict)

    def remove(self) -> None:
        for file_id in self.ids:
            self.store.remove(self.workspace_id, file_id)

    async def stage(
        self, bind: Any, source_id: UUID, *, roles: Collection[str] | None = None
    ) -> None:
        """Store copies of ``source_id``'s files (of ``roles``; all when
        ``None``) before the caller takes its lock. Reads in a session of its
        own, so no transaction is open while the bytes are written. A Thing of
        another workspace has no files here."""

        async with AsyncSession(bind) as fresh:
            query = _files(self.workspace_id, source_id, roles).with_only_columns(ThingFile.id)
            sources = list((await fresh.execute(query)).scalars().all())
        if not sources:
            return
        planned = [(source, uuid7()) for source in sources]
        stored = await self._store(planned)
        self.staged.update((source, copy) for source, copy in planned if copy in stored)

    def drop_unused(self) -> None:
        """Remove the staged copies no row names (their source went, or the
        move was no split after all)."""

        for copy in self.staged.values():
            self.store.remove(self.workspace_id, copy)
            self.ids.remove(copy)
        self.staged.clear()

    async def _store(self, planned: list[tuple[UUID, UUID]]) -> set[UUID]:
        def store_all() -> set[UUID]:
            self.store.check_free_space()
            stored = set()
            for source, copy in planned:
                # Listed before the copy: a failure part way through removes it too.
                self.ids.append(copy)
                if self.store.copy(self.workspace_id, source, copy):
                    stored.add(copy)
            return stored

        # The thread runs to its end whatever happens to the request, so every
        # copy it stores is in ``ids`` before the cleanup can look.
        with anyio.CancelScope(shield=True):
            return await anyio.to_thread.run_sync(store_all)


def _files(
    workspace_id: UUID, source_id: UUID, roles: Collection[str] | None
) -> Select[tuple[ThingFile]]:
    query = select(ThingFile).where(
        ThingFile.workspace_id == workspace_id, ThingFile.thing_id == source_id
    )
    if roles is not None:
        query = query.where(ThingFile.role.in_(roles))
    return query.order_by(ThingFile.role, ThingFile.position, ThingFile.id)


async def copy_files(
    db: AsyncSession,
    workspace_id: UUID,
    source_id: UUID,
    target_id: UUID,
    copies: FileCopies,
    *,
    roles: Collection[str] | None = None,
) -> None:
    """Add rows for ``target_id``'s copies of ``source_id``'s files (of
    ``roles``; all when ``None``); the caller commits them. Runs under the
    caller's lock and uses what ``copies.stage`` stored: only a file added
    since is copied here. A file whose bytes are already gone from the store
    is left out."""

    rows = list((await db.execute(_files(workspace_id, source_id, roles))).scalars().all())
    planned = [(row, copies.staged.pop(row.id, None)) for row in rows]
    late = [(row.id, uuid7()) for row, copy in planned if copy is None]
    stored = await copies._store(late) if late else set()
    late_copies = dict(late)
    copies.drop_unused()
    named = [(row, copy if copy is not None else late_copies[row.id]) for row, copy in planned]
    db.add_all(
        ThingFile(
            id=file_id,
            workspace_id=workspace_id,
            thing_id=target_id,
            role=row.role,
            name=row.name,
            content_type=row.content_type,
            size_bytes=row.size_bytes,
            sha256=row.sha256,
            width=row.width,
            height=row.height,
            kind=row.kind,
            position=row.position,
        )
        for row, file_id in named
        if file_id in stored or row.id not in late_copies
    )
