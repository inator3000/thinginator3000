"""scan sessions: a member's Scan several, kept on the server

Revision ID: 0043_scan_sessions
Revises: 0042_workspace_avatars
Create Date: 2026-11-25 14:00:00

New tables, nothing written:

- ``scan_sessions``: a member's Scan several in a workspace, one at most,
  with the time of its last change (24 hours after it, it is over) and how
  many Things it took in; goes with the membership.
- ``scan_session_items``: the Things in it, each once, at a position (the
  newest the highest); goes with the session and with the Thing.

Additive and idempotent: a table or index that exists already (a rerun after
a partial upgrade) is left as it is. The downgrade drops both: the Scan
several lists in progress are lost, nothing else.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0043_scan_sessions"
down_revision: Union[str, Sequence[str], None] = "0042_workspace_avatars"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspect():
    return sa.inspect(op.get_bind())


def _tables() -> set[str]:
    return set(_inspect().get_table_names())


def _indexes(table: str) -> set[str]:
    return {item["name"] for item in _inspect().get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    if "scan_sessions" not in _tables():
        op.create_table(
            "scan_sessions",
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("added", sa.Integer(), server_default="0", nullable=False),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["workspace_id", "user_id"],
                ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
                name="fk_scan_sessions_membership",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("workspace_id", "user_id"),
        )
    if "scan_session_items" not in _tables():
        op.create_table(
            "scan_session_items",
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column(
                "added_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["workspace_id", "user_id"],
                ["scan_sessions.workspace_id", "scan_sessions.user_id"],
                name="fk_scan_session_items_session",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["thing_id", "workspace_id"],
                ["things.id", "things.workspace_id"],
                name="fk_scan_session_items_thing_workspace",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("workspace_id", "user_id", "thing_id"),
        )
    if "ix_scan_session_items_workspace_thing" not in _indexes("scan_session_items"):
        op.create_index(
            "ix_scan_session_items_workspace_thing",
            "scan_session_items",
            ["workspace_id", "thing_id"],
        )


def downgrade() -> None:
    """Downgrade schema."""
    tables = _tables()
    if "scan_session_items" in tables:
        op.drop_table("scan_session_items")
    if "scan_sessions" in tables:
        op.drop_table("scan_sessions")
