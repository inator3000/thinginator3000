"""list pins: a saved search keeps its pinned columns beside its columns

Revision ID: 0048_list_pins
Revises: 0047_digest_zone_preferences
Create Date: 2026-11-26 10:30:00

One column, nothing else written:

- ``lists.pins``: the columns Columns holds at the table's left edge after
  Name, in order (JSON, two at most); every list kept has none (``[]``).

Additive and idempotent: a column that exists already (a rerun after a
partial upgrade) is left as it is. The downgrade drops it: the lists keep
their columns, only which of them were pinned is lost.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0048_list_pins"
down_revision: Union[str, Sequence[str], None] = "0047_digest_zone_preferences"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _list_columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("lists")}


def upgrade() -> None:
    """Upgrade schema."""
    if "pins" not in _list_columns():
        op.add_column(
            "lists",
            sa.Column(
                "pins",
                sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
                server_default=sa.text("'[]'"),
                nullable=False,
            ),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "pins" in _list_columns():
        op.drop_column("lists", "pins")
