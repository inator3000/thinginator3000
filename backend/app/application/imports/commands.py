"""Uploading an export, starting its import, discarding it; reading imports.

The upload keeps the database and the disk consistent the way file uploads
do: ``admit_import`` answers what it can before the body is read (another
import running, no room on disk, a declared length over the limit) and
closes the read transaction, so none stays open while a large archive
arrives; the archive is then received to disk and read for its preview
outside any transaction, and only its row commits. If that fails, the
archive is removed again.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction
from inator_backend_kit.context import OperationContext
from inator_backend_kit.file_storage import CommitCheck
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import (
    import_busy,
    import_in_progress,
    import_not_found,
    import_not_startable,
    import_run_settings_fixed,
    import_too_large,
    parent_not_found,
)
from app.application.files.cleanup import remove_unless_committed
from app.application.files.media import clean_name
from app.application.imports import reading
from app.application.imports.preview import EMPTY_RESULT, import_out, is_active, measure
from app.application.imports.sources import Source
from app.application.settings.commands import default_currency
from app.contracts.imports import ImportDeletedOut, ImportOut, ImportStartIn
from app.ports.imports import ImportArchives, ImportLimits
from app.ports.persistence import UnitOfWorkFactory
from db.models import DEFAULT_CURRENCY, Thing, ThingImport, utc_now

LIST_LIMIT = 10
# How long an upload waits for the process's export slot (another export
# being read for its preview or its run) before it is refused with 503.
EXPORT_SLOT_WAIT_SECONDS = 30
EXPORT_SLOT_RETRY_AFTER_SECONDS = 60


async def _workspace_imports(db: AsyncSession, workspace_id: UUID, *, for_update: bool = False):
    statement = (
        select(ThingImport)
        .where(ThingImport.workspace_id == workspace_id)
        .order_by(ThingImport.created_at.desc(), ThingImport.id.desc())
    )
    if for_update:
        statement = statement.with_for_update()
    return list((await db.execute(statement)).scalars())


async def _owned_import(
    db: AsyncSession, workspace_id: UUID, import_id: UUID, *, for_update: bool = False
) -> ThingImport:
    statement = select(ThingImport).where(
        ThingImport.id == import_id, ThingImport.workspace_id == workspace_id
    )
    if for_update:
        statement = statement.with_for_update()
    job = (await db.execute(statement)).scalar_one_or_none()
    if job is None:
        raise import_not_found()
    return job


async def admit_import(
    declared_bytes: int | None,
    workspace: OperationContext,
    db: AsyncSession,
    archives: ImportArchives,
    limits: ImportLimits,
) -> None:
    """Refuse an upload before its body is read: a declared length over the
    limit (413), an import still running (409), no room for it on disk (507)."""

    if declared_bytes is not None and declared_bytes > limits.max_bytes:
        raise import_too_large(limits.max_bytes)
    if any(is_active(job) for job in await _workspace_imports(db, workspace.workspace_id)):
        raise import_in_progress()
    archives.check_room(declared_bytes or 0)
    await close_clean_read_transaction(db)


async def receive_archive(
    chunks: AsyncIterator[bytes],
    import_id: UUID,
    workspace: OperationContext,
    archives: ImportArchives,
    limits: ImportLimits,
) -> int:
    """Write the streamed body to the archive's place; its size in bytes.

    Nothing stays on disk when the body is over the limit, the disk runs
    below its reserve or the client goes away.
    """

    writer = archives.writer(workspace.workspace_id, import_id)
    size = 0
    pending: list[bytes] = []
    pending_bytes = 0
    try:
        async for chunk in chunks:
            size += len(chunk)
            if size > limits.max_bytes:
                raise import_too_large(limits.max_bytes)
            pending.append(chunk)
            pending_bytes += len(chunk)
            if pending_bytes >= 1024 * 1024:
                await anyio.to_thread.run_sync(writer.write, b"".join(pending))
                pending, pending_bytes = [], 0
        if pending:
            await anyio.to_thread.run_sync(writer.write, b"".join(pending))
        await anyio.to_thread.run_sync(writer.commit)
    except BaseException:
        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(writer.abort)
        raise
    return size


@asynccontextmanager
async def _export_slot_or_busy() -> AsyncIterator[None]:
    slot = reading.export_slot()
    try:
        with anyio.fail_after(EXPORT_SLOT_WAIT_SECONDS):
            await slot.acquire()
    except TimeoutError:
        raise import_busy(EXPORT_SLOT_RETRY_AFTER_SECONDS) from None
    try:
        yield
    finally:
        slot.release()


def _read_preview_source(source: Source, path, limits: ImportLimits):
    archive, export = source.open_export(path, limits, None)
    archive.close()
    return export


async def _preview(source: Source, db: AsyncSession, workspace_id: UUID, export) -> dict:
    counted = await measure(db, workspace_id, export)
    extra = await source.preview_extra(db, workspace_id, export)
    return {**counted, **extra, "warnings": counted["warnings"] + extra.get("warnings", [])}


async def create_import(
    source: Source,
    import_id: UUID,
    file_name: str | None,
    size_bytes: int,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    archives: ImportArchives,
    limits: ImportLimits,
) -> ImportOut:
    """Read the received archive for its preview and record it as ``ready``;
    earlier uploads that were never finished are discarded. When the export
    slot stays taken for ``EXPORT_SLOT_WAIT_SECONDS``, the upload is refused
    (503) and its archive removed."""

    workspace_id = workspace.workspace_id
    discarded: list[UUID] = []

    async def row_exists(fresh: AsyncSession) -> bool:
        found = await fresh.scalar(
            select(ThingImport.id).where(
                ThingImport.workspace_id == workspace_id, ThingImport.id == import_id
            )
        )
        return found is not None

    # A fresh session: the request's may be the one whose commit broke.
    check = CommitCheck(lambda: AsyncSession(db.bind), row_exists)
    try:
        # The parsed export lives until its preview is stored: one at a time.
        async with _export_slot_or_busy():
            export = await anyio.to_thread.run_sync(
                _read_preview_source, source, archives.path(workspace_id, import_id), limits
            )
            async with uow_factory() as uow:
                jobs = await _workspace_imports(db, workspace_id, for_update=True)
                if any(is_active(job) for job in jobs):
                    raise import_in_progress()
                for job in jobs:
                    if job.status != "done":
                        discarded.append(job.id)
                        await db.delete(job)
                job = ThingImport(
                    id=import_id,
                    workspace_id=workspace_id,
                    source=source.key,
                    status="ready",
                    file_name=clean_name(file_name, source.default_file_name),
                    size_bytes=size_bytes,
                    preview=await _preview(source, db, workspace_id, export),
                    result=dict(EMPTY_RESULT),
                    total=len(export.entities),
                    done=0,
                )
                db.add(job)
                await db.flush()
                result = ImportOut.model_validate(import_out(job))
                await check.capture(db)
                await uow.commit()
            del export
    except BaseException:
        # A ready import whose commit applied keeps its archive.
        await remove_unless_committed(check, lambda: archives.remove(workspace_id, import_id))
        raise
    for old_id in discarded:
        await anyio.to_thread.run_sync(archives.remove, workspace_id, old_id)
    return result


async def start_import(
    import_id: UUID,
    payload: ImportStartIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ImportOut:
    """Queue a previewed import, or one that stopped, for the background
    worker; one that stopped carries on after its last committed Thing.

    Started again (an answer lost and the request sent again, a double
    click, a second tab), it is answered with the import as it is, queued,
    running or done, and runs nothing twice: the import's row is locked, so
    starts at the same moment wait for each other and the later ones find it
    queued. A repeat asking for other settings is refused as before."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        jobs = await _workspace_imports(db, workspace_id, for_update=True)
        job = next((job for job in jobs if job.id == import_id), None)
        if job is None:
            raise import_not_found()
        if _repeats(job, payload):
            return ImportOut.model_validate(import_out(job))
        if any(is_active(other) for other in jobs if other.id != job.id) or is_active(job):
            raise import_in_progress()
        status = import_out(job)["status"]
        if status not in {"ready", "failed"}:
            raise import_not_startable(status)
        job.status = "queued"
        if payload.conflict_policy is not None:
            job.conflict_policy = payload.conflict_policy.value
        if job.done > 0:
            # What it imported already carries them; one that stopped before
            # 0007_currency imported in euro.
            fixed_currency = job.currency or DEFAULT_CURRENCY
            fixed_tags = job.tags or []
            if (
                (payload.currency is not None and payload.currency != fixed_currency)
                or (payload.tags is not None and payload.tags != fixed_tags)
                or (
                    payload.destination_id is not None
                    and payload.destination_id != job.destination_id
                )
                or not _same_choices(job, payload)
            ):
                raise import_run_settings_fixed(fixed_currency, fixed_tags, job.destination_id)
            job.currency, job.tags = fixed_currency, fixed_tags
        else:
            job.currency = (
                payload.currency or job.currency or await default_currency(db, workspace_id)
            )
            if payload.tags is not None:
                job.tags = payload.tags
            elif job.tags is None:
                job.tags = []
            if payload.destination_id is not None:
                found = await db.scalar(
                    select(Thing.id).where(
                        Thing.workspace_id == workspace_id, Thing.id == payload.destination_id
                    )
                )
                if found is None:
                    raise parent_not_found()
                job.destination_id = payload.destination_id
            if payload.choices is not None:
                # The class Imported extras became stays the run's, whatever it sends there now.
                kept = job.choices or {}
                job.choices = {
                    **_chosen(payload),
                    **{key: kept[key] for key in ("extras_class_id", "extras_made") if key in kept},
                }
        job.available_at = utc_now()
        job.lease_token = None
        job.lease_expires_at = None
        job.attempt_count = 0
        job.last_error = None
        job.finished_at = None
        await db.flush()
        result = ImportOut.model_validate(import_out(job))
        await uow.commit()
        return result


def _chosen(payload: ImportStartIn) -> dict:
    choices = payload.choices
    if choices is None:
        return {"classes": {}, "fields": {}}
    return {
        "classes": {ref: choice.value for ref, choice in choices.classes.items()},
        "fields": {ref: choice.value for ref, choice in choices.fields.items()},
    }


def _same_choices(job: ThingImport, payload: ImportStartIn) -> bool:
    """Omitted, or what the import started with: one not named is added either way."""

    if payload.choices is None:
        return True
    kept = job.choices or {}
    wanted = _chosen(payload)

    def named(choices: dict) -> dict:
        return {ref: choice for ref, choice in choices.items() if choice != "add"}

    return all(named(wanted[kind]) == named(kept.get(kind) or {}) for kind in ("classes", "fields"))


def _repeats(job: ThingImport, payload: ImportStartIn) -> bool:
    """A start of an import already started (queued, running or done) that
    asks for nothing else than what it runs with."""

    if import_out(job)["status"] not in {"queued", "running", "done"}:
        return False
    policy = payload.conflict_policy
    return (
        (policy is None or policy.value == job.conflict_policy)
        and (payload.currency is None or payload.currency == job.currency)
        and (payload.tags is None or payload.tags == (job.tags or []))
        and (payload.destination_id is None or payload.destination_id == job.destination_id)
        and _same_choices(job, payload)
    )


async def delete_import(
    import_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    archives: ImportArchives,
) -> ImportDeletedOut:
    """Discard an import that is not running, with its archive; what it
    imported stays."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        job = await _owned_import(db, workspace_id, import_id, for_update=True)
        if is_active(job):
            raise import_in_progress()
        await db.delete(job)
        await db.flush()
        await uow.commit()
    await anyio.to_thread.run_sync(archives.remove, workspace_id, import_id)
    return ImportDeletedOut(ok=True)


async def get_import(import_id: UUID, workspace: OperationContext, db: AsyncSession) -> dict:
    return import_out(await _owned_import(db, workspace.workspace_id, import_id))


async def list_imports(workspace: OperationContext, db: AsyncSession) -> dict:
    jobs = await _workspace_imports(db, workspace.workspace_id)
    return {"items": [import_out(job) for job in jobs[:LIST_LIMIT]]}
