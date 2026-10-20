"""builtin_classes: which of Details and Purchase & warranty a Thing shows

Revision ID: 0008_builtin_classes
Revises: 0007_currency
Create Date: 2026-10-20 22:40:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0008_builtin_classes"
down_revision: Union[str, Sequence[str], None] = "0007_currency"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "things",
        sa.Column("details_shown", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    op.add_column(
        "things",
        sa.Column("purchase_shown", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )
    # A place shows Purchase & warranty only when something is recorded in it.
    op.execute(
        sa.text(
            "UPDATE things SET purchase_shown = false WHERE is_place"
            " AND purchased_at IS NULL AND price IS NULL AND vendor IS NULL"
            " AND warranty_until IS NULL"
        )
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("things", "purchase_shown")
    op.drop_column("things", "details_shown")
