"""browser session sign-in: how each session signed in

Revision ID: 0050_browser_session_sign_in
Revises: 0049_browser_session_client
Create Date: 2026-11-27 09:00:00

Two nullable columns on ``browser_sessions`` (backend-kit 2.11
``BrowserSessionSignInMixin``), nothing written:

- ``auth_method``: ``password`` or ``sso``, recorded when the session signs
  in and kept by every refresh; Settings → Security → Sessions shows it as a
  chip by the device.
- ``auth_provider``: for single sign-on, the provider's name as its login
  button shows it (``OIDC_BUTTON_LABEL``), at most 64 characters.

A session signed in before this upgrade has neither and shows no chip for
as long as it lasts (a refresh does not fill them in). Additive: every
session stays signed in. The downgrade drops both columns; the sessions stay
signed in, the list loses the chip.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0050_browser_session_sign_in"
down_revision: Union[str, Sequence[str], None] = "0049_browser_session_client"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("browser_sessions", sa.Column("auth_method", sa.String(16), nullable=True))
    op.add_column("browser_sessions", sa.Column("auth_provider", sa.String(64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("browser_sessions", "auth_provider")
    op.drop_column("browser_sessions", "auth_method")
