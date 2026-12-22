"""Exports: one Thing with what it holds, Things picked together, or the whole
workspace, as a ZIP; or what the Things page lists, or the Things picked, as a
CSV table.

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
from app.application.exports import commands, csv_commands
from app.application.exports.archive import archive_chunks
from app.application.exports.csv_table import csv_chunks
from app.application.exports.snapshot import ExportSnapshot
from app.contracts.bulk import ThingsCsvIn, ThingsExportIn
from app.contracts.query_text import QueryText
from app.contracts.things import SortDirection, ThingSort, ThingStatus
from app.infrastructure.file_store import get_file_store
from app.ports.files import FileStore
from app.transport.dependencies import get_db, get_export_context, get_export_max_json_bytes
from app.transport.http.clients import client_key
from app.transport.http_errors import error_responses

router = APIRouter(tags=["exports"])

export_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_EXPORT_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many exports; try again in a minute",
)

# Its own budget: a table for a spreadsheet does not use up the backups'.
csv_export_rate_limit = SlidingWindowRateLimiter(
    limit=config.THING_EXPORT_RATE_PER_MINUTE,
    key_resolver=client_key,
    detail="Too many exports; try again in a minute",
)

_CSV_RESPONSE: dict = {
    200: {
        "description": (
            "The Things as a CSV table: UTF-8 with a byte order mark, RFC 4180, a cell"
            " starting with = + - or @ led by an apostrophe"
        ),
        "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
    }
}

_ZIP_RESPONSE: dict = {
    200: {
        "description": "The export, a ZIP (docs/reference/import-export.md)",
        "content": {"application/zip": {"schema": {"type": "string", "format": "binary"}}},
    }
}


class _ZipResponse(StreamingResponse):
    """A ZIP (or a CSV table) sent as it is written; closes its stream, and the file being read,
    however the response ends."""

    def __init__(
        self,
        chunks: AsyncGenerator[bytes],
        file_name: str,
        media_type: str = "application/zip",
    ) -> None:
        super().__init__(
            chunks,
            media_type=media_type,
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


def _csv_response(export: csv_commands.CsvExport, totals: bool) -> Response:
    chunks = csv_chunks(export.table, export.pages, totals=totals, first_currency=export.currency)
    return _ZipResponse(chunks, export.file_name, "text/csv; charset=utf-8")


TableColumns = Annotated[
    list[str] | None,
    Query(
        description=(
            "The Things table's columns in its order (repeat for several, at most 40):"
            " name, class, place, status, quantity, maker, model, serial, price, bought,"
            " warranty, added, or a class field as the search names it (server.ram). Left"
            " out, the table's default. Each row also has its label number, place, status,"
            " quantity, price with its total and currency, purchase date and warranty end;"
            " one the workspace hides only when asked for"
        ),
    ),
]
Totals = Annotated[
    bool,
    Query(description="A last row per currency with what the owned Things cost together"),
]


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


@router.get(
    "/things.csv",
    response_class=Response,
    responses={
        **_CSV_RESPONSE,
        **error_responses(
            errors.THING_NOT_FOUND,
            errors.FILTER_CONFLICT,
            errors.QUERY_INVALID,
            errors.SORT_FIELD_INVALID,
            errors.FIELDS_INVALID,
            errors.COLUMNS_INVALID,
        ),
    },
    dependencies=[Depends(csv_export_rate_limit)],
)
async def export_things_csv(
    q: Annotated[QueryText | None, Query(max_length=2000)] = None,
    parent_id: UUID | None = None,
    top_level: bool = False,
    within: Annotated[
        UUID | None,
        Query(description="Everything inside this Thing (404 when the workspace lacks it)"),
    ] = None,
    status: Annotated[list[ThingStatus] | None, Query()] = None,
    tag: Annotated[QueryText | None, Query(max_length=64)] = None,
    class_id: UUID | None = None,
    slotted: bool | None = None,
    sort: ThingSort = ThingSort.NAME,
    direction: SortDirection | None = None,
    sort_field: Annotated[str | None, Query(max_length=401)] = None,
    columns: TableColumns = None,
    totals: Totals = False,
    workspace: OperationContext = Depends(get_export_context),
    db: AsyncSession = Depends(get_db),
):
    """Every Thing ``GET /things`` lists with the same search, filters and
    sort, as a CSV table of the given ``columns``; the file is sent as it is
    read."""

    list_query = {
        "q": q,
        "parent_id": parent_id,
        "top_level": top_level,
        "within": within,
        "status": status,
        "tag": tag,
        "class_id": class_id,
        "slotted": slotted,
        "sort": sort,
        "direction": direction,
        "sort_field": sort_field,
    }
    export = await csv_commands.list_export(list_query, columns, workspace, db)
    return _csv_response(export, totals)


@router.post(
    "/things.csv",
    response_class=Response,
    responses={
        **_CSV_RESPONSE,
        **error_responses(errors.THING_NOT_FOUND, errors.COLUMNS_INVALID),
    },
    dependencies=[Depends(csv_export_rate_limit)],
)
async def export_picked_csv(
    payload: ThingsCsvIn,
    workspace: OperationContext = Depends(get_export_context),
    db: AsyncSession = Depends(get_db),
):
    """Up to 200 Things picked, in the order given, as ``GET /things.csv``
    writes them. One the workspace does not have fails it whole (404
    thing.not_found)."""

    export = await csv_commands.picked_export(payload.ids, payload.columns, workspace, db)
    return _csv_response(export, payload.totals)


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
