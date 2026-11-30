"""quantity zero: a Thing may be out of stock and stay where it is

Revision ID: 0061_quantity_zero
Revises: 0060_maintenance_rules
Create Date: 2026-11-30 19:30:00

``things.quantity`` takes 0 as well (``ck_things_quantity``: ``quantity >= 0``):
a consumable used up keeps its place, its classes and its history. No row
changes: every Thing keeps its quantity.

Idempotent: the check is dropped if it exists and made again. The downgrade
stops while a Thing at 0 is left (the narrower check fails): no quantity is
guessed here.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0061_quantity_zero"
down_revision: Union[str, Sequence[str], None] = "0060_maintenance_rules"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NAME = "ck_things_quantity"
_NEW = "quantity >= 0"
_OLD = "quantity >= 1"


def _replace(check: str) -> None:
    if op.get_bind().dialect.name == "sqlite":
        # SQLite cannot change a constraint of an existing table (the tests
        # build their SQLite schema from the models, which carry the check).
        return
    op.execute(sa.text(f"ALTER TABLE things DROP CONSTRAINT IF EXISTS {_NAME}"))
    op.create_check_constraint(_NAME, "things", check)


def upgrade() -> None:
    """Upgrade schema."""
    _replace(_NEW)


def downgrade() -> None:
    """Downgrade schema."""
    _replace(_OLD)
