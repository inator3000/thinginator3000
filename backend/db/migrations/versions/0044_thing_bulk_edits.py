"""thing bulk edits: Edit N things, kept for its undo

Revision ID: 0044_thing_bulk_edits
Revises: 0043_scan_sessions
Create Date: 2026-11-26 01:00:00

New table, nothing written:

- ``thing_bulk_edits``: an Edit N things applied, with what each Thing it
  changed held before and after it (``things``, JSON), so its undo can put
  them back; goes with the workspace.

Additive and idempotent: a table or index that exists already (a rerun after
a partial upgrade) is left as it is. The downgrade drops it: the edits made
before can no longer be undone, nothing else is lost.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0044_thing_bulk_edits"
down_revision: Union[str, Sequence[str], None] = "0043_scan_sessions"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspect():
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    """Upgrade schema."""
    if "thing_bulk_edits" not in set(_inspect().get_table_names()):
        op.create_table(
            "thing_bulk_edits",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("count", sa.Integer(), nullable=False),
            sa.Column(
                "things",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=False,
            ),
            sa.Column("undone_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.Column("created_by_id", sa.Uuid(), nullable=True),
            sa.Column("updated_by_id", sa.Uuid(), nullable=True),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    indexes = {item["name"] for item in _inspect().get_indexes("thing_bulk_edits")}
    if "ix_thing_bulk_edits_workspace_id" not in indexes:
        op.create_index(
            op.f("ix_thing_bulk_edits_workspace_id"), "thing_bulk_edits", ["workspace_id"]
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_thing_bulk_edits_workspace_id"), table_name="thing_bulk_edits")
    op.drop_table("thing_bulk_edits")
