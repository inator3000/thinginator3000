"""browser session client: the browser a session was last used from

Revision ID: 0048_browser_session_client
Revises: 0047_digest_zone_preferences
Create Date: 2026-11-26 23:50:00

Two nullable columns on ``browser_sessions`` (backend-kit
``BrowserSessionClientMixin``), nothing written:

- ``user_agent``: the User-Agent of the session's last sign-in or refresh, at
  most 512 characters; Settings → Security → Sessions reads the browser,
  system and device from it.
- ``ip_address``: the client address of that request (uvicorn's resolved peer
  behind the trusted proxy), at most 64 characters.

A session signed in before this upgrade has neither and shows "Unknown
device" until its next refresh (within ten minutes of use). Additive: every
session stays signed in. The downgrade drops both columns; the sessions stay
signed in, the list loses their device and address.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0048_browser_session_client"
down_revision: Union[str, Sequence[str], None] = "0047_digest_zone_preferences"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("browser_sessions", sa.Column("user_agent", sa.String(512), nullable=True))
    op.add_column("browser_sessions", sa.Column("ip_address", sa.String(64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("browser_sessions", "ip_address")
    op.drop_column("browser_sessions", "user_agent")
