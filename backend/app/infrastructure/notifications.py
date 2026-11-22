"""This server's notifications: Thinginator's events on its tables, and the
channels it delivers (the inbox always; Web Push when its
VAPID keys are set)."""

from __future__ import annotations

from functools import lru_cache

from inator_backend_kit.notifications import (
    Channel,
    DeliveryWorker,
    NotificationTables,
    Notifier,
)

from app.application.maintenance.notices import EVENTS
from app.infrastructure import push
from db.models import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationSettings,
)
from db.session import get_session

TABLES = NotificationTables(
    Notification, NotificationDelivery, NotificationPreference, NotificationSettings
)


@lru_cache
def notifier() -> Notifier:
    channels = (Channel.INBOX, Channel.PUSH) if push.vapid() is not None else (Channel.INBOX,)
    return Notifier(EVENTS, TABLES, available=channels)


@lru_cache
def delivery_worker() -> DeliveryWorker:
    return DeliveryWorker(notifier(), get_session(), push.sender())
