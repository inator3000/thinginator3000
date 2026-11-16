"""dashboard cards: a workspace's own dashboard layout and cards from lists

Revision ID: 0024_dashboard_cards
Revises: 0023_workspace_default_search
Create Date: 2026-11-16 03:30:00.000000

``dashboard_cards`` is new and empty. A workspace without rows sees today's
dashboard: every built-in card, in the built-in order. Its built-in rows are
written the first time someone saves a layout; a list card is a row from the
start and goes with its list. ``position`` is not unique: a layout save
rewrites every position of the workspace in one transaction.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024_dashboard_cards"
down_revision: Union[str, Sequence[str], None] = "0023_workspace_default_search"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "dashboard_cards",
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column("builtin_key", sa.String(length=24), nullable=True),
        sa.Column("list_id", sa.Uuid(), nullable=True),
        sa.Column("aggregate", sa.String(length=8), nullable=True),
        sa.Column("field", sa.String(length=401), nullable=True),
        sa.Column("top_n", sa.SmallInteger(), nullable=True),
        sa.Column("title", sa.String(length=80), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("hidden", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("kind IN ('builtin', 'list')", name="ck_dashboard_cards_kind"),
        sa.CheckConstraint(
            "builtin_key IS NULL OR builtin_key IN ('counts', 'recently_added', 'places', 'paid',"
            " 'warranties_ending', 'maintenance_due', 'needs_attention', 'classes')",
            name="ck_dashboard_cards_builtin_key",
        ),
        sa.CheckConstraint(
            "(kind = 'builtin' AND builtin_key IS NOT NULL AND list_id IS NULL"
            " AND aggregate IS NULL AND field IS NULL AND top_n IS NULL AND title IS NULL)"
            " OR (kind = 'list' AND builtin_key IS NULL AND list_id IS NOT NULL"
            " AND aggregate IS NOT NULL)",
            name="ck_dashboard_cards_shape",
        ),
        sa.CheckConstraint(
            "aggregate IS NULL OR aggregate IN ('count', 'sum', 'avg', 'top')",
            name="ck_dashboard_cards_aggregate",
        ),
        sa.CheckConstraint(
            "(aggregate = 'count') = (field IS NULL) OR kind = 'builtin'",
            name="ck_dashboard_cards_field",
        ),
        sa.CheckConstraint(
            "(aggregate = 'top') = (top_n IS NOT NULL) OR kind = 'builtin'",
            name="ck_dashboard_cards_top_n",
        ),
        sa.CheckConstraint(
            "top_n IS NULL OR top_n BETWEEN 1 AND 20", name="ck_dashboard_cards_top_n_range"
        ),
        sa.ForeignKeyConstraint(
            ["list_id", "workspace_id"],
            ["lists.id", "lists.workspace_id"],
            name="fk_dashboard_cards_list_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_dashboard_cards_workspace_id"), "dashboard_cards", ["workspace_id"], unique=False
    )
    op.create_index(
        "uq_dashboard_cards_workspace_builtin",
        "dashboard_cards",
        ["workspace_id", "builtin_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NOT NULL"),
        sqlite_where=sa.text("builtin_key IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_dashboard_cards_workspace_builtin", table_name="dashboard_cards")
    op.drop_index(op.f("ix_dashboard_cards_workspace_id"), table_name="dashboard_cards")
    op.drop_table("dashboard_cards")
