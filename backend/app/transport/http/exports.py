"""Exports: one Thing with what it holds, Things picked together, or the whole
workspace, as a ZIP.

For the workspace's owners and editors, limited per client like other costly
routes. The body is written as it is sent: only the export's JSON is read
ahead (one at a time, measured against what one import may read), so what
cannot be sent is refused before the first byte, and no transaction stays
open while a slow client reads.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import StreamingResponse
from inator_backend_kit import SlidingWindowRateLimiter
from inator_backend_kit.context import OperationContext
from inator_backend_kit.file_responses import FileCache, content_disposition
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.types import Receive, Scope, Send

from app import config
from app.application import errors
from app.application.exports import commands
from app.application.exports.archive import archive_chunks
from app.application.exports.snapshot import ExportSnapshot
from app.contracts.bulk import ThingsExportIn
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import get_db, get_export_context, get_export_max_json_bytes
from app.transport.http_errors import error_responses

router = APIRouter(tags=["exports"])

export_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_EXPORT_RATE_PER_MINUTE,
    detail="Too many exports; try again in a minute",
)

_ZIP_RESPONSE: dict = {
    200: {
        "description": "The export, a ZIP (README: Export)",
        "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
    }
}


class _ZipResponse(StreamingResponse):
    """Closes its stream, and the file being read, however the response ends."""

    def __init__(self, chunks: AsyncGenerator[bytes], file_name: str) -> None:
        super().__init__(
            chunks,
            media_type="application/zip",
            headers={
                "Content-Disposition": content_disposition("attachment", file_name),
                "Cache-Control": FileCache.NO_STORE,
                "X-Content-Type-Options": "nosniff",
            },
        )
        self._chunks = chunks

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            await self._chunks.aclose()


HideOutsideNames = Annotated[
    bool,
    Query(
        description=(
            "History names a Thing that is not in the export as “another thing” or"
            " “another place”, never by its name nor by its label number."
        )
    ),
]


def _response(snapshot: ExportSnapshot, store: FileStore) -> Response:
    return _ZipResponse(archive_chunks(snapshot, store), snapshot.file_name)


@router.get(
    "/export",
    response_class=Response,
    responses={
        **_ZIP_RESPONSE,
        **error_responses(errors.EXPORT_TOO_LARGE, errors.EXPORT_BUSY),
    },
    dependencies=[Depends(export_rate_limit)],
)
async def export_workspace(
    request: Request,
    hide_outside_names: HideOutsideNames = False,
    workspace: OperationContext = Depends(get_export_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    max_json_bytes: int = Depends(get_export_max_json_bytes),
):
    """Every Thing of the workspace, with its classes, files and history."""

    snapshot = await commands.prepare_export(
        None, True, workspace, db, max_json_bytes, request.app.version, hide_outside_names
    )
    return _response(snapshot, store)


@router.get(
    "/things/{thing_id}/export",
    response_class=Response,
    responses={
        **_ZIP_RESPONSE,
        **error_responses(errors.THING_NOT_FOUND, errors.EXPORT_TOO_LARGE, errors.EXPORT_BUSY),
    },
    dependencies=[Depends(export_rate_limit)],
)
async def export_thing(
    request: Request,
    thing_id: UUID,
    contents: Annotated[bool, Query(description="With everything inside it.")] = True,
    hide_outside_names: HideOutsideNames = False,
    workspace: OperationContext = Depends(get_export_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    max_json_bytes: int = Depends(get_export_max_json_bytes),
):
    """One Thing, with what it holds unless ``contents`` is false, its classes,
    files and history."""

    snapshot = await commands.prepare_export(
        [thing_id], contents, workspace, db, max_json_bytes, request.app.version, hide_outside_names
    )
    return _response(snapshot, store)


@router.post(
    "/things:export",
    response_class=Response,
    responses={
        **_ZIP_RESPONSE,
        **error_responses(errors.THING_NOT_FOUND, errors.EXPORT_TOO_LARGE, errors.EXPORT_BUSY),
    },
    dependencies=[Depends(export_rate_limit)],
)
async def export_things(
    request: Request,
    payload: ThingsExportIn,
    workspace: OperationContext = Depends(get_export_context),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    max_json_bytes: int = Depends(get_export_max_json_bytes),
):
    """Up to 200 Things in one export, as ``GET /things/{id}/export`` gives one:
    each with what it holds unless ``contents`` is false, their classes, files
    and history; no lists. One the workspace does not have fails it whole
    (404 thing.not_found)."""

    snapshot = await commands.prepare_export(
        payload.ids,
        payload.contents,
        workspace,
        db,
        max_json_bytes,
        request.app.version,
        payload.hide_outside_names,
    )
    return _response(snapshot, store)
