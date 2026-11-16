"""list description: a list's own text, read on its page and its public link

Revision ID: 0026_list_description
Revises: 0025_list_shares
Create Date: 2026-11-16 21:00:00.000000

``lists.description`` is new and nullable: every existing list has none and
no row is written. Its length (at most 2000 characters) is the contract's
rule, not the column's.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0026_list_description"
down_revision: Union[str, Sequence[str], None] = "0025_list_shares"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("lists", sa.Column("description", sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("lists", "description")
