"""The background run of an import: one transaction per Thing.

The worker claims a queued import through the kit's ``LeaseQueue`` and
walks the export parents first. Each Thing commits on its own, with its
tags, files, history and the import's progress, and the lease is extended
in that same transaction: a worker that lost its lease commits nothing. So
a crash leaves an explicit partial state, the Things before it complete and
nothing of the one it was on, and the next claim carries on with the Things
no attempt has handled (each records its ref with it, ``ThingImportRef``;
``done`` counts them). A Thing that carries its Homebox id
(``import_ref``) is never imported twice, so a second run of the same
export, a later upload included, adds nothing.

A Thing's files are read and checked before its transaction opens and
written to the store before it commits; they are removed again if it does
not, and only then: a commit whose answer was lost is judged by its
transaction's status (backend-kit ``CommitCheck``), so a committed Thing
never loses its files. The lease is extended before each file, in a short transaction of its
own, so a Thing whose files take longer than the lease is not taken over.
An attachment that cannot be read or decoded is skipped with a warning,
never the whole import for one bad file, and so is one that would take
what the import has stored (originals and thumbnails, over all its
attempts) past what the archive may unpack to.

The lease and the progress are ``run_state``'s, the files ``file_staging``'s
and the Thing's rows ``thing_commit``'s; the run here walks the export and
decides, per Thing, whether it is imported, skipped or renumbered.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import anyio
from inator_backend_kit.errors import ApplicationError, InsufficientStorageError
from inator_backend_kit.file_storage import CommitCheck
from inator_backend_kit.leases import Lease
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files.cleanup import remove_unless_committed
from app.application.imports import homebox, reading, thing_commit
from app.application.imports.file_staging import FileStaging, StagedFile
from app.application.imports.preview import EMPTY_RESULT
from app.application.imports.run_state import (
    MAX_ATTEMPTS,
    QUEUE,
    ImportJob,
    LeaseLost,
    RunProgress,
    SessionFactory,
    forget_handled,
    handled_refs,
    record_handled,
)
from app.application.imports.sources import SOURCES, Source
from app.application.things import tree
from app.ports.files import FileLimits, FileStore
from app.ports.imports import ImportArchives, ImportLimits
from db.models import DEFAULT_CURRENCY, ThingImport, utc_now

LOGGER = logging.getLogger(__name__)


async def run_next(
    session_factory: SessionFactory,
    archives: ImportArchives,
    store: FileStore,
    file_limits: FileLimits,
    import_limits: ImportLimits,
) -> bool:
    """Claim one queued import and run it to its end; False when none waits."""

    async with session_factory() as db:
        leases = await QUEUE.claim(db, limit=1)
        if not leases:
            await db.rollback()
            return False
        lease = leases[0]
        row = lease.row._mapping
        job = ImportJob(
            id=row["id"],
            workspace_id=row["workspace_id"],
            actor_id=row["created_by_id"],
            conflict_policy=row["conflict_policy"],
            currency=row["currency"] or DEFAULT_CURRENCY,
            tags=list(row["tags"] or []),
            destination_id=row["destination_id"],
            source=row["source"],
            done=row["done"],
            result={**EMPTY_RESULT, **(row["result"] or {})},
            choices=row["choices"],
        )
        stored = await db.get(ThingImport, job.id)
        stored.status = "running"
        await db.commit()
    try:
        lease = await _run(session_factory, lease, job, archives, store, file_limits, import_limits)
    except LeaseLost:
        LOGGER.warning("An import lost its lease to another worker import_id=%s", job.id)
        return True
    except Exception as error:
        await _failed(session_factory, lease, job, error)
        return True
    async with session_factory() as db:
        await forget_handled(db, job.id)
        await QUEUE.complete(
            db,
            lease,
            values={"status": "done", "finished_at": utc_now()},
        )
        await db.commit()
    await anyio.to_thread.run_sync(archives.remove, job.workspace_id, job.id)
    return True


async def _failed(
    session_factory: SessionFactory, lease: Lease, job: ImportJob, error: Exception
) -> None:
    # An archive that cannot be read will not read on the next attempt
    # either; anything else (the database, a full disk) may pass. A dropped
    # or refused connection or a timeout is an ``OSError`` too, raised as it
    # is by the database driver: a blip, not the archive.
    permanent = isinstance(error, (ApplicationError, OSError)) and not isinstance(
        error, (InsufficientStorageError, ConnectionError, TimeoutError)
    )
    if isinstance(error, ApplicationError):
        message = error.message
    elif isinstance(error, FileNotFoundError):
        message = "The uploaded export is gone; upload it again"
    else:
        message = "The import stopped on an unexpected error"
    LOGGER.warning(
        "An import attempt failed import_id=%s attempt=%s permanent=%s",
        job.id,
        lease.attempts,
        permanent,
        exc_info=not isinstance(error, ApplicationError),
    )
    closes = permanent or (lease.attempts or 0) >= MAX_ATTEMPTS
    async with session_factory() as db:
        await QUEUE.fail(
            db,
            lease,
            error=message,
            retry=not permanent,
            values={"status": "failed", "finished_at": utc_now()}
            if closes
            else {"status": "queued"},
        )
        await db.commit()


async def _run(
    session_factory: SessionFactory,
    lease: Lease,
    job: ImportJob,
    archives: ImportArchives,
    store: FileStore,
    file_limits: FileLimits,
    import_limits: ImportLimits,
) -> Lease:
    # Parsed under the process's export slot; the export (at most
    # ``max_things`` entities) then stays with the run.
    source = SOURCES[job.source]
    async with reading.export_slot():
        archive, export = await anyio.to_thread.run_sync(
            source.open_export,
            archives.path(job.workspace_id, job.id),
            import_limits,
            job.currency,
        )
    try:
        entities = {entity.ref: entity for entity in export.entities}
        # Numbers handed out to Things whose asset id is taken start above the
        # export's own, so they never take one a later Thing of it brings.
        reserved_above = max(
            (entity.asset_id for entity in export.entities if entity.asset_id is not None),
            default=0,
        )
        progress = RunProgress(
            session_factory=session_factory,
            job_id=job.id,
            lease=lease,
            result=job.result,
            done=job.done,
            total=len(export.entities),
        )
        plan = await _prepare(session_factory, job, source, export, progress)
        run = _Run(
            session_factory=session_factory,
            job=job,
            source=source,
            plan=plan,
            archive=archive,
            entities=entities,
            reserved_above=reserved_above,
            progress=progress,
            files=FileStaging(
                store=store,
                file_limits=file_limits,
                workspace_id=job.workspace_id,
                progress=progress,
                budget=import_limits.max_uncompressed_bytes,
            ),
        )
        # What earlier attempts handled (imported, or skipped as a conflict)
        # is left out by each Thing's ``import_ref``, not by its place: a
        # deploy between attempts may read the archive otherwise (keep other
        # entries, order them differently), and a Thing they skipped stays
        # skipped under another policy. Counted once, by the attempt that
        # handled it.
        async with session_factory() as db:
            handled = await handled_refs(db, job.id)
            if not handled and job.done:
                # An attempt from before imports recorded them counted by place:
                # its first ``done`` Things are recorded now, so every later
                # attempt carries on after them too.
                handled = await record_handled(db, job.id, export.entities[: job.done])
                await progress.keep_lease_in(db)
                await db.commit()
        for entity in export.entities:
            if entity.import_ref not in handled:
                await run.import_one(entity)
        await _finish(session_factory, job, source, export, progress, plan)
        return progress.lease
    finally:
        archive.close()


async def _prepare(
    session_factory: SessionFactory, job: ImportJob, source: Source, export, progress: RunProgress
):
    """What the run needs before its first Thing, in one transaction with the lease."""

    async with session_factory() as db:
        job.bind(db)
        await tree.lock_tree(db, job.workspace_id)
        plan = await source.prepare_run(db, job, export, progress.result)
        await progress.keep_lease_in(db)
        await db.commit()
    return plan


async def _finish(
    session_factory: SessionFactory,
    job: ImportJob,
    source: Source,
    export,
    progress: RunProgress,
    plan: Any,
) -> None:
    """What the run makes after its last Thing (a Thinginator export's lists),
    in one transaction with the lease."""

    async with session_factory() as db:
        job.bind(db)
        await source.finish_run(db, job, export, progress, plan)
        await progress.keep_lease_in(db)
        await db.commit()


@dataclass
class _Run:
    session_factory: SessionFactory
    job: ImportJob
    source: Source
    plan: Any
    archive: reading.ExportArchive
    entities: dict[str, homebox.Entity]
    reserved_above: int
    progress: RunProgress
    files: FileStaging

    async def import_one(self, entity: homebox.Entity) -> None:
        async with self.session_factory() as db:
            self.job.bind(db)
            workspace_id = self.job.workspace_id
            if await thing_commit.imported_id(db, workspace_id, entity.import_ref) is not None:
                self.progress.result["already_imported"] += 1
                await self.progress.handled(db, entity)
                await db.commit()
                return
            if (
                self.job.conflict_policy == "skip"
                and entity.asset_id is not None
                and await thing_commit.asset_taken(db, workspace_id, entity.asset_id)
            ):
                await self._skip_conflict(db, entity)
                return
            # No transaction stays open while the files are read and decoded.
            await db.rollback()
            stored = await self._store_files(entity)
            check = self.files.commit_check(self.session_factory, stored)
            try:
                await self._commit_thing(db, entity, stored, check)
            except BaseException:
                if stored:
                    await remove_unless_committed(check, lambda: self.files.remove(stored))
                raise

    def _no_number_left(self, entity: homebox.Entity) -> None:
        # Every number above the workspace's highest is past the largest an asset id may be.
        self.progress.warn(
            "asset_id_none_left",
            f"{entity.name}: no asset id is left above the highest one, imported without one",
        )

    async def _skip_conflict(self, db: AsyncSession, entity: homebox.Entity) -> None:
        self.progress.result["skipped_conflicts"] += 1
        await self.progress.handled(db, entity)
        await db.commit()

    async def _read(self, attachment: homebox.Attachment, what: str, entity: homebox.Entity):
        await self.progress.keep_lease()
        try:
            return await anyio.to_thread.run_sync(
                self.archive.read_attachment, attachment.ref, self.files.file_limits.max_bytes
            )
        except reading.AttachmentUnreadable as error:
            reason = "is larger than allowed" if str(error) == "too_large" else "could not be read"
            self.progress.skipped(entity, attachment, f"{what} {reason}")
            return None

    async def _store_files(self, entity: homebox.Entity) -> list[StagedFile]:
        return await self.files.stage(entity, self._read)

    async def _commit_thing(
        self, db: AsyncSession, entity: homebox.Entity, stored: list[StagedFile], check: CommitCheck
    ) -> None:
        workspace_id = self.job.workspace_id
        await tree.lock_tree(db, workspace_id)
        asset_id = entity.asset_id
        if asset_id is not None and await thing_commit.asset_taken(db, workspace_id, asset_id):
            if self.job.conflict_policy == "skip":
                # Taken while its files were read.
                await self.files.discard(stored)
                stored.clear()
                await self._skip_conflict(db, entity)
                return
            asset_id = await thing_commit.next_asset_id(db, workspace_id, self.reserved_above)
            if asset_id is not None:
                self.progress.result["renumbered"] += 1
            else:
                self._no_number_left(entity)
        elif asset_id is None and entity.wants_number:
            asset_id = await thing_commit.next_asset_id(db, workspace_id, self.reserved_above)
            if asset_id is None:
                self._no_number_left(entity)
        parent_id = await thing_commit.imported_parent_id(db, workspace_id, self.entities, entity)
        if parent_id is None:
            parent_id = await thing_commit.destination_id(db, self.job, self.progress)
        await self.source.add_thing(
            db, self.job, entity, asset_id, parent_id, stored, self.progress, self.plan
        )
        await self.progress.handled(db, entity)
        await check.capture(db)
        await db.commit()
