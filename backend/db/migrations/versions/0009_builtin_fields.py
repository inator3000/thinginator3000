"""builtin_fields: custom fields on the built-in classes, and hidden built-in fields

Revision ID: 0009_builtin_fields
Revises: 0008_builtin_classes
Create Date: 2026-10-21 01:30:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009_builtin_fields"
down_revision: Union[str, Sequence[str], None] = "0008_builtin_classes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # A workspace's own row for Details or Purchase & warranty, made when it
    # first changes one: no row = no custom fields, nothing hidden.
    op.add_column("thing_classes", sa.Column("builtin_key", sa.String(length=16), nullable=True))
    op.add_column(
        "thing_classes",
        sa.Column(
            "hidden_columns",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    if op.get_bind().dialect.name != "sqlite":
        # SQLite cannot add a constraint to an existing table.
        op.create_check_constraint(
            "ck_thing_classes_builtin_key",
            "thing_classes",
            "builtin_key IS NULL OR builtin_key IN ('details', 'purchase')",
        )
        # A custom class may be called Details: names are unique among custom classes only.
        op.drop_constraint("uq_thing_classes_workspace_name_key", "thing_classes", type_="unique")
    op.create_index(
        "uq_thing_classes_workspace_name_key",
        "thing_classes",
        ["workspace_id", "name_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NULL"),
        sqlite_where=sa.text("builtin_key IS NULL"),
    )
    op.create_index(
        "uq_thing_classes_workspace_builtin_key",
        "thing_classes",
        ["workspace_id", "builtin_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NOT NULL"),
        sqlite_where=sa.text("builtin_key IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    # The built-in rows go with their fields and values (ON DELETE CASCADE).
    op.execute(sa.text("DELETE FROM thing_classes WHERE builtin_key IS NOT NULL"))
    op.drop_index("uq_thing_classes_workspace_builtin_key", table_name="thing_classes")
    op.drop_index("uq_thing_classes_workspace_name_key", table_name="thing_classes")
    if op.get_bind().dialect.name != "sqlite":
        op.create_unique_constraint(
            "uq_thing_classes_workspace_name_key", "thing_classes", ["workspace_id", "name_key"]
        )
        op.drop_constraint("ck_thing_classes_builtin_key", "thing_classes", type_="check")
    op.drop_column("thing_classes", "hidden_columns")
    op.drop_column("thing_classes", "builtin_key")
