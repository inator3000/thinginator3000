"""asset ids: Homebox's label number on every Thing

Revision ID: 0005_asset_ids
Revises: 0004_files
Create Date: 2026-10-19 14:50:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "0005_asset_ids"
down_revision: Union[str, Sequence[str], None] = "0004_files"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("things", sa.Column("asset_id", sa.Integer(), nullable=True))
    # Every Thing already there gets one: 1, 2, 3… per workspace in the order
    # they were added, places too.
    op.execute(
        """
        UPDATE things SET asset_id = numbered.n
        FROM (
            SELECT id, row_number() OVER (
                PARTITION BY workspace_id ORDER BY created_at, id
            ) AS n
            FROM things
        ) AS numbered
        WHERE numbered.id = things.id
        """
    )
    if op.get_bind().dialect.name != "sqlite":
        # SQLite cannot add a constraint to an existing table.
        op.create_check_constraint(
            "ck_things_asset_id", "things", "asset_id IS NULL OR asset_id >= 1"
        )
    op.create_index(
        "uq_things_workspace_asset_id",
        "things",
        ["workspace_id", "asset_id"],
        unique=True,
        postgresql_where=sa.text("asset_id IS NOT NULL"),
        sqlite_where=sa.text("asset_id IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("uq_things_workspace_asset_id", table_name="things")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("ck_things_asset_id", "things", type_="check")
    op.drop_column("things", "asset_id")
