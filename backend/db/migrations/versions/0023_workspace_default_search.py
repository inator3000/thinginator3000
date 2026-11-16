"""workspace default search: the query the Things page lays its search box over

Revision ID: 0023_workspace_default_search
Revises: 0022_slot_accepts_list
Create Date: 2026-11-16 02:00:00.000000

``workspaces.default_search`` is new and nullable. NULL is the built-in
default (``status:owned -is:place``, read in code), so existing workspaces
keep the page they had and no row is written. A workspace stores its own
text once someone in it changes the setting.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023_workspace_default_search"
down_revision: Union[str, Sequence[str], None] = "0022_slot_accepts_list"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("workspaces", sa.Column("default_search", sa.String(500), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("workspaces", "default_search")
