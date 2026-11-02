"""The dashboard's route."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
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
    today: Annotated[
        date | None,
        Query(
            description=(
                "The reader's calendar day: what is overdue and how many days are left "
                "count from it. A day further than one from the server's UTC day reads as "
                "the nearest such day; without it, the UTC day."
            )
        ),
    ] = None,
):
    return await queries.dashboard(workspace=workspace, db=db, today=today)
