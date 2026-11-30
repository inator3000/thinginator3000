"""A Thing's purchases: each time it was bought, how many and what they cost."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit.context import OperationContext
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from app.application.things import purchases
from app.contracts.purchases import (
    PurchaseDeletedOut,
    PurchaseIn,
    PurchaseListOut,
    PurchasePatch,
    PurchaseSavedOut,
)
from app.transport.dependencies import get_db, get_thing_context, mutation_uow_factory
from app.transport.http_errors import error_responses

router = APIRouter(tags=["purchases"])


@router.get(
    "/things/{thing_id}/purchases",
    response_model=PurchaseListOut,
    responses=error_responses(errors.THING_NOT_FOUND),
)
async def list_purchases(
    thing_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await purchases.list_purchases(thing_id, workspace, db)


@router.post(
    "/things/{thing_id}/purchases",
    response_model=PurchaseSavedOut,
    status_code=201,
    responses=error_responses(
        errors.THING_NOT_FOUND,
        errors.PURCHASE_LIMIT,
        errors.PURCHASE_STOCK_FULL,
        errors.PURCHASE_RECEIPT_NOT_FOUND,
    ),
)
async def add_purchase(
    thing_id: UUID,
    payload: PurchaseIn,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await purchases.add_purchase(thing_id, payload, workspace, db, mutation_uow_factory(db))


@router.patch(
    "/things/{thing_id}/purchases/{purchase_id}",
    response_model=PurchaseSavedOut,
    responses=error_responses(
        errors.THING_NOT_FOUND, errors.PURCHASE_NOT_FOUND, errors.PURCHASE_RECEIPT_NOT_FOUND
    ),
)
async def update_purchase(
    thing_id: UUID,
    purchase_id: UUID,
    payload: PurchasePatch,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await purchases.update_purchase(
        thing_id, purchase_id, payload, workspace, db, mutation_uow_factory(db)
    )


@router.delete(
    "/things/{thing_id}/purchases/{purchase_id}",
    response_model=PurchaseDeletedOut,
    responses=error_responses(errors.THING_NOT_FOUND, errors.PURCHASE_NOT_FOUND),
)
async def delete_purchase(
    thing_id: UUID,
    purchase_id: UUID,
    workspace: OperationContext = Depends(get_thing_context),
    db: AsyncSession = Depends(get_db),
):
    return await purchases.remove_purchase(
        thing_id, purchase_id, workspace, db, mutation_uow_factory(db)
    )
