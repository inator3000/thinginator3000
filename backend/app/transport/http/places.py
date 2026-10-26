"""Routes of the Places view: the top-level places and the whole place tree."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import queries
from app.contracts.things import PlacesOut, PlaceTreeOut
from app.transport.dependencies import get_db, get_thing_context

router = APIRouter(tags=["things"])


@router.get("/places", response_model=PlacesOut)
async def top_level_places(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.top_level_places(workspace=workspace, db=db)


@router.get("/places/tree", response_model=PlaceTreeOut)
async def place_tree(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await queries.place_tree(workspace=workspace, db=db)
