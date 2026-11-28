"""Notifications: withdrawn_at (backend-kit 2.13.0 Notifier.withdraw).

backend-kit 2.13.0's NotificationMixin maps a nullable ``withdrawn_at``: the
time the application took the notification back (an alarm that cleared).
Existing rows stay NULL: nothing was withdrawn before.

Revision ID: 0051_notification_withdrawn
Revises: 0050_browser_session_sign_in
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0051_notification_withdrawn"
down_revision: Union[str, Sequence[str], None] = "0050_browser_session_sign_in"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "notifications", sa.Column("withdrawn_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("notifications", "withdrawn_at")
