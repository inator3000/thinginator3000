"""maintenance digest: Web Push subscriptions and the daily digest

Revision ID: 0029_maintenance_digest
Revises: 0028_maintenance_series
Create Date: 2026-11-17 05:32:03.184340

Three new tables, no row written:

- ``push_subscriptions``: a browser's Web Push subscription (backend-kit's
  ``UUIDv7PushSubscriptionMixin``), gone with its account.
- ``maintenance_digest_settings``: an account's daily digest (off by default,
  09:00, Europe/Kyiv until the browser names its zone); only an account that
  turns it on has a row.
- ``maintenance_notice_state``: the day an account last got a workspace's
  digest, claimed before sending so it goes once a day.

The downgrade drops them: subscriptions are made again by the browser, and
the digest is off until turned on again.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0029_maintenance_digest"
down_revision: Union[str, Sequence[str], None] = "0028_maintenance_series"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "maintenance_digest_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("send_at", sa.Time(), server_default=sa.text("'09:00:00'"), nullable=False),
        sa.Column(
            "time_zone",
            sa.String(length=64),
            server_default=sa.text("'Europe/Kyiv'"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_table(
        "push_subscriptions",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("endpoint_sha256", sa.String(length=64), nullable=False),
        sa.Column("p256dh", sa.String(length=128), nullable=False),
        sa.Column("auth", sa.String(length=64), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_push_subscriptions_endpoint_sha256"),
        "push_subscriptions",
        ["endpoint_sha256"],
        unique=True,
    )
    op.create_index(
        op.f("ix_push_subscriptions_user_id"), "push_subscriptions", ["user_id"], unique=False
    )
    op.create_table(
        "maintenance_notice_state",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("last_sent_on", sa.Date(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "workspace_id"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("maintenance_notice_state")
    op.drop_index(op.f("ix_push_subscriptions_user_id"), table_name="push_subscriptions")
    op.drop_index(op.f("ix_push_subscriptions_endpoint_sha256"), table_name="push_subscriptions")
    op.drop_table("push_subscriptions")
    op.drop_table("maintenance_digest_settings")
