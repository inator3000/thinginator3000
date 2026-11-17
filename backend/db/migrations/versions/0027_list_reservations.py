"""list reservations: visitors of a static list's public link reserve its wanted Things

Revision ID: 0027_list_reservations
Revises: 0026_list_description
Create Date: 2026-11-17 02:30:00.000000

Additive only. ``lists.reservations`` is new with the server default
``off``: every existing list keeps taking no reservations until someone
turns them on, and no row is rewritten. ``uq_list_items_id_workspace`` is
what the new table's composite foreign key points at; the primary key makes
it unique already. ``list_reservations`` is new and empty.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027_list_reservations"
down_revision: Union[str, Sequence[str], None] = "0026_list_description"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "lists",
        sa.Column("reservations", sa.String(length=8), server_default="off", nullable=False),
    )
    op.create_check_constraint(
        "ck_lists_reservations", "lists", "reservations IN ('off', 'shown', 'surprise')"
    )
    op.create_check_constraint(
        "ck_lists_reservations_static", "lists", "kind = 'static' OR reservations = 'off'"
    )
    op.create_unique_constraint("uq_list_items_id_workspace", "list_items", ["id", "workspace_id"])
    op.create_table(
        "list_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("list_item_id", sa.Uuid(), nullable=False),
        sa.Column("holder_hash", sa.String(length=64), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=True),
        sa.Column("count", sa.Integer(), server_default="1", nullable=False),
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
        sa.CheckConstraint("count >= 1", name="ck_list_reservations_count"),
        sa.CheckConstraint(
            "name IS NULL OR length(name) BETWEEN 1 AND 40", name="ck_list_reservations_name"
        ),
        sa.ForeignKeyConstraint(
            ["list_item_id", "workspace_id"],
            ["list_items.id", "list_items.workspace_id"],
            name="fk_list_reservations_item_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("list_item_id", "holder_hash", name="uq_list_reservations_item_holder"),
    )
    op.create_index(
        op.f("ix_list_reservations_workspace_id"),
        "list_reservations",
        ["workspace_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_list_reservations_workspace_id"), table_name="list_reservations")
    op.drop_table("list_reservations")
    op.drop_constraint("uq_list_items_id_workspace", "list_items", type_="unique")
    op.drop_constraint("ck_lists_reservations_static", "lists", type_="check")
    op.drop_constraint("ck_lists_reservations", "lists", type_="check")
    op.drop_column("lists", "reservations")
