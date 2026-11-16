"""The dashboard's routes: what it shows, and its layout of cards, which
every member reads and owners and editors change."""

from __future__ import annotations

from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.dashboard import cards
from app.application.things import queries
from app.contracts.dashboard import (
    DashboardCardIn,
    DashboardCardOut,
    DashboardCardPatch,
    DashboardCardPreviewOut,
    DashboardCardsOut,
    DashboardLayoutIn,
)
from app.contracts.things import DashboardOut
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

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


@router.get("/dashboard/cards", response_model=DashboardCardsOut)
async def dashboard_cards(
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """The dashboard's cards in the workspace's order, shown and hidden ones:
    the built-in ones (by ``builtin_key``) and those from lists, each with
    its ``result`` computed here. A workspace that never saved a layout has
    every built-in card, in the built-in order."""

    return await cards.list_cards(workspace=workspace, db=db)


_CARD_ERRORS = (
    errors.LIST_NOT_FOUND,
    errors.DASHBOARD_FIELD_INVALID,
)


@router.post(
    "/dashboard/cards/preview",
    response_model=DashboardCardPreviewOut,
    responses=error_responses(*_CARD_ERRORS),
)
async def preview_dashboard_card(
    payload: DashboardCardIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """What a card from a list would show, without adding it."""

    return await cards.preview_card(payload=payload, workspace=workspace, db=db)


@router.post(
    "/dashboard/cards",
    response_model=DashboardCardOut,
    status_code=201,
    responses=error_responses(*_CARD_ERRORS, errors.DASHBOARD_CARD_LIMIT),
)
async def create_dashboard_card(
    payload: DashboardCardIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A card from a list, at the end of the dashboard: its Things counted,
    added up or averaged by a field, or the top of them by it."""

    return await cards.create_card(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.patch(
    "/dashboard/cards/{card_id}",
    response_model=DashboardCardOut,
    responses=error_responses(
        errors.DASHBOARD_CARD_NOT_FOUND,
        errors.DASHBOARD_BUILTIN_CARD,
        errors.DASHBOARD_CARD_SHAPE,
        errors.DASHBOARD_FIELD_INVALID,
    ),
)
async def update_dashboard_card(
    card_id: UUID,
    payload: DashboardCardPatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """A list card's title, aggregate, field or top; it keeps its list."""

    return await cards.update_card(
        card_id=card_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/dashboard/cards/{card_id}",
    status_code=204,
    responses=error_responses(errors.DASHBOARD_CARD_NOT_FOUND, errors.DASHBOARD_BUILTIN_CARD),
)
async def delete_dashboard_card(
    card_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
) -> None:
    """A list card goes; its list stays. A built-in card is hidden instead."""

    await cards.delete_card(
        card_id=card_id, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )


@router.put(
    "/dashboard/layout",
    response_model=DashboardCardsOut,
    responses=error_responses(errors.DASHBOARD_LAYOUT_STALE),
)
async def save_dashboard_layout(
    payload: DashboardLayoutIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Every card of the dashboard in a new order, with those to hide. An
    order of other cards than the dashboard has now (another member added
    or removed one meanwhile) is refused: read the cards again."""

    return await cards.save_layout(
        payload=payload, workspace=workspace, db=db, uow_factory=mutation_uow_factory(db)
    )
