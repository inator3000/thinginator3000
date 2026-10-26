"""The dashboard's route."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import queries
from app.contracts.things import DashboardOut
from app.transport.dependencies import get_db, get_thing_context

router = APIRouter(tags=["things"])


@router.get("/dashboard", response_model=DashboardOut)
async def dashboard(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.dashboard(workspace=workspace, db=db)
