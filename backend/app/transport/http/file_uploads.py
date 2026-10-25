"""The two multipart uploads: the one place a route makes several awaited calls.

An upload route reads its body itself, after authentication and the checks
that need no body (``admit_upload``: the Thing, the per-Thing limit, the disk
reserve, then the read transaction is closed): an anonymous client or a full
disk is answered before a byte of the file is spooled, and no transaction
stays open while a slow client sends it. So each endpoint admits, reads, then
runs the command: three calls on purpose, kept in this module apart from the
one-call endpoints of ``files``. The kit caps the body at the ASGI boundary
(``request_body_limit``) a little above the per-file limit, for the multipart
framing. The multipart body is spooled (to disk past 1 MiB) before an upload
slot is taken, so a slow client holds none; the file is read into memory and
processed under the slot (``commands.upload_slot``).
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from fastapi.exceptions import RequestValidationError
from inator_backend_kit import read_multipart_form, request_body_limit
from inator_backend_kit.context import OperationContext
from inator_backend_kit.disk_space import INSUFFICIENT_STORAGE
from inator_backend_kit.http_error_responses import application_error_responses
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.datastructures import FormData, UploadFile

from app import config
from app.application import errors
from app.application.files import commands
from app.application.files.presenters import DOCUMENT, PHOTO
from app.contracts.files import DocumentOut, DocumentPatch, PhotoOut
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileLimits, FileStore
from app.transport.dependencies import (
    get_db,
    get_file_limits,
    get_thing_context,
    mutation_uow_factory,
)
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["files"])

# The multipart framing and the small text fields around the file.
_MULTIPART_OVERHEAD_BYTES = 1024 * 1024
_UPLOAD_BODY_LIMIT = config.THING_FILE_MAX_BYTES + _MULTIPART_OVERHEAD_BYTES

_UPLOAD_ERRORS = application_error_responses(
    APPLICATION_ERROR_CATALOG,
    errors.THING_NOT_FOUND,
    errors.FILE_LIMIT,
    errors.FILE_MISSING,
    errors.FILE_TOO_LARGE,
    errors.FILE_UNSUPPORTED,
    errors.FILE_UPLOADS_BUSY,
    INSUFFICIENT_STORAGE,
)


def _multipart_body(extra_properties: dict | None = None) -> dict:
    return {
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": ["file"],
                        "properties": {
                            "file": {"type": "string", "format": "binary"},
                            **(extra_properties or {}),
                        },
                    }
                }
            },
        }
    }


@asynccontextmanager
async def _upload_form(request: Request) -> AsyncIterator[FormData]:
    """The parsed multipart body, its spooled file closed afterwards."""

    # A body over the route's limit answers the kit's 413; a malformed one
    # (Starlette's bare 400) is a missing file.
    form = await read_multipart_form(
        request, malformed=errors.file_missing, max_files=1, max_fields=8, max_part_size=64 * 1024
    )
    try:
        yield form
    finally:
        await form.close()


async def _read_upload(
    form: FormData, limits: FileLimits
) -> tuple[commands.Upload, dict[str, str]]:
    """The multipart field ``file`` (one file) and the text fields beside it."""

    file = form.get("file")
    if not isinstance(file, UploadFile):
        raise errors.file_missing()
    data = await file.read(limits.max_bytes + 1)
    if len(data) > limits.max_bytes:
        raise errors.file_too_large(limits.max_bytes)
    if not data:
        raise errors.unsupported_file()
    fields = {key: value for key, value in form.items() if isinstance(value, str)}
    return commands.Upload(file_name=file.filename, data=data), fields


@router.post(
    "/things/{thing_id}/photos",
    response_model=PhotoOut,
    status_code=201,
    responses=_UPLOAD_ERRORS,
    openapi_extra=_multipart_body(),
)
@request_body_limit(_UPLOAD_BODY_LIMIT)
async def upload_photo(
    thing_id: UUID,
    request: Request,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    limits: FileLimits = Depends(get_file_limits),
):
    """Add a JPEG, PNG, WebP or AVIF photo; the Thing's first photo is its cover."""

    await commands.admit_upload(thing_id, PHOTO, workspace, db, store, limits)
    async with _upload_form(request) as form, commands.upload_slot():
        upload, _fields = await _read_upload(form, limits)
        return await commands.add_photo(
            thing_id, upload, workspace, db, mutation_uow_factory(db), store, limits
        )


@router.post(
    "/things/{thing_id}/documents",
    response_model=DocumentOut,
    status_code=201,
    responses=_UPLOAD_ERRORS,
    openapi_extra=_multipart_body(
        {
            "name": {"type": "string", "minLength": 1, "maxLength": 200},
            "kind": {"type": "string", "enum": ["manual", "receipt", "warranty", "other"]},
        }
    ),
)
@request_body_limit(_UPLOAD_BODY_LIMIT)
async def upload_document(
    thing_id: UUID,
    request: Request,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    limits: FileLimits = Depends(get_file_limits),
):
    """Add a PDF, an image or a text file; ``name`` defaults to the file's name."""

    await commands.admit_upload(thing_id, DOCUMENT, workspace, db, store, limits)
    async with _upload_form(request) as form, commands.upload_slot():
        upload, fields = await _read_upload(form, limits)
        try:
            meta = DocumentPatch.model_validate(
                {key: fields[key] for key in ("name", "kind") if fields.get(key)}
            )
        except ValidationError as error:
            raise RequestValidationError(error.errors(include_url=False)) from error
        return await commands.add_document(
            thing_id,
            upload,
            meta.name,
            meta.kind,
            workspace,
            db,
            mutation_uow_factory(db),
            store,
            limits,
        )
