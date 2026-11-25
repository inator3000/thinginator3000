"""Routes of Scan several: each member's own selection, a viewer's too."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Response
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors, scan_session
from app.contracts.scan import (
    ScanSessionAddOut,
    ScanSessionItemIn,
    ScanSessionOut,
    ScanSessionRemoveIn,
)
from app.transport.dependencies import get_dashboard_context, get_db, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["scan"])

# A member's own selection, as their own dashboards are: every member reads
# and changes theirs, a viewer too (the bar's actions ask for more).
member_context = get_dashboard_context


@router.get("/scan-session", response_model=ScanSessionOut)
async def get_scan_session(
    workspace: OperationContext = Depends(member_context),
    db: AsyncSession = Depends(get_db),
):
    """The caller's Scan several in the workspace: the Things gathered on
    any of their devices, newest first. Over (empty) 24 hours after its
    last change."""

    return await scan_session.read(workspace=workspace, db=db)


@router.post(
    "/scan-session/items",
    response_model=ScanSessionAddOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.SCAN_ITEM_LIMIT),
)
async def add_scan_session_item(
    payload: ScanSessionItemIn,
    workspace: OperationContext = Depends(member_context),
    db: AsyncSession = Depends(get_db),
):
    """Puts a Thing in, first, unless it is in already (``added: false``, it
    keeps its place). Starts a session when there is none or it is over."""

    return await scan_session.add(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.delete(
    "/scan-session/items/{thing_id}",
    response_model=ScanSessionOut,
    responses=error_responses(errors.SCAN_ITEM_NOT_FOUND),
)
async def remove_scan_session_item(
    thing_id: UUID,
    workspace: OperationContext = Depends(member_context),
    db: AsyncSession = Depends(get_db),
):
    """Takes one Thing out; the last one out ends the session."""

    return await scan_session.remove(
        thing_id=thing_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.post("/scan-session/items:remove", response_model=ScanSessionOut)
async def remove_scan_session_items(
    payload: ScanSessionRemoveIn,
    workspace: OperationContext = Depends(member_context),
    db: AsyncSession = Depends(get_db),
):
    """Takes out the Things an action on the selection was done to; what was
    scanned meanwhile stays. Nothing left in it ends the session."""

    return await scan_session.remove_many(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.delete("/scan-session", status_code=204, response_class=Response)
async def clear_scan_session(
    workspace: OperationContext = Depends(member_context),
    db: AsyncSession = Depends(get_db),
):
    """Clear: ends the session, on every device."""

    await scan_session.clear(workspace=workspace, db=db, uow_factory=mutation_uow_factory(db))
    return Response(status_code=204)
