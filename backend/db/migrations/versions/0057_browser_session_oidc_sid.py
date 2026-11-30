"""the provider's session per browser session (back-channel logout)

Revision ID: 0057_browser_session_oidc_sid
Revises: 0056_date_choice_boolean_fields
Create Date: 2026-11-30 15:30:00

``browser_sessions.oidc_sid`` (backend-kit 2.25 ``BrowserSessionOidcMixin``),
nullable and indexed: the provider's session (the ID token's ``sid``) a single
sign-on started. A back-channel logout naming it ends exactly those sessions.
Sessions from before have none; a logout naming their account still ends them.

Additive, nothing written: everyone keeps signing in. The downgrade drops it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057_browser_session_oidc_sid"
down_revision: str | Sequence[str] | None = "0056_date_choice_boolean_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("browser_sessions", sa.Column("oidc_sid", sa.String(255), nullable=True))
    op.create_index("ix_browser_sessions_oidc_sid", "browser_sessions", ["oidc_sid"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_browser_sessions_oidc_sid", table_name="browser_sessions")
    op.drop_column("browser_sessions", "oidc_sid")
