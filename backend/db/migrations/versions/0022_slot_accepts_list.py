"""slot accepts: an item field's slot accepts a list of classes, not one

Revision ID: 0022_slot_accepts_list
Revises: 0021_lists
Create Date: 2026-11-14 13:00:00.000000

``class_fields.accepts_class_id`` becomes rows of the new
``class_field_accepts`` (a field, a class, its place in the field's list):
a slot that accepted a class accepts a list of that one class. A row goes
with its field and with the accepted class.

The downgrade keeps the first accepted class of each slot; the others are
dropped.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0022_slot_accepts_list"
down_revision: Union[str, Sequence[str], None] = "0021_lists"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "class_field_accepts",
        sa.Column("field_id", sa.Uuid(), nullable=False),
        sa.Column("class_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_class_field_accepts_field_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_class_field_accepts_class_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("field_id", "class_id"),
    )
    op.create_index(
        op.f("ix_class_field_accepts_workspace_id"),
        "class_field_accepts",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_class_field_accepts_workspace_class",
        "class_field_accepts",
        ["workspace_id", "class_id"],
        unique=False,
    )
    op.execute(
        "INSERT INTO class_field_accepts (field_id, class_id, position, workspace_id) "
        "SELECT id, accepts_class_id, 0, workspace_id FROM class_fields "
        "WHERE accepts_class_id IS NOT NULL"
    )
    op.drop_constraint(
        "fk_class_fields_accepts_class_workspace", "class_fields", type_="foreignkey"
    )
    op.drop_column("class_fields", "accepts_class_id")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column("class_fields", sa.Column("accepts_class_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_class_fields_accepts_class_workspace",
        "class_fields",
        "thing_classes",
        ["accepts_class_id", "workspace_id"],
        ["id", "workspace_id"],
    )
    op.execute(
        "UPDATE class_fields SET accepts_class_id = ("
        "SELECT a.class_id FROM class_field_accepts a "
        "WHERE a.field_id = class_fields.id AND a.workspace_id = class_fields.workspace_id "
        "ORDER BY a.position LIMIT 1)"
    )
    op.drop_index("ix_class_field_accepts_workspace_class", table_name="class_field_accepts")
    op.drop_index(op.f("ix_class_field_accepts_workspace_id"), table_name="class_field_accepts")
    op.drop_table("class_field_accepts")
