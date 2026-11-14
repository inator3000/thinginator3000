"""saved views: named searches, filters, view and sort of a workspace's Things

Revision ID: 0020_saved_views
Revises: 0019_admin_invites
Create Date: 2026-11-14 02:30:00.000000

One new table, ``saved_views``; no existing table or row changes.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0020_saved_views"
down_revision: Union[str, Sequence[str], None] = "0019_admin_invites"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "saved_views",
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("name_key", sa.String(length=240), nullable=False),
        sa.Column("q", sa.Text(), server_default="", nullable=False),
        sa.Column("status", sa.String(length=16), nullable=True),
        sa.Column("place_id", sa.Uuid(), nullable=True),
        sa.Column("tag", sa.String(length=64), nullable=True),
        sa.Column("view", sa.String(length=8), server_default="rows", nullable=False),
        sa.Column(
            "columns",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
        sa.Column("sort", sa.String(length=16), server_default="name", nullable=False),
        sa.Column("sort_field", sa.String(length=401), nullable=True),
        sa.Column("direction", sa.String(length=4), nullable=True),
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
        sa.CheckConstraint("view IN ('rows', 'cards', 'table')", name="ck_saved_views_view"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_saved_views_workspace_id"), "saved_views", ["workspace_id"], unique=False
    )
    op.create_index(
        "uq_saved_views_workspace_name_key",
        "saved_views",
        ["workspace_id", "name_key"],
        unique=True,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_saved_views_workspace_name_key", table_name="saved_views")
    op.drop_index(op.f("ix_saved_views_workspace_id"), table_name="saved_views")
    op.drop_table("saved_views")
