"""Imports of a workspace: list, one import, start it, discard it.

Every route is for the workspace's owners only, reads included. The upload
(several awaited calls, like the file uploads) lives in ``import_uploads``.
"""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.imports import commands
from app.contracts.imports import ImportDeletedOut, ImportListOut, ImportOut, ImportStartIn
from app.infrastructure.import_archives import get_import_archives
from app.ports.imports import ImportArchives
from app.transport.dependencies import get_db, get_import_context, mutation_uow_factory
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["imports"])


def _errors(*codes: str) -> dict:
    return application_error_responses(APPLICATION_ERROR_CATALOG, *codes)


@router.get("/imports", response_model=ImportListOut)
async def list_imports(
    workspace: OperationContext = Depends(get_import_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's latest imports, newest first."""

    return await commands.list_imports(workspace, db)


@router.get(
    "/imports/{import_id}",
    response_model=ImportOut,
    responses=_errors(errors.IMPORT_NOT_FOUND),
)
async def get_import(
    import_id: UUID,
    workspace: OperationContext = Depends(get_import_context),
    db: AsyncSession = Depends(get_db),
):
    """One import: its preview, and while it runs its progress (``done`` of ``total``)."""

    return await commands.get_import(import_id, workspace, db)


@router.post(
    "/imports/{import_id}/start",
    response_model=ImportOut,
    responses=_errors(
        errors.IMPORT_NOT_FOUND,
        errors.IMPORT_IN_PROGRESS,
        errors.IMPORT_NOT_STARTABLE,
        errors.IMPORT_RUN_SETTINGS_FIXED,
    ),
)
async def start_import(
    import_id: UUID,
    payload: ImportStartIn,
    workspace: OperationContext = Depends(get_import_context),
    db: AsyncSession = Depends(get_db),
):
    """Import a previewed export in the background, or carry on with one that
    stopped. ``conflict_policy`` says what happens to a Thing whose asset id
    is taken: ``renumber`` (default) or ``skip``. ``currency`` and ``tags``
    are set by the first start; once Things are imported, a different value
    is a 409 (``import.run_settings_fixed``)."""

    return await commands.start_import(import_id, payload, workspace, db, mutation_uow_factory(db))


@router.delete(
    "/imports/{import_id}",
    response_model=ImportDeletedOut,
    responses=_errors(errors.IMPORT_NOT_FOUND, errors.IMPORT_IN_PROGRESS),
)
async def delete_import(
    import_id: UUID,
    workspace: OperationContext = Depends(get_import_context),
    db: AsyncSession = Depends(get_db),
    archives: ImportArchives = Depends(get_import_archives),
):
    """Discard an import that is not running, with its uploaded file; the
    Things it imported stay."""

    return await commands.delete_import(
        import_id, workspace, db, mutation_uow_factory(db), archives
    )
