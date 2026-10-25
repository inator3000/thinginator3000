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
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, time
from typing import Any
from uuid import UUID

import anyio
from inator_backend_kit import bind_audit_context, uuid7
from inator_backend_kit.errors import ApplicationError, InsufficientStorageError
from inator_backend_kit.file_storage import CommitCheck
from inator_backend_kit.leases import Lease, LeaseQueue, exponential_backoff
from sqlalchemy import func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files import media
from app.application.files.cleanup import remove_unless_committed
from app.application.files.presenters import DOCUMENT, PHOTO
from app.application.imports import homebox
from app.application.imports.preview import EMPTY_RESULT
from app.application.things import builtin, presenters, tree
from app.application.things.history import event
from app.application.things.tags import tag_ids_for
from app.contracts.asset_ids import MAX_ASSET_ID
from app.contracts.things import TAGS_MAX
from app.ports.files import FileLimits, FileStore, Variant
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

LEASE_SECONDS = 300
MAX_ATTEMPTS = 3
# The run's own warnings (files skipped) kept on the import; the count goes on.
MAX_RUN_WARNINGS = 200

QUEUE = LeaseQueue(
    ThingImport,
    lease_seconds=LEASE_SECONDS,
    max_attempts=MAX_ATTEMPTS,
    backoff=exponential_backoff(5.0, 300.0),
)

SessionFactory = Callable[[], AsyncSession]


class LeaseLost(Exception):
    """Another worker holds the import now; this one stops without committing."""


@dataclass(frozen=True)
class _Job:
    id: UUID
    workspace_id: UUID
    actor_id: UUID | None
    conflict_policy: str
    # What the export's prices, sales and maintenance costs are in.
    currency: str
    # Given to every Thing the run creates, before its own.
    tags: list[str]
    done: int
    result: dict


@dataclass
class _Stored:
    id: UUID
    role: str
    name: str
    content_type: str
    size_bytes: int
    sha256: str
    width: int | None = None
    height: int | None = None
    kind: str | None = None
    # Bytes written to the store: the original and its thumbnail.
    stored_bytes: int = 0


def _bind(db: AsyncSession, job: _Job) -> None:
    if job.actor_id is not None:
        bind_audit_context(db, actor_id=job.actor_id, workspace_id=job.workspace_id)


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
        job = _Job(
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
    session_factory: SessionFactory, lease: Lease, job: _Job, error: Exception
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
    job: _Job,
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
        run = _Run(
            session_factory=session_factory,
            job=job,
            archive=archive,
            entities=entities,
            store=store,
            file_limits=file_limits,
            reserved_above=reserved_above,
            result=job.result,
            done=job.done,
            total=len(export.entities),
            lease=lease,
            store_budget=import_limits.max_uncompressed_bytes,
        )
        # The first ``done`` Things committed in an earlier attempt: the order
        # is the archive's, the same on every read.
        for entity in export.entities[job.done :]:
            await run.import_one(entity)
        return run.lease
    finally:
        archive.close()


@dataclass
class _Run:
    session_factory: SessionFactory
    job: _Job
    archive: homebox.HomeboxArchive
    entities: dict[str, homebox.Entity]
    store: FileStore
    file_limits: FileLimits
    reserved_above: int
    result: dict
    done: int
    total: int
    lease: Lease
    # The most bytes the import may write to the store.
    store_budget: int

    def _warn(self, code: str, message: str) -> None:
        warnings = self.result.setdefault("warnings", [])
        if len(warnings) < MAX_RUN_WARNINGS:
            warnings.append({"code": code, "message": message, "count": 1})

    async def _progress(self, db: AsyncSession) -> None:
        """Count the Thing as handled and extend the lease, in its transaction."""

        self.done += 1
        job = await db.get(ThingImport, self.job.id)
        job.done = self.done
        job.total = self.total
        job.result = presenters.json_value(dict(self.result))
        await db.flush()
        extended = await QUEUE.extend(db, self.lease)
        if extended is None:
            raise LeaseLost
        self.lease = extended

    async def _keep_lease(self) -> None:
        """Extend the lease in a transaction of its own, before a file is read."""

        async with self.session_factory() as db:
            extended = await QUEUE.extend(db, self.lease)
            if extended is None:
                raise LeaseLost
            await db.commit()
        self.lease = extended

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
            _bind(db, self.job)
            if await self._imported_id(db, entity.import_ref) is not None:
                self.result["already_imported"] += 1
                await self._progress(db)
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
            check = self._commit_check(stored)
            try:
                await self._commit_thing(db, entity, stored, check)
            except BaseException:
                if stored:
                    await remove_unless_committed(check, lambda: self._remove(stored))
                raise

    def _commit_check(self, stored: list[_Stored]) -> CommitCheck:
        """Whether a Thing's failed commit applied: by its transaction, or
        (no id captured, SQLite) by any of its files' rows."""

        workspace_id, ids = self.job.workspace_id, [item.id for item in stored]

        async def rows_exist(fresh: AsyncSession) -> bool:
            found = await fresh.scalar(
                select(ThingFile.id)
                .where(ThingFile.workspace_id == workspace_id, ThingFile.id.in_(ids))
                .limit(1)
            )
            return found is not None

        return CommitCheck(self.session_factory, rows_exist)

    def _remove(self, stored: list[_Stored]) -> None:
        for item in stored:
            self.store.remove(self.job.workspace_id, item.id)

    async def _skip_conflict(self, db: AsyncSession, entity: homebox.Entity) -> None:
        self.result["skipped_conflicts"] += 1
        await self._progress(db)
        await db.commit()

    async def _read(self, attachment: homebox.Attachment, what: str, entity: homebox.Entity):
        await self._keep_lease()
        try:
            return await anyio.to_thread.run_sync(
                self.archive.read_attachment, attachment.ref, self.file_limits.max_bytes
            )
        except homebox.AttachmentUnreadable as error:
            reason = "is larger than allowed" if str(error) == "too_large" else "could not be read"
            self._skipped(entity, attachment, f"{what} {reason}")
            return None

    def _skipped(self, entity: homebox.Entity, attachment: homebox.Attachment, why: str) -> None:
        self.result["files_skipped"] += 1
        title = attachment.title or "unnamed file"
        self._warn("file_skipped", f"{entity.name}: “{title}” — {why}, skipped")

    async def _store_files(self, entity: homebox.Entity) -> list[_Stored]:
        stored: list[_Stored] = []
        try:
            photos = entity.photos[: self.file_limits.photos_max]
            for attachment in entity.photos[self.file_limits.photos_max :]:
                self._skipped(entity, attachment, "over the photo limit of a thing")
            for attachment in photos:
                data = await self._read(attachment, "photo", entity)
                if data is None:
                    continue
                try:
                    processed = await media.decode_photo(data)
                except ApplicationError:
                    self._skipped(entity, attachment, "not a JPEG, PNG, WebP or AVIF photo")
                    continue
                item = _Stored(
                    id=uuid7(),
                    role=PHOTO,
                    name=media.clean_name(attachment.title, "photo"),
                    content_type=processed.content_type,
                    size_bytes=len(data),
                    sha256=media.sha256(data),
                    width=processed.width,
                    height=processed.height,
                )
                contents = {Variant.ORIGINAL: data, Variant.THUMBNAIL: processed.thumbnail}
                if not self._within_budget(entity, attachment, stored, contents):
                    continue
                await self._write(item, contents)
                stored.append(item)
            documents = entity.documents[: self.file_limits.documents_max]
            for attachment in entity.documents[self.file_limits.documents_max :]:
                self._skipped(entity, attachment, "over the document limit of a thing")
            for attachment in documents:
                data = await self._read(attachment, "document", entity)
                if data is None:
                    continue
                try:
                    content_type = await anyio.to_thread.run_sync(media.document_type, data)
                except ApplicationError:
                    self._skipped(entity, attachment, "not a PDF, photo or text file")
                    continue
                item = _Stored(
                    id=uuid7(),
                    role=DOCUMENT,
                    name=media.clean_name(attachment.title, "document"),
                    content_type=content_type,
                    size_bytes=len(data),
                    sha256=media.sha256(data),
                    kind=attachment.kind,
                )
                contents = {Variant.ORIGINAL: data}
                if not self._within_budget(entity, attachment, stored, contents):
                    continue
                await self._write(item, contents)
                stored.append(item)
        except BaseException:
            with anyio.CancelScope(shield=True):
                for item in stored:
                    await anyio.to_thread.run_sync(
                        self.store.remove, self.job.workspace_id, item.id
                    )
            raise
        return stored

    def _within_budget(
        self,
        entity: homebox.Entity,
        attachment: homebox.Attachment,
        stored: list[_Stored],
        contents: dict[Variant, bytes],
    ) -> bool:
        size = sum(len(value) for value in contents.values())
        pending = sum(item.stored_bytes for item in stored)
        if self.result["stored_bytes"] + pending + size <= self.store_budget:
            return True
        self._skipped(
            entity,
            attachment,
            "over what one import may store "
            f"({self.store_budget // (1024 * 1024)} MiB, the archive's unpacked limit)",
        )
        return False

    async def _write(self, item: _Stored, contents: dict[Variant, bytes]) -> None:
        item.stored_bytes = sum(len(value) for value in contents.values())
        self.store.check_free_space()
        await anyio.to_thread.run_sync(self.store.write, self.job.workspace_id, item.id, contents)

    async def _commit_thing(
        self, db: AsyncSession, entity: homebox.Entity, stored: list[_Stored], check: CommitCheck
    ) -> None:
        workspace_id = self.job.workspace_id
        await tree.lock_tree(db, workspace_id)
        asset_id = entity.asset_id
        if asset_id is not None and await self._asset_taken(db, asset_id):
            if self.job.conflict_policy == "skip":
                # Taken while its files were read.
                for item in stored:
                    await anyio.to_thread.run_sync(self.store.remove, workspace_id, item.id)
                stored.clear()
                await self._skip_conflict(db, entity)
                return
            self.result["renumbered"] += 1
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
            self._warn(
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
            self.result["tags_created"] += sum(1 for tag in tags if name_key(tag) not in known)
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

        self.result["places" if entity.is_place else "things"] += 1
        self.result["photos"] += photos
        self.result["documents"] += documents
        self.result["maintenance"] += len(entity.maintenance)
        self.result["stored_bytes"] += sum(item.stored_bytes for item in stored)
        await self._progress(db)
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
