"""backend-kit's Web Push routes (the public key, subscribe, unsubscribe, a
test message): the daily maintenance digest's channel. The key pair is the
installation's (``web-push-vapid.key`` beside the keyring)."""

from __future__ import annotations

from app.infrastructure import notifications
from app.transport.dependencies import get_current_user

router = notifications.push().router(
    get_current_user,
    test_title="Notifications are on",
    test_body="Thinginator will tell this device what maintenance is due.",
)
