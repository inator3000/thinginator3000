"""backend-kit's Web Push routes (subscribe, unsubscribe, a test message): the
daily maintenance digest's channel. Mounted only on a server with VAPID keys."""

from __future__ import annotations

from fastapi import APIRouter
from inator_backend_kit.push import PushRouterConfig, create_push_router

from app.infrastructure import push
from app.transport.dependencies import get_current_user

router = APIRouter()
_vapid = push.vapid()
if _vapid is not None:
    router.include_router(
        create_push_router(
            PushRouterConfig(
                vapid=_vapid,
                store=push.store(),
                get_current_user=get_current_user,
                sender=push.sender(),
                test_title="Notifications are on",
                test_body="Thinginator will tell this device what maintenance is due.",
            )
        )
    )
