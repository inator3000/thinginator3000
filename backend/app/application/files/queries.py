from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

import anyio
from inator_backend_kit import close_clean_read_transaction
from inator_backend_kit.context import OperationContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.errors import file_not_found
from app.application.files import media
from app.application.files.presenters import DOCUMENT, PHOTO, document_out, photo_list
from app.application.files.reads import owned_file, photos_of
from app.application.things.queries import get_owned_thing
from app.ports.files import FileLimits, FileStore, StoredObject, Variant
from db.models import ThingFile


@dataclass(frozen=True)
class StoredFile:
    """An opened stored variant to stream (the response closes it), what to
    call it, and the digest of the bytes its file id stands for."""

    stored: StoredObject
    content_type: str
    file_name: str
    sha256: str


async def list_photos(
    thing_id: UUID, workspace: OperationContext, db: AsyncSession, limits: FileLimits
) -> dict:
    thing = await get_owned_thing(db, workspace.workspace_id, thing_id)
    return photo_list(await photos_of(db, workspace.workspace_id, thing.id), limits.photos_max)


async def list_documents(
    thing_id: UUID, workspace: OperationContext, db: AsyncSession, limits: FileLimits
) -> dict:
    thing = await get_owned_thing(db, workspace.workspace_id, thing_id)
    documents = (
        await db.execute(
            select(ThingFile)
            .where(
                ThingFile.workspace_id == workspace.workspace_id,
                ThingFile.thing_id == thing.id,
                ThingFile.role == DOCUMENT,
            )
            .order_by(ThingFile.created_at, ThingFile.id)
        )
    ).scalars()
    return {
        "items": [document_out(document) for document in documents],
        "limit": limits.documents_max,
    }


async def read_file(
    thing_id: UUID,
    file_id: UUID,
    role: str,
    variant: Variant,
    workspace: OperationContext,
    db: AsyncSession,
    store: FileStore,
) -> StoredFile:
    """A stored file of a Thing in this workspace, opened for streaming;
    another workspace's is a 404."""

    workspace_id = workspace.workspace_id
    file = await owned_file(db, workspace_id, thing_id, file_id, role)
    stored = await anyio.to_thread.run_sync(store.open, workspace_id, file.id, variant)
    if stored is None:
        raise file_not_found()
    if variant is Variant.THUMBNAIL:
        stem = file.name.rsplit(".", 1)[0] if "." in file.name else file.name
        found = StoredFile(stored, media.THUMBNAIL_TYPE, f"{stem}-thumbnail.webp", file.sha256)
    else:
        name = file.name if role == PHOTO else media.download_name(file.name, file.content_type)
        found = StoredFile(stored, file.content_type, name, file.sha256)
    # The bytes stream after this returns: no transaction waits on a slow client.
    try:
        await close_clean_read_transaction(db)
    except BaseException:
        stored.close()
        raise
    return found
