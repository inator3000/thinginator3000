"""import choices: what a Thinginator export's classes and fields do here

Revision ID: 0053_import_choices
Revises: 0052_tag_tree
Create Date: 2026-11-29 17:00:00

One nullable JSON column on ``thing_imports``, nothing written: an import
started before it has no choices, and everything it brings is added.

Additive and idempotent: a column that exists already (a rerun after a
partial upgrade) is left as it is. The downgrade drops it: an import that
stopped and carries on after it adds what it would have skipped or moved.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0053_import_choices"
down_revision: Union[str, Sequence[str], None] = "0052_tag_tree"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _import_columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("thing_imports")}


def upgrade() -> None:
    """Upgrade schema."""
    if "choices" in _import_columns():
        return
    op.add_column(
        "thing_imports",
        sa.Column(
            "choices",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    if "choices" not in _import_columns():
        return
    op.drop_column("thing_imports", "choices")
