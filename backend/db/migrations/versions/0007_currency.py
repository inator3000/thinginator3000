"""currency: a workspace's default currency; an import's currency and tags

Revision ID: 0007_currency
Revises: 0006_imports
Create Date: 2026-10-20 00:10:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007_currency"
down_revision: Union[str, Sequence[str], None] = "0006_imports"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Every workspace already there keeps the euro it had until now.
    op.add_column(
        "workspaces",
        sa.Column("default_currency", sa.String(length=3), server_default="EUR", nullable=False),
    )
    op.add_column("thing_imports", sa.Column("currency", sa.String(length=3), nullable=True))
    op.add_column(
        "thing_imports",
        sa.Column(
            "tags",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
    )
    if op.get_bind().dialect.name != "sqlite":
        # SQLite cannot add a constraint to an existing table.
        op.create_check_constraint(
            "ck_workspaces_default_currency",
            "workspaces",
            "length(default_currency) = 3 AND upper(default_currency) = default_currency",
        )


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("ck_workspaces_default_currency", "workspaces", type_="check")
    op.drop_column("thing_imports", "tags")
    op.drop_column("thing_imports", "currency")
    op.drop_column("workspaces", "default_currency")
