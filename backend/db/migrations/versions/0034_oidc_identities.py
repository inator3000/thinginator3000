"""single sign-on: linked identities

Revision ID: 0034_oidc_identities
Revises: 0033_dashboard_card_icons
Create Date: 2026-11-22 18:00:00.000000

One new table; nothing is written to existing rows, and the configuration
lives in the environment (OIDC_*), not in the database.

``oidc_identities``: which OpenID Connect account (``issuer`` + ``subject``)
signs which user in. Unique on (issuer, subject): one provider account belongs
to one user; unique on (user_id, issuer): a user links at most one account
per provider. ``email`` is the provider's last address, for the account page
only. Rows go with their user (ON DELETE CASCADE).

The downgrade drops the table: no identity signs anyone in any more. An
account made by single sign-on, or whose owner removed their password, has
an empty password hash and needs an admin's reset code.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0034_oidc_identities"
down_revision: Union[str, Sequence[str], None] = "0033_dashboard_card_icons"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "oidc_identities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("issuer", sa.String(512), nullable=False),
        sa.Column("subject", sa.String(255), nullable=False),
        sa.Column("email", sa.String(320), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("issuer", "subject", name="uq_oidc_identities_issuer_subject"),
        sa.UniqueConstraint("user_id", "issuer", name="uq_oidc_identities_user_issuer"),
    )
    op.create_index("ix_oidc_identities_user_id", "oidc_identities", ["user_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_oidc_identities_user_id", table_name="oidc_identities")
    op.drop_table("oidc_identities")
