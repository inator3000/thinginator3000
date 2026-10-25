"""Files of Things that are going away: read before the delete, removed after it."""

from __future__ import annotations

from uuid import UUID

import anyio
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ports.files import FileStore
from db.models import ThingFile


async def file_ids_of(db: AsyncSession, workspace_id: UUID, thing_ids: Select) -> list[UUID]:
    """Every file of the Things ``thing_ids`` selects, read before they are
    deleted. A query, not a list: a subtree can pass the driver's parameter
    limit."""

    return list(
        (
            await db.execute(
                select(ThingFile.id).where(
                    ThingFile.workspace_id == workspace_id, ThingFile.thing_id.in_(thing_ids)
                )
            )
        )
        .scalars()
        .all()
    )


async def remove_stored(store: FileStore, workspace_id: UUID, file_ids: list[UUID]) -> None:
    """Remove committed-away files from disk, even if the request is cancelled."""

    if not file_ids:
        return

    def remove_all() -> None:
        for file_id in file_ids:
            store.remove(workspace_id, file_id)

    with anyio.CancelScope(shield=True):
        await anyio.to_thread.run_sync(remove_all)
