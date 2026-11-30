"""muted maintenance rules: a rule that still shows what it finds, and tells no one

Revision ID: 0064_maintenance_rule_muted
Revises: 0063_thing_purchases
Create Date: 2026-11-30 23:00:00

``maintenance_rules.muted`` is new, ``false`` for every rule there is: a muted
rule's Things are on the Maintenance page under it as before, but it sends no
notification, counts in no digest and not in the nav's badge. Nothing else
changes.

Additive and idempotent: a column that exists already (a rerun after a partial
upgrade) is left as it is. The downgrade drops it: which rules were muted is
lost, and they tell again.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0064_maintenance_rule_muted"
down_revision: Union[str, Sequence[str], None] = "0063_thing_purchases"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("maintenance_rules")}


def upgrade() -> None:
    """Upgrade schema."""
    if "muted" not in _columns():
        op.add_column(
            "maintenance_rules",
            sa.Column("muted", sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "muted" in _columns():
        op.drop_column("maintenance_rules", "muted")
