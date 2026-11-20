"""dashboard card icons: a card's own icon

Revision ID: 0033_dashboard_card_icons
Revises: 0032_thing_import_refs
Create Date: 2026-11-20 22:30:00.000000

One new nullable column, nothing written:

- ``dashboard_cards.icon``: the card's own icon, a name of the app's icon set
  or one emoji (at most 32 UTF-16 units, the API checks its shape). None,
  as every card is now, draws the card's usual icon.

The downgrade drops the column; the cards draw their usual icons again.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0033_dashboard_card_icons"
down_revision: Union[str, Sequence[str], None] = "0032_thing_import_refs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("dashboard_cards", sa.Column("icon", sa.String(32), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("dashboard_cards", "icon")
