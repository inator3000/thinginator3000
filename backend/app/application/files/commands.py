"""Adding, ordering, renaming and removing a Thing's photos and documents.

The order of an upload keeps the database and the disk consistent:

1. ``admit_upload`` answers what it can before the body is read (the Thing,
   the per-Thing limit, the disk reserve) and closes the read transaction, so
   no transaction stays open while a slow client sends its file;
2. the file is read into memory and processed under one of the process's
   ``UPLOAD_SLOTS`` (``upload_slot``): at most that many bodies of up to
   ``THING_FILE_MAX_BYTES`` are held at once, next to the one decode the kit
   budgets for. An upload that waits ``UPLOAD_SLOT_WAIT_SECONDS`` for a slot
   is refused with 503 and ``Retry-After``;
3. the bytes are checked and the files written (atomically) before the row;
4. the row and its event commit under the workspace's tree lock, the same
   lock a Thing delete holds, so a file cannot be added to a Thing that is
   being deleted with its subtree. If that transaction fails, the files
   written in step 3 are removed again, but only when the transaction is
   known not to have committed (backend-kit's ``CommitCheck``: PostgreSQL's
   status of that transaction): a commit the server applied, or is still
   applying, while its answer was lost keeps its files, so a row never loses
   its file. Files kept in doubt are left to the operator's
   ``scripts.files_reconcile``.

Removals run the other way round: the row goes first, the files once that has
committed (a failed unlink leaves an unreferenced file, never a dangling row).
"""

from __future__ import annotations

import asyncio
import weakref
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction, uuid7
from inator_backend_kit.context import OperationContext
from inator_backend_kit.file_storage import CommitCheck, write_then_commit
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import (
    file_limit,
    file_not_found,
    file_uploads_busy,
    photo_order_mismatch,
)
from app.application.files import media
from app.application.files.cleanup import remove_stored
from app.application.files.presenters import (
    DOCUMENT,
    PHOTO,
    document_out,
    photo_list,
    photo_out,
    ref,
)
from app.application.files.reads import count_files, owned_file, photos_of
from app.application.things import tree
from app.application.things.history import event as thing_event
from app.application.things.queries import get_owned_thing
from app.contracts.files import (
    DocumentKind,
    DocumentOut,
    DocumentPatch,
    FileDeletedOut,
    PhotoListOut,
    PhotoOrderIn,
    PhotoOut,
)
from app.ports.files import FileLimits, FileStore, Variant
from app.ports.persistence import UnitOfWorkFactory
from db.models import ThingFile

# Upload bodies read into memory and processed at once in the process (each
# up to 25 MiB), how long one waits for a slot, and the wait it is told.
UPLOAD_SLOTS = 4
UPLOAD_SLOT_WAIT_SECONDS = 20
UPLOAD_RETRY_AFTER_SECONDS = 10
_UPLOAD_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, anyio.CapacityLimiter] = (
    weakref.WeakKeyDictionary()
)


@asynccontextmanager
async def upload_slot() -> AsyncIterator[None]:
    """Hold one of the process's ``UPLOAD_SLOTS`` while a body is read and
    processed; 503 ``file.uploads_busy`` when none frees up in time."""

    loop = asyncio.get_running_loop()
    slots = _UPLOAD_SLOTS.get(loop)
    if slots is None:
        slots = _UPLOAD_SLOTS[loop] = anyio.CapacityLimiter(UPLOAD_SLOTS)
    try:
        with anyio.fail_after(UPLOAD_SLOT_WAIT_SECONDS):
            await slots.acquire()
    except TimeoutError:
        raise file_uploads_busy(UPLOAD_RETRY_AFTER_SECONDS) from None
    try:
        yield
    finally:
        slots.release()


@dataclass(frozen=True)
class Upload:
    file_name: str | None
    data: bytes


def _limit(role: str, limits: FileLimits) -> int:
    return limits.photos_max if role == PHOTO else limits.documents_max


async def admit_upload(
    thing_id: UUID,
    role: str,
    workspace: OperationContext,
    db: AsyncSession,
    store: FileStore,
    limits: FileLimits,
) -> None:
    """Refuse an upload before its body is read: unknown Thing (404), the
    Thing's limit reached (409), the disk below its reserve (507)."""

    await get_owned_thing(db, workspace.workspace_id, thing_id)
    limit = _limit(role, limits)
    if await count_files(db, workspace.workspace_id, thing_id, role) >= limit:
        raise file_limit(limit)
    store.check_free_space()
    await close_clean_read_transaction(db)


async def _store_then_commit(
    *,
    db: AsyncSession,
    store: FileStore,
    workspace_id: UUID,
    file_id: UUID,
    contents: dict[Variant, bytes],
    commit,
):
    """Write the files, then run ``commit(check)``, which calls
    ``check.capture(db)`` just before its COMMIT; if it fails, remove the
    files only when that transaction is known not to have committed."""

    async def row_exists(fresh: AsyncSession) -> bool:
        found = await fresh.scalar(
            select(ThingFile.id).where(
                ThingFile.workspace_id == workspace_id, ThingFile.id == file_id
            )
        )
        return found is not None

    # A fresh session: the request's may be the one whose commit broke.
    check = CommitCheck(lambda: AsyncSession(db.bind), row_exists)
    return await write_then_commit(
        store, workspace_id, file_id, contents, lambda: commit(check), committed=check
    )


async def add_photo(
    thing_id: UUID,
    upload: Upload,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
    limits: FileLimits,
) -> PhotoOut:
    workspace_id = workspace.workspace_id
    processed = await media.decode_photo(upload.data)
    file_id = uuid7()

    async def commit(check: CommitCheck) -> PhotoOut:
        async with uow_factory() as uow:
            await tree.lock_tree(db, workspace_id)
            thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
            photos = await photos_of(db, workspace_id, thing.id)
            if len(photos) >= limits.photos_max:
                raise file_limit(limits.photos_max)
            photo = ThingFile(
                id=file_id,
                workspace_id=workspace_id,
                thing_id=thing.id,
                role=PHOTO,
                name=media.clean_name(upload.file_name, "photo"),
                content_type=processed.content_type,
                size_bytes=len(upload.data),
                sha256=media.sha256(upload.data),
                width=processed.width,
                height=processed.height,
                position=(photos[-1].position + 1) if photos else 0,
            )
            db.add(photo)
            db.add(
                thing_event(
                    workspace_id,
                    thing.id,
                    "photo_added",
                    {"photo": ref(photo), "cover": not photos},
                )
            )
            await db.flush()
            result = PhotoOut.model_validate(photo_out(photo, is_cover=not photos))
            await check.capture(db)
            await uow.commit()
            return result

    return await _store_then_commit(
        db=db,
        store=store,
        workspace_id=workspace_id,
        file_id=file_id,
        contents={Variant.ORIGINAL: upload.data, Variant.THUMBNAIL: processed.thumbnail},
        commit=commit,
    )


async def add_document(
    thing_id: UUID,
    upload: Upload,
    name: str | None,
    kind: DocumentKind | None,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
    limits: FileLimits,
) -> DocumentOut:
    workspace_id = workspace.workspace_id
    content_type = await anyio.to_thread.run_sync(media.document_type, upload.data)
    file_id = uuid7()

    async def commit(check: CommitCheck) -> DocumentOut:
        async with uow_factory() as uow:
            await tree.lock_tree(db, workspace_id)
            thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
            if await count_files(db, workspace_id, thing.id, DOCUMENT) >= limits.documents_max:
                raise file_limit(limits.documents_max)
            document = ThingFile(
                id=file_id,
                workspace_id=workspace_id,
                thing_id=thing.id,
                role=DOCUMENT,
                name=name or media.clean_name(upload.file_name, "document"),
                content_type=content_type,
                size_bytes=len(upload.data),
                sha256=media.sha256(upload.data),
                kind=kind.value if kind else None,
            )
            db.add(document)
            db.add(
                thing_event(
                    workspace_id,
                    thing.id,
                    "document_added",
                    {"document": ref(document), "kind": document.kind},
                )
            )
            await db.flush()
            result = DocumentOut.model_validate(document_out(document))
            await check.capture(db)
            await uow.commit()
            return result

    return await _store_then_commit(
        db=db,
        store=store,
        workspace_id=workspace_id,
        file_id=file_id,
        contents={Variant.ORIGINAL: upload.data},
        commit=commit,
    )


async def _reordered(
    db: AsyncSession,
    workspace_id: UUID,
    thing_id: UUID,
    photos: list[ThingFile],
    order: list[ThingFile],
) -> None:
    """Store ``order`` as the photos' positions and record a new cover."""

    old_cover = photos[0] if photos else None
    for position, photo in enumerate(order):
        photo.position = position
    new_cover = order[0] if order else None
    if old_cover is not None and new_cover is not None and old_cover.id != new_cover.id:
        db.add(
            thing_event(
                workspace_id,
                thing_id,
                "cover_changed",
                {"from": ref(old_cover), "to": ref(new_cover)},
            )
        )
    await db.flush()


async def set_cover(
    thing_id: UUID,
    photo_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    limits: FileLimits,
) -> PhotoListOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        photos = await photos_of(db, workspace_id, thing.id)
        chosen = next((photo for photo in photos if photo.id == photo_id), None)
        if chosen is None:
            raise file_not_found()
        order = [chosen, *(photo for photo in photos if photo.id != photo_id)]
        await _reordered(db, workspace_id, thing.id, photos, order)
        result = PhotoListOut.model_validate(photo_list(order, limits.photos_max))
        await uow.commit()
        return result


async def reorder_photos(
    thing_id: UUID,
    payload: PhotoOrderIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    limits: FileLimits,
) -> PhotoListOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        photos = await photos_of(db, workspace_id, thing.id)
        by_id = {photo.id: photo for photo in photos}
        if len(payload.photo_ids) != len(by_id) or set(payload.photo_ids) != set(by_id):
            raise photo_order_mismatch()
        order = [by_id[photo_id] for photo_id in payload.photo_ids]
        await _reordered(db, workspace_id, thing.id, photos, order)
        result = PhotoListOut.model_validate(photo_list(order, limits.photos_max))
        await uow.commit()
        return result


async def update_document(
    thing_id: UUID,
    document_id: UUID,
    payload: DocumentPatch,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> DocumentOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        document = await owned_file(db, workspace_id, thing.id, document_id, DOCUMENT)
        patch = payload.model_dump(exclude_unset=True)
        changes = {}
        if patch.get("name") is not None and patch["name"] != document.name:
            changes["name"] = {"from": document.name, "to": patch["name"]}
            document.name = patch["name"]
        if "kind" in patch:
            kind = patch["kind"].value if patch["kind"] else None
            if kind != document.kind:
                changes["kind"] = {"from": document.kind, "to": kind}
                document.kind = kind
        if changes:
            db.add(
                thing_event(
                    workspace_id,
                    thing.id,
                    "document_updated",
                    {"document": ref(document), "changes": changes},
                )
            )
        await db.flush()
        result = DocumentOut.model_validate(document_out(document))
        await uow.commit()
        return result


async def remove_file(
    thing_id: UUID,
    file_id: UUID,
    role: str,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
) -> FileDeletedOut:
    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        file = await owned_file(db, workspace_id, thing.id, file_id, role)
        if role == PHOTO:
            photos = await photos_of(db, workspace_id, thing.id)
            remaining = [photo for photo in photos if photo.id != file.id]
            db.add(thing_event(workspace_id, thing.id, "photo_removed", {"photo": ref(file)}))
            await _reordered(db, workspace_id, thing.id, photos, remaining)
        else:
            db.add(thing_event(workspace_id, thing.id, "document_removed", {"document": ref(file)}))
        await db.delete(file)
        await db.flush()
        await uow.commit()
    await remove_stored(store, workspace_id, [file_id])
    return FileDeletedOut(ok=True)
