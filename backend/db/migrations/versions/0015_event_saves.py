"""event saves: the history entries of one save share its id

Revision ID: 0015_event_saves
Revises: 0014_maintenance_records
Create Date: 2026-11-03 00:30:00.000000

``thing_events.save_id`` is new and nullable: the field edits one save writes
(the Thing's own fields, notes and tags in ``updated``, class values in
``fields_changed``) carry the same id, so History shows them as one entry.
Entries written before it keep NULL and stay one entry each; nothing is
backfilled, since nothing recorded which save wrote them.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015_event_saves"
down_revision: Union[str, Sequence[str], None] = "0014_maintenance_records"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("thing_events", sa.Column("save_id", sa.Uuid(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("thing_events", "save_id")
