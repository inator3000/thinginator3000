"""name templates: a class's template, and Things named by it

Revision ID: 0055_name_templates
Revises: 0054_oidc_identity_picture
Create Date: 2026-11-29 21:30:00

``thing_classes.name_template`` (nullable: the default template),
``things.name_is_auto`` and ``things.name_stale`` (both ``false``) with a
partial index on the stale ones. Nothing is rewritten: every existing Thing
has a name somebody gave it and stays named by hand.

Additive and idempotent: a column or index that exists already (a rerun
after a partial upgrade) is left as it is. The downgrade drops them; an auto
name stays as the Thing's name.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0055_name_templates"
down_revision: Union[str, Sequence[str], None] = "0054_oidc_identity_picture"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    if "name_template" not in _columns("thing_classes"):
        op.add_column(
            "thing_classes", sa.Column("name_template", sa.String(length=300), nullable=True)
        )
    things = _columns("things")
    for column in ("name_is_auto", "name_stale"):
        if column not in things:
            op.add_column(
                "things",
                sa.Column(column, sa.Boolean(), server_default=sa.false(), nullable=False),
            )
    if "ix_things_name_stale" not in _indexes("things"):
        op.create_index(
            "ix_things_name_stale",
            "things",
            ["workspace_id", "id"],
            postgresql_where=sa.text("name_stale"),
            sqlite_where=sa.text("name_stale"),
        )


def downgrade() -> None:
    """Downgrade schema."""
    if "ix_things_name_stale" in _indexes("things"):
        op.drop_index("ix_things_name_stale", table_name="things")
    things = _columns("things")
    for column in ("name_stale", "name_is_auto"):
        if column in things:
            op.drop_column("things", column)
    if "name_template" in _columns("thing_classes"):
        op.drop_column("thing_classes", "name_template")
