"""backend-kit's notification routes: the bell's inbox, its unread count,
read state, and Settings → Notifications' choices per event and channel.

They are the whole account's, so they take a signed-in session
(``get_jwt_user``), never an API token, which is minted for one workspace."""

from __future__ import annotations

from fastapi import APIRouter
from inator_backend_kit.notifications import (
    NotificationsRouterConfig,
    create_notifications_router,
)

from app.infrastructure import notifications, ntfy
from app.transport.dependencies import get_db, get_jwt_user

router = APIRouter()
router.include_router(
    create_notifications_router(
        NotificationsRouterConfig(
            notifier=notifications.notifier(),
            get_db=get_db,
            get_current_user=get_jwt_user,
            ntfy=ntfy.sender(),
        )
    )
)
