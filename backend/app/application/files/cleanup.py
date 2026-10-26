"""Files of Things that are going away: read before the delete, removed after
it; and bytes written for a transaction that failed, removed only when it is
known not to have committed."""

from __future__ import annotations

import logging
from collections.abc import Callable
from uuid import UUID

import anyio
from inator_backend_kit import file_storage
from inator_backend_kit.file_storage import CommitCheck
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ports.files import FileStore
from db.models import ThingFile

LOGGER = logging.getLogger(__name__)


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


async def remove_unless_committed(check: CommitCheck, remove: Callable[[], None]) -> None:
    """After a failed commit, run ``remove`` (off the event loop) only when
    ``check`` says its transaction did not commit. A commit can fail after
    the database applied it, or while it is applying it; then the rows name
    these bytes, so they stay. While the answer is not known yet (``None``:
    the COMMIT is still being applied) ``check`` is asked again every
    ``COMMIT_CHECK_INTERVAL_SECONDS``, as the kit's ``write_then_commit``
    does. Still unknown after the kit's ``COMMIT_CHECK_SECONDS``, or a
    failing check, keeps them too: ``scripts.files_reconcile`` lists what
    turns out to be unreferenced. Runs even if the caller is cancelled."""

    with anyio.CancelScope(shield=True):
        answer: bool | None = None
        with anyio.move_on_after(file_storage.COMMIT_CHECK_SECONDS):
            try:
                while (answer := await check()) is None:
                    await anyio.sleep(file_storage.COMMIT_CHECK_INTERVAL_SECONDS)
            except Exception:
                LOGGER.warning("Could not tell whether a failed commit applied", exc_info=True)
        if answer is False:
            await anyio.to_thread.run_sync(remove)
        else:
            LOGGER.warning("A failed commit may have stored rows naming its files; keeping them")
