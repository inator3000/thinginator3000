"""maintenance: a Thing's planned and done maintenance entries

Revision ID: 0013_maintenance
Revises: 0012_import_destination
Create Date: 2026-11-02 20:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0013_maintenance"
down_revision: Union[str, Sequence[str], None] = "0012_import_destination"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "thing_maintenance",
        sa.Column("thing_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("scheduled_on", sa.Date(), nullable=True),
        sa.Column("done_on", sa.Date(), nullable=True),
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
        sa.CheckConstraint("cost IS NULL OR cost >= 0", name="ck_thing_maintenance_cost"),
        sa.CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_thing_maintenance_currency",
        ),
        sa.CheckConstraint(
            "cost IS NULL OR currency IS NOT NULL", name="ck_thing_maintenance_costed_currency"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_maintenance_thing_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_thing_maintenance_workspace_id"),
        "thing_maintenance",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_thing_maintenance_workspace_thing",
        "thing_maintenance",
        ["workspace_id", "thing_id"],
        unique=False,
    )
    op.create_index(
        "ix_thing_maintenance_workspace_planned",
        "thing_maintenance",
        ["workspace_id", "scheduled_on"],
        unique=False,
        postgresql_where=sa.text("done_on IS NULL"),
        sqlite_where=sa.text("done_on IS NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_thing_maintenance_workspace_planned", table_name="thing_maintenance")
    op.drop_index("ix_thing_maintenance_workspace_thing", table_name="thing_maintenance")
    op.drop_index(op.f("ix_thing_maintenance_workspace_id"), table_name="thing_maintenance")
    op.drop_table("thing_maintenance")
