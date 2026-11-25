"""class fields: default values, following fields; a workspace's default classes

Revision ID: 0040_field_defaults_follow
Revises: 0039_builtin_field_order
Create Date: 2026-11-25 08:00:00

New columns and tables, nothing written:

- ``class_fields.default_value``: what a Thing gets in the field when the
  class is applied to it (a built-in class's custom field: when it shows the
  block). ``NULL`` (every existing field): none.
- ``class_fields.follows_field_id`` / ``follows_column``: the source a field
  follows, another field (set to ``NULL`` when that one is deleted: the field
  lives on its own) or a built-in column (``price``). ``NULL`` (every existing
  field): it follows nothing.
- ``thing_field_unfollowed``: the Things on which a following field was
  changed by hand, so its source no longer writes it there; goes with the
  Thing and with the field.
- ``workspace_default_classes``: the classes every new Thing (not a place) of
  the workspace gets, in order; goes with the class and the workspace.

Additive and idempotent: a column, table or index that exists already (a rerun
after a partial upgrade) is left as it is. The downgrade drops them all: the
defaults, what follows what and the workspaces' default classes are lost,
values stay.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040_field_defaults_follow"
down_revision: Union[str, Sequence[str], None] = "0039_builtin_field_order"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspect():
    return sa.inspect(op.get_bind())


def _columns(table: str) -> set[str]:
    return {item["name"] for item in _inspect().get_columns(table)}


def _tables() -> set[str]:
    return set(_inspect().get_table_names())


def _indexes(table: str) -> set[str]:
    return {item["name"] for item in _inspect().get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    fields = _columns("class_fields")
    if "default_value" not in fields:
        op.add_column("class_fields", sa.Column("default_value", sa.Text(), nullable=True))
    if "follows_field_id" not in fields:
        op.add_column("class_fields", sa.Column("follows_field_id", sa.Uuid(), nullable=True))
        if op.get_bind().dialect.name != "sqlite":
            op.create_foreign_key(
                "class_fields_follows_field_id_fkey",
                "class_fields",
                "class_fields",
                ["follows_field_id"],
                ["id"],
                ondelete="SET NULL",
            )
    if "follows_column" not in fields:
        op.add_column(
            "class_fields", sa.Column("follows_column", sa.String(length=32), nullable=True)
        )

    if "thing_field_unfollowed" not in _tables():
        op.create_table(
            "thing_field_unfollowed",
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.Column("field_id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["thing_id", "workspace_id"],
                ["things.id", "things.workspace_id"],
                name="fk_thing_field_unfollowed_thing_workspace",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["field_id", "workspace_id"],
                ["class_fields.id", "class_fields.workspace_id"],
                name="fk_thing_field_unfollowed_field_workspace",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("thing_id", "field_id"),
        )
    unfollowed = _indexes("thing_field_unfollowed")
    if "ix_thing_field_unfollowed_workspace_id" not in unfollowed:
        op.create_index(
            "ix_thing_field_unfollowed_workspace_id", "thing_field_unfollowed", ["workspace_id"]
        )
    if "ix_thing_field_unfollowed_workspace_field" not in unfollowed:
        op.create_index(
            "ix_thing_field_unfollowed_workspace_field",
            "thing_field_unfollowed",
            ["workspace_id", "field_id"],
        )

    if "workspace_default_classes" not in _tables():
        op.create_table(
            "workspace_default_classes",
            sa.Column("class_id", sa.Uuid(), nullable=False),
            sa.Column("position", sa.Integer(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["class_id", "workspace_id"],
                ["thing_classes.id", "thing_classes.workspace_id"],
                name="fk_workspace_default_classes_class_workspace",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("class_id"),
        )
    if "ix_workspace_default_classes_workspace_id" not in _indexes("workspace_default_classes"):
        op.create_index(
            "ix_workspace_default_classes_workspace_id",
            "workspace_default_classes",
            ["workspace_id"],
        )


def downgrade() -> None:
    """Downgrade schema."""
    tables = _tables()
    if "workspace_default_classes" in tables:
        op.drop_table("workspace_default_classes")
    if "thing_field_unfollowed" in tables:
        op.drop_table("thing_field_unfollowed")
    fields = _columns("class_fields")
    if "follows_column" in fields:
        op.drop_column("class_fields", "follows_column")
    if "follows_field_id" in fields:
        if op.get_bind().dialect.name != "sqlite":
            op.drop_constraint(
                "class_fields_follows_field_id_fkey", "class_fields", type_="foreignkey"
            )
        op.drop_column("class_fields", "follows_field_id")
    if "default_value" in fields:
        op.drop_column("class_fields", "default_value")
