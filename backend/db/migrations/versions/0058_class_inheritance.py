"""class inheritance: a class extends another, its Things carry both

Revision ID: 0058_class_inheritance
Revises: 0057_archived_values
Create Date: 2026-11-30 18:00:00

``thing_classes.parent_id`` (nullable, ``ON DELETE SET NULL``) and
``thing_class_links.inherited`` (``false``): a Thing carrying SSD carries
Storage too, through an inherited link. Nothing existing changes: no class
has a parent yet, every link is the Thing's own.

Additive and idempotent: a column that exists already (a rerun after a
partial upgrade) is left as it is. The downgrade drops the inherited links
first (the Things keep the classes they were given), then both columns.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0058_class_inheritance"
down_revision: Union[str, Sequence[str], None] = "0057_archived_values"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FK = "fk_thing_classes_parent"


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    """Upgrade schema."""
    if "parent_id" not in _columns("thing_classes"):
        with op.batch_alter_table("thing_classes") as batch:
            batch.add_column(sa.Column("parent_id", sa.Uuid(), nullable=True))
            batch.create_foreign_key(
                FK, "thing_classes", ["parent_id"], ["id"], ondelete="SET NULL"
            )
    if "inherited" not in _columns("thing_class_links"):
        op.add_column(
            "thing_class_links",
            sa.Column("inherited", sa.Boolean(), server_default=sa.false(), nullable=False),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "inherited" in _columns("thing_class_links"):
        op.execute(sa.text("DELETE FROM thing_class_links WHERE inherited"))
        op.drop_column("thing_class_links", "inherited")
    if "parent_id" in _columns("thing_classes"):
        with op.batch_alter_table("thing_classes") as batch:
            batch.drop_constraint(FK, type_="foreignkey")
            batch.drop_column("parent_id")
