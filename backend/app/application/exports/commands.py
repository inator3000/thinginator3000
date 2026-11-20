"""Starting an export: who may, how many at a time, and what it holds."""

from __future__ import annotations

import asyncio
import weakref
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import export_busy
from app.application.exports.snapshot import ExportSnapshot, read_snapshot
from app.application.settings.commands import default_currency

# How long an export waits for another one to finish being read.
PREPARE_WAIT_SECONDS = 30
PREPARE_RETRY_AFTER_SECONDS = 60

_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, anyio.CapacityLimiter] = (
    weakref.WeakKeyDictionary()
)


def _prepare_slot() -> anyio.CapacityLimiter:
    """One export read at a time in the process: its JSON stays in memory
    until it is compressed. Sending the files holds nothing but a chunk."""

    loop = asyncio.get_running_loop()
    slot = _SLOTS.get(loop)
    if slot is None:
        slot = _SLOTS[loop] = anyio.CapacityLimiter(1)
    return slot


async def isolate(db: AsyncSession) -> None:
    """The reads that follow see one moment of the database: a Thing moved
    between two pages cannot appear twice or lose its parent. The session has
    no transaction open yet."""

    if db.get_bind().dialect.name == "postgresql":
        await db.connection(execution_options={"isolation_level": "REPEATABLE READ"})


async def prepare_export(
    root_ids: list[UUID] | None,
    with_contents: bool,
    workspace: OperationContext,
    db: AsyncSession,
    max_json_bytes: int,
    app_version: str,
    hide_outside_names: bool = False,
) -> ExportSnapshot:
    """What the export holds, read and measured before its first byte; no
    transaction stays open while it is sent: the workspace, or the Things of
    ``root_ids``. ``hide_outside_names``: its history names no Thing it does
    not hold. ``max_json_bytes``: the JSON it may hold while it is prepared."""

    # No transaction, so no pooled connection, waits for the slot.
    await close_clean_read_transaction(db)
    slot = _prepare_slot()
    try:
        with anyio.fail_after(PREPARE_WAIT_SECONDS):
            await slot.acquire()
    except TimeoutError:
        raise export_busy(PREPARE_RETRY_AFTER_SECONDS) from None
    try:
        await isolate(db)
        snapshot = await read_snapshot(
            db,
            workspace.workspace_id,
            root_ids,
            with_contents,
            max_json_bytes,
            app_version=app_version,
            default_currency=await default_currency(db, workspace.workspace_id),
            hide_outside_names=hide_outside_names,
        )
        await close_clean_read_transaction(db)
        return snapshot
    finally:
        slot.release()
