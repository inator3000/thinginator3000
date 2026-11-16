"""list shares: a list's public link

Revision ID: 0025_list_shares
Revises: 0024_dashboard_cards
Create Date: 2026-11-16 18:45:00.000000

``list_shares`` is new and empty: no list is shared until someone turns its
link on. One row per list (its primary key); a new link overwrites the row,
turning it off deletes it, and it goes with its list or workspace. The token
itself is never stored, only its nonce and its sha256 (``token_hash``).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025_list_shares"
down_revision: Union[str, Sequence[str], None] = "0024_dashboard_cards"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "list_shares",
        sa.Column("list_id", sa.Uuid(), nullable=False),
        sa.Column("nonce", sa.String(length=43), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["list_id", "workspace_id"],
            ["lists.id", "lists.workspace_id"],
            name="fk_list_shares_list_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("list_id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(
        op.f("ix_list_shares_workspace_id"), "list_shares", ["workspace_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_list_shares_workspace_id"), table_name="list_shares")
    op.drop_table("list_shares")
