"""Web Push for this server: on when its VAPID keys are set
(``WEB_PUSH_VAPID_PRIVATE_KEY``, ``WEB_PUSH_VAPID_SUBJECT``), else off: no
push routes and no digest."""

from __future__ import annotations

from functools import lru_cache

from inator_backend_kit.push import (
    PushSender,
    SqlAlchemyPushSubscriptionStore,
    VapidConfig,
    vapid_config_from_env,
)

from db.models import PushSubscription
from db.session import get_session


@lru_cache
def vapid() -> VapidConfig | None:
    return vapid_config_from_env()


@lru_cache
def store() -> SqlAlchemyPushSubscriptionStore:
    return SqlAlchemyPushSubscriptionStore(get_session(), PushSubscription)


@lru_cache
def sender() -> PushSender | None:
    config = vapid()
    return PushSender(config, store()) if config else None
