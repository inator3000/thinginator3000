"""Routes of saved views: every member lists them, owners and editors change them."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.saved_views import commands
from app.contracts.saved_views import (
    SavedViewDeletedOut,
    SavedViewIn,
    SavedViewListOut,
    SavedViewOut,
    SavedViewPatch,
)
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["saved views"])


@router.get("/saved-views", response_model=SavedViewListOut)
async def list_saved_views(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's saved views of its Things, by name."""

    return await commands.list_views(workspace=workspace, db=db)


@router.post(
    "/saved-views",
    response_model=SavedViewOut,
    status_code=201,
    responses=error_responses(errors.VIEW_NAME_TAKEN, errors.VIEW_LIMIT, errors.THING_NOT_FOUND),
)
async def create_saved_view(
    payload: SavedViewIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A search, its filters, rows, cards or a table with its columns, and a
    sort, under a name the workspace's views do not have yet (any case)."""

    return await commands.create_view(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.patch(
    "/saved-views/{view_id}",
    response_model=SavedViewOut,
    responses=error_responses(
        errors.VIEW_NOT_FOUND, errors.VIEW_NAME_TAKEN, errors.THING_NOT_FOUND
    ),
)
async def update_saved_view(
    view_id: UUID,
    payload: SavedViewPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Renames the view or saves another state into it: only the fields sent change."""

    return await commands.update_view(
        view_id=view_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/saved-views/{view_id}",
    response_model=SavedViewDeletedOut,
    responses=error_responses(errors.VIEW_NOT_FOUND),
)
async def delete_saved_view(
    view_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await commands.delete_view(
        view_id=view_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )
