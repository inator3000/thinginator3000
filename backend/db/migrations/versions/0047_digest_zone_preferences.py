"""the maintenance digest's time is on the account's Preferences zone

Revision ID: 0047_digest_zone_preferences
Revises: 0046_label_templates
Create Date: 2026-11-26 23:00:00.000000

Settings → Notifications → Maintenance no longer has a Time zone of its own:
the day's notices come at their time on the account's Preferences zone
(``user_preferences.time_zone``, else the zone its browser reported, else
Kyiv). ``maintenance_digest_settings.time_zone`` is read by nothing else and
is dropped; each row keeps whether the digest is on and its time. A zone set
there is not carried over (the app is 0.1.0): Preferences is the one place.

The downgrade adds the column back on Kyiv, its old default, for every row.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0047_digest_zone_preferences"
down_revision: Union[str, Sequence[str], None] = "0046_label_templates"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("maintenance_digest_settings", "time_zone")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "maintenance_digest_settings",
        sa.Column("time_zone", sa.String(length=64), server_default="Europe/Kyiv", nullable=False),
    )
