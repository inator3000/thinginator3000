"""ntfy for this server: always on, with nothing to configure. Each account
sets its own topic URL (and an access token for a server with access
control) in Settings → Notifications; an account without one gets no ntfy.
Topic URLs reach public addresses only (backend-kit's default policy), and a
message's link opens the app at ``BROWSER_SESSION_PUBLIC_ORIGIN``."""

from __future__ import annotations

import os
from functools import lru_cache

from inator_backend_kit.notifications import NtfySender


@lru_cache
def sender() -> NtfySender:
    return NtfySender(public_origin=os.environ.get("BROWSER_SESSION_PUBLIC_ORIGIN") or None)
