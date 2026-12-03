"""recently added shows eight: two rows of four tiles

Revision ID: 0066_recently_added_eight
Revises: 0065_asset_ids_issued
Create Date: 2026-12-03 22:40:00

A new Home's Recently added shows 8 Things, two rows of four tiles where the
wide column holds four (from about 1400px), where it showed 10 (two rows of
five, which that column never holds).

Every Recently added card in a column that still shows the old default 10
shows 8: a ``query`` card of the ``tiles`` format searching
``-is:place sort:added:desc`` with ``top_n`` 10, whatever its title, page or
column. A card set to any other number (6, 12, ...) keeps it, and so does
one across the row (``span`` ``row``): five tiles a row there, so its 10 are
two whole rows where 8 would be 5 + 3.

The downgrade puts those cards back to 10: every such card in a column that
shows 8. A card someone set to 8 by hand cannot be told from one this
revision moved, so it goes to 10 as well.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0066_recently_added_eight"
down_revision: Union[str, Sequence[str], None] = "0065_asset_ids_issued"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# As this revision has them: a later one may change the code's.
QUERY = "-is:place sort:added:desc"
OLD, NEW = 10, 8


def _move(old: int, new: int) -> None:
    op.get_bind().execute(
        sa.text(
            "UPDATE dashboard_cards SET top_n = :new WHERE kind = 'query'"
            " AND aggregate = 'tiles' AND query = :query AND top_n = :old AND span <> 'row'"
        ),
        {"query": QUERY, "old": old, "new": new},
    )


def upgrade() -> None:
    _move(OLD, NEW)


def downgrade() -> None:
    _move(NEW, OLD)
