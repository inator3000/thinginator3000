"""ntfy for this server: on when ``NTFY_URL`` and ``NTFY_TOPIC_SECRET`` are
set (``NTFY_TOKEN`` for a server with access control), else off: no ntfy
column in Settings → Notifications. Each account's topic is derived from the
secret; a message's link opens the app at ``BROWSER_SESSION_PUBLIC_ORIGIN``."""

from __future__ import annotations

import os
from functools import lru_cache

from inator_backend_kit.notifications import NtfyConfig, NtfySender, ntfy_config_from_env

TOPIC_PREFIX = "thinginator"


@lru_cache
def config() -> NtfyConfig | None:
    return ntfy_config_from_env(
        topic_prefix=TOPIC_PREFIX,
        public_origin=os.environ.get("BROWSER_SESSION_PUBLIC_ORIGIN") or None,
    )


@lru_cache
def sender() -> NtfySender | None:
    settings = config()
    return NtfySender(settings) if settings else None
