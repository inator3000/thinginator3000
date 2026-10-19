"""Photos and documents of a Thing: lists, order, cover, renames, deletes and
authenticated downloads. The two multipart uploads live in ``file_uploads``.

Downloads carry the API's credentials like every other route (the frontend
fetches them as blobs), are scoped to the caller's workspace (another
workspace's file is a plain 404), and are labelled with the type their bytes
proved at upload, never HTML or SVG, with ``nosniff`` and a sandboxing CSP.
"""

from __future__ import annotations

from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from inator_backend_kit.context import OperationContext
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.files import commands, queries
from app.application.files.presenters import DOCUMENT, PHOTO
from app.contracts.files import (
    DocumentListOut,
    DocumentOut,
    DocumentPatch,
    FileDeletedOut,
    PhotoListOut,
    PhotoOrderIn,
)
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileLimits, FileStore, Variant
from app.transport.dependencies import (
    get_db,
    get_file_limits,
    get_thing_context,
    mutation_uow_factory,
)
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["files"])


def _errors(*codes: str) -> dict:
    return application_error_responses(APPLICATION_ERROR_CATALOG, *codes)


def _binary_response(*media_types: str) -> dict:
    return {
        200: {
            "description": "The stored bytes",
            "content": {
                media_type: {"schema": {"type": "string", "format": "binary"}}
                for media_type in media_types
            },
        }
    }


def _content_disposition(disposition: str, name: str) -> str:
    fallback = (
        "".join(
            char if char.isascii() and (char.isalnum() or char in " ._-()") else "_"
            for char in name
        ).strip()
        or "file"
    )
    return f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(name, safe='')}"


def _file_response(stored: queries.StoredFile, disposition: str) -> Response:
    return Response(
        content=stored.data,
        media_type=stored.content_type,
        headers={
            "Content-Disposition": _content_disposition(disposition, stored.file_name),
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=3600",
        },
    )


@router.get(
    "/things/{thing_id}/photos",
    response_model=PhotoListOut,
    responses=_errors(errors.THING_NOT_FOUND),
)
async def list_photos(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    limits: FileLimits = Depends(get_file_limits),
):
    return await queries.list_photos(thing_id=thing_id, workspace=workspace, db=db, limits=limits)


@router.put(
    "/things/{thing_id}/photos/order",
    response_model=PhotoListOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.PHOTO_ORDER_MISMATCH),
)
async def reorder_photos(
    thing_id: UUID,
    payload: PhotoOrderIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    limits: FileLimits = Depends(get_file_limits),
):
    """Put the photos in this order; the first becomes the cover."""

    return await commands.reorder_photos(
        thing_id, payload, workspace, db, mutation_uow_factory(db), limits
    )


@router.post(
    "/things/{thing_id}/photos/{photo_id}/cover",
    response_model=PhotoListOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.FILE_NOT_FOUND),
)
async def set_cover(
    thing_id: UUID,
    photo_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    limits: FileLimits = Depends(get_file_limits),
):
    """Make this photo the cover: it moves to the front, the others keep their order."""

    return await commands.set_cover(
        thing_id, photo_id, workspace, db, mutation_uow_factory(db), limits
    )


@router.delete(
    "/things/{thing_id}/photos/{photo_id}",
    response_model=FileDeletedOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.FILE_NOT_FOUND),
)
async def delete_photo(
    thing_id: UUID,
    photo_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """Remove a photo; if it was the cover, the next one becomes the cover."""

    return await commands.remove_file(
        thing_id, photo_id, PHOTO, workspace, db, mutation_uow_factory(db), store
    )


@router.get(
    "/things/{thing_id}/photos/{photo_id}/thumbnail",
    response_class=Response,
    responses={**_binary_response("image/webp"), **_errors(errors.FILE_NOT_FOUND)},
)
async def photo_thumbnail(
    thing_id: UUID,
    photo_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    stored = await queries.read_file(
        thing_id, photo_id, PHOTO, Variant.THUMBNAIL, workspace, db, store
    )
    return _file_response(stored, "inline")


@router.get(
    "/things/{thing_id}/photos/{photo_id}/original",
    response_class=Response,
    responses={
        **_binary_response("image/jpeg", "image/png", "image/webp", "image/avif"),
        **_errors(errors.FILE_NOT_FOUND),
    },
)
async def photo_original(
    thing_id: UUID,
    photo_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """The photo exactly as uploaded (with its metadata)."""

    stored = await queries.read_file(
        thing_id, photo_id, PHOTO, Variant.ORIGINAL, workspace, db, store
    )
    return _file_response(stored, "inline")


@router.get(
    "/things/{thing_id}/documents",
    response_model=DocumentListOut,
    responses=_errors(errors.THING_NOT_FOUND),
)
async def list_documents(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    limits: FileLimits = Depends(get_file_limits),
):
    return await queries.list_documents(
        thing_id=thing_id, workspace=workspace, db=db, limits=limits
    )


@router.patch(
    "/things/{thing_id}/documents/{document_id}",
    response_model=DocumentOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.FILE_NOT_FOUND),
)
async def update_document(
    thing_id: UUID,
    document_id: UUID,
    payload: DocumentPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.update_document(
        thing_id, document_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.delete(
    "/things/{thing_id}/documents/{document_id}",
    response_model=FileDeletedOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.FILE_NOT_FOUND),
)
async def delete_document(
    thing_id: UUID,
    document_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    return await commands.remove_file(
        thing_id, document_id, DOCUMENT, workspace, db, mutation_uow_factory(db), store
    )


@router.get(
    "/things/{thing_id}/documents/{document_id}/file",
    response_class=Response,
    responses={
        **_binary_response(
            "application/pdf", "image/jpeg", "image/png", "image/webp", "image/avif", "text/plain"
        ),
        **_errors(errors.FILE_NOT_FOUND),
    },
)
async def download_document(
    thing_id: UUID,
    document_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
):
    """The document as a download (``Content-Disposition: attachment``)."""

    stored = await queries.read_file(
        thing_id, document_id, DOCUMENT, Variant.ORIGINAL, workspace, db, store
    )
    return _file_response(stored, "attachment")
