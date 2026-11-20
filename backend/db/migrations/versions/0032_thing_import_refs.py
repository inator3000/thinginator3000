"""thing import refs: the Things an import has handled, by their ref

Revision ID: 0032_thing_import_refs
Revises: 0031_dashboard_card_formats
Create Date: 2026-11-20 16:00:00.000000

One new table, no row written:

- ``thing_import_refs``: each Thing of the archive an import has handled
  (imported, or skipped as a conflict), committed with it, so an attempt that
  carries on leaves them out by their ref rather than by their place. Gone
  with the import, and once it is done.

An import that stopped before this revision has none: it carries on after
the first ``done`` Things of the archive, as it did. The downgrade drops the
table; an import stopped then carries on that way too.
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0032_thing_import_refs"
down_revision: Union[str, Sequence[str], None] = "0031_dashboard_card_formats"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "thing_import_refs",
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("ref", sa.String(length=120), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["thing_imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("import_id", "ref"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("thing_import_refs")
