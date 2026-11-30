"""counted classes: a class whose Things are counted, as consumables are

Revision ID: 0061_counted_classes
Revises: 0060_quantity_zero
Create Date: 2026-11-30 20:00:00

``thing_classes.counted`` is new, ``false`` for every class there is: the
Things of a counted class (or of one extending it) have − and + beside their
quantity on their page and in lists. Nothing else changes.

Additive and idempotent: a column that exists already (a rerun after a partial
upgrade) is left as it is. The downgrade drops it: which classes were counted
is lost, nothing else.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0061_counted_classes"
down_revision: Union[str, Sequence[str], None] = "0060_quantity_zero"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("thing_classes")}


def upgrade() -> None:
    """Upgrade schema."""
    if "counted" not in _columns():
        op.add_column(
            "thing_classes",
            sa.Column("counted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "counted" in _columns():
        op.drop_column("thing_classes", "counted")
