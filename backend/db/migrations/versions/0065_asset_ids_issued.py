"""asset ids issued: the highest code a workspace printed on blank labels

Revision ID: 0065_asset_ids_issued
Revises: 0064_maintenance_rule_muted
Create Date: 2026-12-01 12:40:00

``workspaces.asset_ids_issued_through`` is new, ``NULL`` for every workspace
there is: the highest asset id printed on a blank label (a code with no Thing
yet, stuck on one that gets it later). The next free asset id (a Thing created
without one, a duplicate, a split, an import) goes past it as it goes past the
highest Thing's, so no Thing takes a printed sticker's code. ``NULL`` changes
nothing.

Additive and idempotent: a column that exists already (a rerun after a partial
upgrade) is left as it is. The downgrade drops it: the next free id is again
one past the highest Thing's, and may be a printed blank's.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0065_asset_ids_issued"
down_revision: Union[str, Sequence[str], None] = "0064_maintenance_rule_muted"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("workspaces")}


def upgrade() -> None:
    """Upgrade schema."""
    if "asset_ids_issued_through" not in _columns():
        op.add_column(
            "workspaces",
            sa.Column("asset_ids_issued_through", sa.Integer(), nullable=True),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "asset_ids_issued_through" in _columns():
        op.drop_column("workspaces", "asset_ids_issued_through")
