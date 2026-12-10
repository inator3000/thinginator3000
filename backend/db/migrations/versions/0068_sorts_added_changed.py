"""lists: the one-way sorts become added and changed, newest first

Revision ID: 0068_sorts_added_changed
Revises: 0067_drop_is_place
Create Date: 2026-12-10 00:30:00

``created_desc`` and ``updated_desc`` were sorts with their direction built
in, from before a sort took a direction. ``added`` sorts by the same date
(``created_at``) both ways, and ``changed`` now sorts by ``updated_at`` both
ways, so the two old values go: every list kept with one of them is sorted
by ``added`` or ``changed``, newest first (``direction`` ``desc``), which is
the order it showed. Lists are the only place a sort is kept as a value of
its own: a dashboard card, a tile, a rule or a default search keeps a
search, whose ``sort:`` terms never named either.

The downgrade gives the code before this revision lists it can read: a list
sorted by ``changed`` (either way) is ``updated_desc`` again, newest first,
the only way that code had. A list sorted by ``added`` stays: that code
read ``added`` too, and one moved here is not told apart from one written
so.
"""

import logging
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0068_sorts_added_changed"
down_revision: str | Sequence[str] | None = "0067_drop_is_place"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

log = logging.getLogger("alembic.runtime.migration")

# As this revision has them: a later one may rename the code's.
RENAMED = {"created_desc": "added", "updated_desc": "changed"}


def upgrade() -> None:
    bind = op.get_bind()
    moved = 0
    for old, new in RENAMED.items():
        result = bind.execute(
            sa.text("UPDATE lists SET sort = :new, direction = 'desc' WHERE sort = :old"),
            {"old": old, "new": new},
        )
        moved += result.rowcount or 0
    log.info("%d lists sorted by created_desc or updated_desc now sort newest first", moved)


def downgrade() -> None:
    op.get_bind().execute(
        sa.text("UPDATE lists SET sort = 'updated_desc', direction = 'desc' WHERE sort = 'changed'")
    )
