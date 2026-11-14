"""lists: saved views become dynamic lists, beside static lists of picked Things

Revision ID: 0021_lists
Revises: 0020_saved_views
Create Date: 2026-11-14 04:00:00.000000

``saved_views`` is renamed ``lists`` (its indexes and constraints with it)
and gains ``kind``: every saved view kept becomes a ``dynamic`` list, the
same search, filters, view, columns and sort under the same name. A
``static`` list has no filters and alone sorts by its own order
(``manual``). Its Things are rows of the new ``list_items``, which go with
the list or with the Thing.

The downgrade drops the static lists and their Things' places in them;
the dynamic ones go back to being saved views.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0021_lists"
down_revision: Union[str, Sequence[str], None] = "0020_saved_views"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# PostgreSQL's own names of the old table's constraints, renamed with it.
_RENAMED_CONSTRAINTS = (
    ("saved_views_pkey", "lists_pkey"),
    ("saved_views_workspace_id_fkey", "lists_workspace_id_fkey"),
    ("saved_views_created_by_id_fkey", "lists_created_by_id_fkey"),
    ("saved_views_updated_by_id_fkey", "lists_updated_by_id_fkey"),
    ("ck_saved_views_view", "ck_lists_view"),
)
_RENAMED_INDEXES = (
    ("ix_saved_views_workspace_id", "ix_lists_workspace_id"),
    ("uq_saved_views_workspace_name_key", "uq_lists_workspace_name_key"),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.rename_table("saved_views", "lists")
    for old, new in _RENAMED_CONSTRAINTS:
        op.execute(f"ALTER TABLE lists RENAME CONSTRAINT {old} TO {new}")
    for old, new in _RENAMED_INDEXES:
        op.execute(f"ALTER INDEX {old} RENAME TO {new}")
    op.add_column(
        "lists",
        sa.Column("kind", sa.String(length=8), server_default="dynamic", nullable=False),
    )
    op.create_check_constraint("ck_lists_kind", "lists", "kind IN ('dynamic', 'static')")
    op.create_check_constraint(
        "ck_lists_static_no_filters",
        "lists",
        "kind = 'dynamic' OR (q = '' AND status IS NULL AND place_id IS NULL AND tag IS NULL)",
    )
    op.create_check_constraint(
        "ck_lists_manual_static", "lists", "kind = 'static' OR sort <> 'manual'"
    )
    op.create_unique_constraint("uq_lists_id_workspace", "lists", ["id", "workspace_id"])

    op.create_table(
        "list_items",
        sa.Column("list_id", sa.Uuid(), nullable=False),
        sa.Column("thing_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("note", sa.String(length=200), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["list_id", "workspace_id"],
            ["lists.id", "lists.workspace_id"],
            name="fk_list_items_list_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_list_items_thing_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("list_id", "thing_id", name="uq_list_items_list_thing"),
    )
    op.create_index(
        op.f("ix_list_items_workspace_id"), "list_items", ["workspace_id"], unique=False
    )
    op.create_index(
        "ix_list_items_list_position", "list_items", ["list_id", "position"], unique=False
    )
    op.create_index(
        "ix_list_items_workspace_thing", "list_items", ["workspace_id", "thing_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_list_items_workspace_thing", table_name="list_items")
    op.drop_index("ix_list_items_list_position", table_name="list_items")
    op.drop_index(op.f("ix_list_items_workspace_id"), table_name="list_items")
    op.drop_table("list_items")
    op.execute("DELETE FROM lists WHERE kind = 'static'")
    op.drop_constraint("uq_lists_id_workspace", "lists", type_="unique")
    op.drop_constraint("ck_lists_manual_static", "lists", type_="check")
    op.drop_constraint("ck_lists_static_no_filters", "lists", type_="check")
    op.drop_constraint("ck_lists_kind", "lists", type_="check")
    op.drop_column("lists", "kind")
    for old, new in reversed(_RENAMED_INDEXES):
        op.execute(f"ALTER INDEX {new} RENAME TO {old}")
    for old, new in reversed(_RENAMED_CONSTRAINTS):
        op.execute(f"ALTER TABLE lists RENAME CONSTRAINT {new} TO {old}")
    op.rename_table("lists", "saved_views")
