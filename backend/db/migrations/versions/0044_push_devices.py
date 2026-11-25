"""push subscriptions as devices: a name, when last sent to, a removal

Revision ID: 0044_push_devices
Revises: 0043_scan_sessions
Create Date: 2026-11-25 14:00:00

backend-kit 2.9.0's device list (Settings → Notifications → Devices). Three
nullable columns on ``push_subscriptions``, nothing written:

- ``name``: what the browser called itself when it subscribed ("Chrome ·
  Android") or the user's name for it. ``NULL`` (every existing device) until
  its page next re-sends the subscription.
- ``last_sent_at``: when the push service last took a notification for it.
- ``removed_at``: removed from the list on another device; such a row keeps
  only the endpoint's digest, so the device's page does not subscribe it again.

Additive and idempotent: a column that exists already (a rerun after a partial
upgrade) is left as it is. The downgrade drops them: names and the removals
are lost, every subscription stays.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0044_push_devices"
down_revision: Union[str, Sequence[str], None] = "0043_scan_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLUMNS = (
    ("name", lambda: sa.String(length=64)),
    ("last_sent_at", lambda: sa.DateTime(timezone=True)),
    ("removed_at", lambda: sa.DateTime(timezone=True)),
)


def _columns() -> set[str]:
    return {item["name"] for item in sa.inspect(op.get_bind()).get_columns("push_subscriptions")}


def upgrade() -> None:
    """Upgrade schema."""
    present = _columns()
    for name, kind in COLUMNS:
        if name not in present:
            op.add_column("push_subscriptions", sa.Column(name, kind(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    present = _columns()
    for name, _kind in reversed(COLUMNS):
        if name in present:
            op.drop_column("push_subscriptions", name)
