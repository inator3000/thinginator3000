"""A new Thing's copies of another's files (a split's, a duplicate's).

Each copy is a file of its own (``FileStore.copy``: a hard link on disk, else
the bytes), under its own id, so removing either Thing's file later leaves the
other's. The copies keep the source's positions: the same order, the same cover.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass, field
from uuid import UUID

import anyio
from inator_backend_kit import uuid7
from sqlalchemy import select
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

    def remove(self) -> None:
        for file_id in self.ids:
            self.store.remove(self.workspace_id, file_id)


async def copy_files(
    db: AsyncSession,
    workspace_id: UUID,
    source_id: UUID,
    target_id: UUID,
    copies: FileCopies,
    *,
    roles: Collection[str] | None = None,
) -> None:
    """Store copies of ``source_id``'s files (of ``roles``; all when ``None``)
    for ``target_id`` and add their rows; the caller commits them. A file whose
    bytes are already gone from the store is left out."""

    query = select(ThingFile).where(
        ThingFile.workspace_id == workspace_id, ThingFile.thing_id == source_id
    )
    if roles is not None:
        query = query.where(ThingFile.role.in_(roles))
    rows = list(
        (await db.execute(query.order_by(ThingFile.role, ThingFile.position, ThingFile.id)))
        .scalars()
        .all()
    )
    if not rows:
        return
    planned = [(row, uuid7()) for row in rows]

    def store_all() -> list[UUID]:
        copies.store.check_free_space()
        stored = []
        for row, file_id in planned:
            # Listed before the copy: a failure part way through removes it too.
            copies.ids.append(file_id)
            if copies.store.copy(workspace_id, row.id, file_id):
                stored.append(file_id)
        return stored

    # Links are quick; shielded, so a cancelled request cannot leave a copy
    # behind that the cleanup did not know of yet.
    with anyio.CancelScope(shield=True):
        stored = set(await anyio.to_thread.run_sync(store_all))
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
        for row, file_id in planned
        if file_id in stored
    )
