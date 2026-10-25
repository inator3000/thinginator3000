"""The export upload: like the file uploads, a route with several awaited calls.

The body is the ZIP itself (``application/zip``), not a multipart form, so it
streams straight to disk below the file store, never into memory or the
multipart spool. The route admits it first (owner, no other import running,
room on disk for the declared length, a declared length within the limit)
and closes the read transaction, then receives the body, then reads the
archive for the preview and records it. The kit caps the body at the ASGI
boundary at the same limit.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from inator_backend_kit import request_body_limit, uuid7
from inator_backend_kit.context import OperationContext
from inator_backend_kit.disk_space import INSUFFICIENT_STORAGE
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.application import errors
from app.application.imports import commands
from app.contracts.imports import ImportOut
from app.infrastructure.import_archives import get_import_archives
from app.ports.imports import ImportArchives, ImportLimits
from app.transport.dependencies import (
    get_db,
    get_import_context,
    get_import_limits,
    mutation_uow_factory,
)
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["imports"])


def _declared_length(request: Request) -> int | None:
    value = request.headers.get("content-length")
    return int(value) if value is not None and value.isdigit() else None


@router.post(
    "/imports/homebox",
    response_model=ImportOut,
    status_code=201,
    responses=application_error_responses(
        APPLICATION_ERROR_CATALOG,
        errors.IMPORT_IN_PROGRESS,
        errors.IMPORT_TOO_LARGE,
        errors.IMPORT_INVALID_ARCHIVE,
        errors.IMPORT_ARCHIVE_TOO_LARGE,
        errors.IMPORT_EXPORT_TOO_COMPLEX,
        errors.IMPORT_BUSY,
        INSUFFICIENT_STORAGE,
    ),
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
        }
    },
)
@request_body_limit(config.THING_IMPORT_MAX_BYTES)
async def upload_homebox_export(
    request: Request,
    name: Annotated[str | None, Query(max_length=200)] = None,
    workspace: OperationContext = Depends(get_import_context),
    db: AsyncSession = Depends(get_db),
    archives: ImportArchives = Depends(get_import_archives),
    limits: ImportLimits = Depends(get_import_limits),
):
    """Upload Homebox's collection export (Tools → Export, a ZIP) and get its
    preview. Nothing is imported until the import is started."""

    await commands.admit_import(_declared_length(request), workspace, db, archives, limits)
    import_id = uuid7()
    size = await commands.receive_archive(request.stream(), import_id, workspace, archives, limits)
    return await commands.create_import(
        import_id, name, size, workspace, db, mutation_uow_factory(db), archives, limits
    )
