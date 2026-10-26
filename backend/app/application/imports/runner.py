"""The background run of an import: one transaction per Thing.

The worker claims a queued import through the kit's ``LeaseQueue`` and
walks the export parents first. Each Thing commits on its own, with its
tags, files, history and the import's progress, and the lease is extended
in that same transaction: a worker that lost its lease commits nothing. So
a crash leaves an explicit partial state, the Things before it complete and
nothing of the one it was on, and the next claim carries on after the last
committed Thing (``done`` counts them). A Thing that carries its Homebox id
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

The lease and the progress are ``run_state``'s, the files ``file_staging``'s;
the run here walks the export and commits each Thing.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

import anyio
from inator_backend_kit.errors import ApplicationError, InsufficientStorageError
from inator_backend_kit.file_storage import CommitCheck
from inator_backend_kit.leases import Lease
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files.cleanup import remove_unless_committed
from app.application.files.presenters import PHOTO
from app.application.imports import homebox
from app.application.imports.file_staging import FileStaging, StagedFile
from app.application.imports.preview import EMPTY_RESULT
from app.application.imports.run_state import (
    MAX_ATTEMPTS,
    QUEUE,
    ImportJob,
    LeaseLost,
    RunProgress,
    SessionFactory,
)
from app.application.things import builtin, presenters, tree
from app.application.things.history import event
from app.application.things.tags import tag_ids_for
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.things import TAGS_MAX
from app.ports.files import FileLimits, FileStore
from app.ports.imports import ImportArchives, ImportLimits
from db.models import (
    DEFAULT_CURRENCY,
    Tag,
    Thing,
    ThingFile,
    ThingImport,
    ThingTag,
    name_key,
    utc_now,
)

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
            done=row["done"],
            result={**EMPTY_RESULT, **(row["result"] or {})},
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
    # either; anything else (the database, a full disk) may pass.
    permanent = isinstance(error, (ApplicationError, OSError)) and not isinstance(
        error, InsufficientStorageError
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
    async with homebox.export_slot():
        archive, export = await anyio.to_thread.run_sync(
            homebox.open_export,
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
        run = _Run(
            session_factory=session_factory,
            job=job,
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
        # The first ``done`` Things committed in an earlier attempt: the order
        # is the archive's, the same on every read.
        for entity in export.entities[job.done :]:
            await run.import_one(entity)
        return progress.lease
    finally:
        archive.close()


@dataclass
class _Run:
    session_factory: SessionFactory
    job: ImportJob
    archive: homebox.HomeboxArchive
    entities: dict[str, homebox.Entity]
    reserved_above: int
    progress: RunProgress
    files: FileStaging

    async def _imported_id(self, db: AsyncSession, ref: str) -> UUID | None:
        return (
            await db.execute(
                select(Thing.id).where(
                    Thing.workspace_id == self.job.workspace_id, Thing.import_ref == ref
                )
            )
        ).scalar_one_or_none()

    async def _asset_taken(self, db: AsyncSession, asset_id: int) -> bool:
        holder = await db.execute(
            select(Thing.id).where(
                Thing.workspace_id == self.job.workspace_id, Thing.asset_id == asset_id
            )
        )
        return holder.first() is not None

    async def _parent_id(self, db: AsyncSession, entity: homebox.Entity) -> UUID | None:
        """The imported Thing of the entity's parent; when that one was not
        imported (skipped, or deleted meanwhile), the nearest one above it."""

        parent_ref = entity.parent_ref
        seen: set[str] = set()
        while parent_ref is not None and parent_ref not in seen:
            seen.add(parent_ref)
            parent = self.entities.get(parent_ref)
            if parent is None:
                return None
            found = await self._imported_id(db, parent.import_ref)
            if found is not None:
                return found
            parent_ref = parent.parent_ref
        return None

    async def _new_asset_id(self, db: AsyncSession) -> int | None:
        highest = (
            await db.execute(
                select(func.max(Thing.asset_id)).where(Thing.workspace_id == self.job.workspace_id)
            )
        ).scalar_one()
        following = max(highest or 0, self.reserved_above) + 1
        return following if following <= MAX_ASSET_ID else None

    async def import_one(self, entity: homebox.Entity) -> None:
        async with self.session_factory() as db:
            self.job.bind(db)
            if await self._imported_id(db, entity.import_ref) is not None:
                self.progress.result["already_imported"] += 1
                await self.progress.handled(db)
                await db.commit()
                return
            if (
                self.job.conflict_policy == "skip"
                and entity.asset_id is not None
                and await self._asset_taken(db, entity.asset_id)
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

    async def _skip_conflict(self, db: AsyncSession, entity: homebox.Entity) -> None:
        self.progress.result["skipped_conflicts"] += 1
        await self.progress.handled(db)
        await db.commit()

    async def _read(self, attachment: homebox.Attachment, what: str, entity: homebox.Entity):
        await self.progress.keep_lease()
        try:
            return await anyio.to_thread.run_sync(
                self.archive.read_attachment, attachment.ref, self.files.file_limits.max_bytes
            )
        except homebox.AttachmentUnreadable as error:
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
        if asset_id is not None and await self._asset_taken(db, asset_id):
            if self.job.conflict_policy == "skip":
                # Taken while its files were read.
                await self.files.discard(stored)
                stored.clear()
                await self._skip_conflict(db, entity)
                return
            self.progress.result["renumbered"] += 1
            asset_id = await self._new_asset_id(db)
        elif asset_id is None:
            asset_id = await self._new_asset_id(db)
        parent_id = await self._parent_id(db, entity)
        created_at = entity.created_at or utc_now()
        thing = Thing(
            workspace_id=workspace_id,
            parent_id=parent_id,
            asset_id=asset_id,
            import_ref=entity.import_ref,
            name=entity.name,
            notes=entity.notes,
            is_place=entity.is_place,
            status=entity.status,
            quantity=entity.quantity,
            manufacturer=entity.manufacturer,
            model=entity.model,
            serial_number=entity.serial_number,
            purchased_at=entity.purchased_at,
            price=entity.price,
            currency=self.job.currency if entity.price is not None else None,
            vendor=entity.vendor,
            warranty_until=entity.warranty_until,
            created_at=created_at,
        )
        # The defaults of a Thing made here: a place shows Purchase & warranty
        # only with something recorded in it.
        for flag, shown in builtin.shown_on_create(
            entity.is_place, builtin.PURCHASE.values(thing)
        ).items():
            setattr(thing, flag, shown)
        db.add(thing)
        await db.flush()

        tags, left_out = _merged_tags(self.job.tags, entity.tags)
        if left_out:
            self.progress.warn(
                "tags_left_out",
                f"{entity.name}: {left_out} of its own tags left out"
                f" — a thing holds at most {TAGS_MAX} with the import's tags",
            )
        if tags:
            known = set(
                (
                    await db.execute(
                        select(Tag.name_key).where(
                            Tag.workspace_id == workspace_id,
                            Tag.name_key.in_([name_key(tag) for tag in tags]),
                        )
                    )
                ).scalars()
            )
            self.progress.result["tags_created"] += sum(
                1 for tag in tags if name_key(tag) not in known
            )
            tag_ids = await tag_ids_for(db, workspace_id, tags)
            await db.execute(
                insert(ThingTag),
                [
                    {"workspace_id": workspace_id, "thing_id": thing.id, "tag_id": tag_id}
                    for tag_id in dict.fromkeys(tag_ids)
                ],
            )

        photo_position = 0
        for item in stored:
            db.add(
                ThingFile(
                    id=item.id,
                    workspace_id=workspace_id,
                    thing_id=thing.id,
                    role=item.role,
                    name=item.name,
                    content_type=item.content_type,
                    size_bytes=item.size_bytes,
                    sha256=item.sha256,
                    width=item.width,
                    height=item.height,
                    kind=item.kind,
                    position=photo_position if item.role == PHOTO else 0,
                )
            )
            if item.role == PHOTO:
                photo_position += 1
        photos = sum(1 for item in stored if item.role == PHOTO)
        documents = len(stored) - photos

        parent = await db.get(Thing, parent_id) if parent_id is not None else None
        created = event(
            workspace_id,
            thing.id,
            "created",
            {
                "name": thing.name,
                "asset_id": thing.asset_id,
                "status": thing.status,
                "parent": presenters.ref(parent),
                "tags": tags,
                "source": homebox.SOURCE,
                "photos": photos,
                "documents": documents,
            },
        )
        created.created_at = created_at
        db.add(created)
        for entry in entity.maintenance:
            db.add(_maintenance_event(workspace_id, thing.id, entry, created_at, self.job.currency))

        result = self.progress.result
        result["places" if entity.is_place else "things"] += 1
        result["photos"] += photos
        result["documents"] += documents
        result["maintenance"] += len(entity.maintenance)
        result["stored_bytes"] += sum(item.stored_bytes for item in stored)
        await self.progress.handled(db)
        await check.capture(db)
        await db.commit()


def _merged_tags(run_tags: list[str], own: list[str]) -> tuple[list[str], int]:
    """The run's tags, then the Thing's own: one per name whatever its case
    (the first spelling), at most a Thing's ``TAGS_MAX``; and how many of its
    own did not fit."""

    merged: dict[str, str] = {}
    for tag in [*run_tags, *own]:
        merged.setdefault(name_key(tag), tag)
    kept = list(merged.values())[:TAGS_MAX]
    kept_keys = {name_key(tag) for tag in kept}
    left_out = len({name_key(tag) for tag in own} - kept_keys)
    return kept, left_out


def _maintenance_event(
    workspace_id: UUID,
    thing_id: UUID,
    entry: homebox.Maintenance,
    fallback: datetime,
    currency: str,
):
    payload: dict[str, Any] = {
        "name": entry.name,
        "description": entry.description or None,
        "cost": entry.cost,
        "currency": currency if entry.cost is not None else None,
        "date": entry.on,
        "scheduled": entry.scheduled,
        "source": homebox.SOURCE,
    }
    row = event(workspace_id, thing_id, "maintenance", payload)
    # On its own day in the history (noon UTC, the same day everywhere near it).
    row.created_at = datetime.combine(entry.on, time(12), UTC) if entry.on else fallback
    return row
