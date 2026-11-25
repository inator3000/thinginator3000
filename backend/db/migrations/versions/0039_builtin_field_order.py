"""built-in classes: the workspace's order of their fields

Revision ID: 0039_builtin_field_order
Revises: 0038_layout_tree_term
Create Date: 2026-11-25 07:00:00

One new column, nothing written:

- ``thing_classes.field_order``: on a workspace's row of Details or Purchase &
  warranty, the block's fields in the order its pages and form show them,
  built-in and custom mixed: each column by name (``quantity``), each custom
  field by id. ``[]`` (every existing row) is the spec's default order
  (``app.application.builtin_fields``: Quantity first in Details), then the
  custom fields as they were.

Additive and idempotent: a database that has the column already (a rerun after
a partial upgrade) is left as it is. The downgrade drops the column; every
workspace's order goes back to the default.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0039_builtin_field_order"
down_revision: Union[str, Sequence[str], None] = "0038_layout_tree_term"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _has_column(table: str, column: str) -> bool:
    return column in {item["name"] for item in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    """Upgrade schema."""
    if _has_column("thing_classes", "field_order"):
        return
    op.add_column(
        "thing_classes",
        sa.Column(
            "field_order",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    if _has_column("thing_classes", "field_order"):
        op.drop_column("thing_classes", "field_order")
