"""This server's notifications, wired by backend-kit from what is configured:
Thinginator's events on its tables, the inbox always, Web Push always (the
installation's VAPID key, ``web-push-vapid.key`` beside the keyring, created
by the entrypoint), and ntfy always, to each account's own topic once it sets
one (Settings → Notifications).

ntfy topic URLs reach public addresses only unless the operator opens a LAN
for a self-hosted ntfy (backend-kit's ``ntfy_sender_from_env``):

- ``NTFY_ALLOWED_NETWORKS``: CIDRs accepted besides public addresses; plain
  http is allowed only to an IP address in them. Loopback only when listed
  (``127.0.0.0/8``, ``::1``); cloud metadata endpoints never.
- ``NTFY_BLOCKED_NETWORKS``: refused whatever else says.

The day's maintenance notices come through backend-kit's daily notices
(``maintenance.digest.DAILY``), whose look is one of ``periodic_jobs()``.

A message's link opens the app at ``BROWSER_SESSION_PUBLIC_ORIGIN``. The
senders are built once, when ``transport/http`` is imported (the routers take
them), so a bad entry stops the start with a message naming the variable."""

from __future__ import annotations

from functools import lru_cache

from inator_backend_kit.notifications import (
    InstallationNotifications,
    NotificationTables,
    Notifier,
    NtfySender,
    notifications_for_installation,
    ntfy_sender_from_env,
)
from inator_backend_kit.push import InstallationPush, push_for_installation

from app import config
from app.application.maintenance.digest import DAILY
from app.application.maintenance.notices import EVENTS
from db.models import (
    Notification,
    NotificationDelivery,
    NotificationPreference,
    NotificationSettings,
    PushSubscription,
    UserPreferences,
)
from db.session import get_session

TABLES = NotificationTables(
    Notification, NotificationDelivery, NotificationPreference, NotificationSettings
)


@lru_cache
def push() -> InstallationPush:
    return push_for_installation(get_session(), PushSubscription)


@lru_cache
def ntfy_sender() -> NtfySender:
    return ntfy_sender_from_env()


@lru_cache
def installation() -> InstallationNotifications:
    return notifications_for_installation(
        EVENTS,
        TABLES,
        get_session(),
        # A public demo delivers to the inbox only: nothing leaves the server.
        push=None if config.THING_DEMO else push(),
        ntfy=False if config.THING_DEMO else ntfy_sender(),
        # The dates a notice names, in each recipient's format and zone.
        preferences_model=UserPreferences,
        # The day's maintenance notices (the kit's daily-notices job).
        daily=DAILY,
    )


def notifier() -> Notifier:
    return installation().notifier
