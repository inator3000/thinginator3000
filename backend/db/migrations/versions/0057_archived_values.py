"""archived values: what a Thing held in a field it lost

Revision ID: 0057_archived_values
Revises: 0056_date_choice_boolean_fields
Create Date: 2026-11-30 15:00:00

``thing_archived_values``: a value kept when its class is taken off the
Thing, its field deleted or its type changed to one it does not read as.
Nothing existing is rewritten: values dropped before this release are gone.

Additive and idempotent: a table or index that exists already (a rerun after
a partial upgrade) is left as it is. The downgrade drops the table and the
archived values with it.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057_archived_values"
down_revision: Union[str, Sequence[str], None] = "0056_date_choice_boolean_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TABLE = "thing_archived_values"


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    if TABLE not in _tables():
        op.create_table(
            TABLE,
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.Column("class_id", sa.Uuid(), nullable=True),
            sa.Column("class_name", sa.String(length=120), nullable=False),
            sa.Column("class_key", sa.String(length=360), nullable=False),
            sa.Column("field_name", sa.String(length=80), nullable=False),
            sa.Column("field_key", sa.String(length=240), nullable=False),
            sa.Column("field_type", sa.String(length=16), nullable=False),
            sa.Column("unit", sa.String(length=16), nullable=True),
            sa.Column("value", sa.Text(), nullable=False),
            sa.Column("reason", sa.String(length=24), nullable=False),
            sa.Column(
                "archived_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["thing_id", "workspace_id"],
                ["things.id", "things.workspace_id"],
                name="fk_thing_archived_values_thing_workspace",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    indexes = _indexes(TABLE)
    if "ix_thing_archived_values_workspace_id" not in indexes:
        op.create_index("ix_thing_archived_values_workspace_id", TABLE, ["workspace_id"])
    if "ix_thing_archived_values_workspace_thing" not in indexes:
        op.create_index(
            "ix_thing_archived_values_workspace_thing", TABLE, ["workspace_id", "thing_id"]
        )
    if "ix_thing_archived_values_workspace_field_key" not in indexes:
        op.create_index(
            "ix_thing_archived_values_workspace_field_key", TABLE, ["workspace_id", "field_key"]
        )


def downgrade() -> None:
    """Downgrade schema."""
    if TABLE in _tables():
        op.drop_table(TABLE)
