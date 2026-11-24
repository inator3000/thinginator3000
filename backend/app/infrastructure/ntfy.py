"""ntfy for this server: always on. Each account sets its own topic URL (and
an access token for a server with access control) in Settings →
Notifications; an account without one gets no ntfy. A message's link opens
the app at ``BROWSER_SESSION_PUBLIC_ORIGIN``.

Topic URLs reach public addresses only unless the operator opens a LAN for a
self-hosted ntfy (backend-kit's ``ntfy_policy_from_env``):

- ``NTFY_ALLOWED_NETWORKS``: CIDRs accepted besides public addresses; plain
  http is allowed only to an IP address in them. Loopback only when listed
  (``127.0.0.0/8``, ``::1``); cloud metadata endpoints never.
- ``NTFY_BLOCKED_NETWORKS``: refused whatever else says.

The sender is built once, when ``transport/http/notifications.py`` is
imported (its router config takes ``sender()``); the lifespan and the delivery
worker get the cached one. A bad entry therefore stops the start with a
message naming the variable."""

from __future__ import annotations

import os
from functools import lru_cache

from inator_backend_kit.notifications import NtfySender, ntfy_policy_from_env


@lru_cache
def sender() -> NtfySender:
    return NtfySender(
        ntfy_policy_from_env(),
        public_origin=os.environ.get("BROWSER_SESSION_PUBLIC_ORIGIN") or None,
    )
