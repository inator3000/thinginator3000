"""The signed-in account's daily maintenance digest (Settings → Account)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.maintenance import digest
from app.contracts.maintenance import MaintenanceDigestIn, MaintenanceDigestOut
from app.infrastructure import push
from app.transport.dependencies import get_current_user, get_db
from db.models import User

router = APIRouter(tags=["maintenance"])


@router.get("/account/maintenance-digest", response_model=MaintenanceDigestOut)
async def get_maintenance_digest(
    user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)
):
    return await digest.get_setting(db, user.id) | {"push_available": push.vapid() is not None}


@router.put("/account/maintenance-digest", response_model=MaintenanceDigestOut)
async def put_maintenance_digest(
    payload: MaintenanceDigestIn,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    saved = await digest.put_setting(
        db, user.id, enabled=payload.enabled, send_at=payload.send_at, time_zone=payload.time_zone
    )
    return saved | {"push_available": push.vapid() is not None}
