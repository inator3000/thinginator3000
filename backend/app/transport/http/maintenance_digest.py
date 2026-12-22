"""The signed-in account's daily maintenance digest (Settings → Account).
It covers every workspace of the account, so it takes a signed-in session,
never an API token, which is minted for one workspace."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.maintenance import digest
from app.contracts.maintenance import MaintenanceDigestIn, MaintenanceDigestOut
from app.transport.dependencies import (
    get_db,
    get_jwt_user,
    get_push_available,
    mutation_uow_factory,
)
from db.models import User

router = APIRouter(tags=["maintenance"])


@router.get("/account/maintenance-digest", response_model=MaintenanceDigestOut)
async def get_maintenance_digest(
    user: User = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
    push_available: bool = Depends(get_push_available),
):
    return await digest.get_setting(db, user.id, push_available=push_available)


@router.put("/account/maintenance-digest", response_model=MaintenanceDigestOut)
async def put_maintenance_digest(
    payload: MaintenanceDigestIn,
    user: User = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
    push_available: bool = Depends(get_push_available),
):
    return await digest.put_setting(
        payload, user.id, db, mutation_uow_factory(db), push_available=push_available
    )
