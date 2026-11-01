"""import destination: the Thing an import's top-level Things go into

Revision ID: 0012_import_destination
Revises: 0011_price_checks
Create Date: 2026-11-01 23:00:00.000000

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0012_import_destination"
down_revision: Union[str, Sequence[str], None] = "0011_price_checks"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("thing_imports", sa.Column("destination_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("thing_imports", "destination_id")
