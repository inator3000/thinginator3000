"""Routes of slots: putting a Thing in one, a Thing's own limits for one, and what could fill it."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query
from inator_backend_kit.context import OperationContext
from inator_backend_kit.http_error_responses import application_error_responses
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import slot_queries, slots
from app.contracts.things import SlotCandidatesOut, SlotOverrideIn, ThingOut, ThingSlotIn
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import APPLICATION_ERROR_CATALOG

router = APIRouter(tags=["things"])


def _errors(*codes: str) -> dict:
    return application_error_responses(APPLICATION_ERROR_CATALOG, *codes)


@router.put(
    "/things/{thing_id}/slot",
    response_model=ThingOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_FULL),
)
async def set_slot(
    thing_id: UUID,
    payload: ThingSlotIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Put the Thing in one of its parent's slots, or (``null``) just inside it."""

    return await slots.set_slot(
        thing_id=thing_id,
        slot_field_id=payload.slot_field_id,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.put(
    "/things/{thing_id}/slots/{field_id}",
    response_model=ThingOut,
    responses=_errors(
        errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_MAX_BELOW_COUNT
    ),
)
async def set_slot_override(
    thing_id: UUID,
    field_id: UUID,
    payload: SlotOverrideIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """This Thing's own min/max for one of its slots (the class's stay as they are)."""

    return await slots.set_override(
        thing_id=thing_id,
        field_id=field_id,
        payload=payload,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.delete(
    "/things/{thing_id}/slots/{field_id}",
    response_model=ThingOut,
    responses=_errors(
        errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS, errors.SLOT_MAX_BELOW_COUNT
    ),
)
async def clear_slot_override(
    thing_id: UUID,
    field_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Back to the class's min/max."""

    return await slots.set_override(
        thing_id=thing_id,
        field_id=field_id,
        payload=None,
        workspace=workspace,
        db=db,
        uow_factory=mutation_uow_factory(db),
    )


@router.get(
    "/things/{thing_id}/slots/{field_id}/candidates",
    response_model=SlotCandidatesOut,
    responses=_errors(errors.THING_NOT_FOUND, errors.SLOT_NOT_IN_CLASS),
)
async def slot_candidates(
    thing_id: UUID,
    field_id: UUID,
    q: str | None = Query(default=None, max_length=200),
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    """Things that could fill the slot, the accepted class first (50 of each group)."""

    return await slot_queries.candidates(
        thing_id=thing_id, field_id=field_id, q=q, workspace=workspace, db=db
    )
