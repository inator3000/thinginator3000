"""maintenance series: repeating maintenance, and a skipped occurrence

Revision ID: 0028_maintenance_series
Revises: 0027_list_reservations
Create Date: 2026-11-17 03:00:00.000000

``maintenance_series`` is new: a Thing's repeat rule and the template its next
occurrences copy. ``thing_maintenance`` gains ``series_id`` (the series an
occurrence belongs to) and ``skipped_on`` (a series' occurrence skipped that
day), both nullable. No row is written: every existing entry is a one-off as
it was, planned or done. Only counts are logged.

A series has one open occurrence at most (``ux_thing_maintenance_series_open``).
The planned-entries index leaves skipped rows out.

Downgrade refuses while any series or skipped row exists: dropping them would
turn a skipped occurrence into a planned one.
"""

import logging
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0028_maintenance_series"
down_revision: Union[str, Sequence[str], None] = "0027_list_reservations"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

LOGGER = logging.getLogger("alembic.runtime.migration")
OPEN = "done_on IS NULL AND skipped_on IS NULL"


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "maintenance_series",
        sa.Column("thing_id", sa.Uuid(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("every", sa.SmallInteger(), nullable=False),
        sa.Column("unit", sa.String(length=5), nullable=False),
        sa.Column("anchor", sa.String(length=8), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("every BETWEEN 1 AND 999", name="ck_maintenance_series_every"),
        sa.CheckConstraint(
            "unit IN ('day', 'week', 'month', 'year')", name="ck_maintenance_series_unit"
        ),
        sa.CheckConstraint("anchor IN ('done', 'calendar')", name="ck_maintenance_series_anchor"),
        sa.CheckConstraint("cost IS NULL OR cost >= 0", name="ck_maintenance_series_cost"),
        sa.CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_maintenance_series_currency",
        ),
        sa.CheckConstraint(
            "cost IS NULL OR currency IS NOT NULL", name="ck_maintenance_series_costed_currency"
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_maintenance_series_thing_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_maintenance_series_workspace_id"),
        "maintenance_series",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_maintenance_series_workspace_thing",
        "maintenance_series",
        ["workspace_id", "thing_id"],
        unique=False,
    )
    with op.batch_alter_table("thing_maintenance") as batch:
        batch.add_column(sa.Column("series_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("skipped_on", sa.Date(), nullable=True))
        # The series id alone: a composite SET NULL would null the workspace too.
        batch.create_foreign_key(
            "fk_thing_maintenance_series",
            "maintenance_series",
            ["series_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch.create_check_constraint(
            "ck_thing_maintenance_one_outcome", "done_on IS NULL OR skipped_on IS NULL"
        )
    op.create_index("ix_thing_maintenance_series", "thing_maintenance", ["series_id"], unique=False)
    op.create_index(
        "ux_thing_maintenance_series_open",
        "thing_maintenance",
        ["series_id"],
        unique=True,
        postgresql_where=sa.text(f"series_id IS NOT NULL AND {OPEN}"),
        sqlite_where=sa.text(f"series_id IS NOT NULL AND {OPEN}"),
    )
    op.drop_index("ix_thing_maintenance_workspace_planned", table_name="thing_maintenance")
    op.create_index(
        "ix_thing_maintenance_workspace_planned",
        "thing_maintenance",
        ["workspace_id", "scheduled_on"],
        unique=False,
        postgresql_where=sa.text(OPEN),
        sqlite_where=sa.text(OPEN),
    )
    counts = op.get_bind().execute(
        sa.text(
            "SELECT count(*) FILTER (WHERE done_on IS NULL AND scheduled_on IS NOT NULL),"
            " count(*) FILTER (WHERE done_on IS NULL AND scheduled_on IS NULL),"
            " count(*) FILTER (WHERE done_on IS NOT NULL)"
            " FROM thing_maintenance"
        )
    )
    planned, undated, done = counts.one()
    LOGGER.info(
        "maintenance entries kept as one-offs: %d planned with a day, %d planned without one,"
        " %d done",
        planned,
        undated,
        done,
    )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    series = bind.execute(sa.text("SELECT count(*) FROM maintenance_series")).scalar_one()
    skipped = bind.execute(
        sa.text("SELECT count(*) FROM thing_maintenance WHERE skipped_on IS NOT NULL")
    ).scalar_one()
    if series or skipped:
        raise RuntimeError(
            f"0028_maintenance_series cannot be downgraded: {series} maintenance series and"
            f" {skipped} skipped entries would be lost (a skipped entry would become planned)"
        )
    op.drop_index("ix_thing_maintenance_workspace_planned", table_name="thing_maintenance")
    op.create_index(
        "ix_thing_maintenance_workspace_planned",
        "thing_maintenance",
        ["workspace_id", "scheduled_on"],
        unique=False,
        postgresql_where=sa.text("done_on IS NULL"),
        sqlite_where=sa.text("done_on IS NULL"),
    )
    op.drop_index("ux_thing_maintenance_series_open", table_name="thing_maintenance")
    op.drop_index("ix_thing_maintenance_series", table_name="thing_maintenance")
    with op.batch_alter_table("thing_maintenance") as batch:
        batch.drop_constraint("ck_thing_maintenance_one_outcome", type_="check")
        batch.drop_constraint("fk_thing_maintenance_series", type_="foreignkey")
        batch.drop_column("skipped_on")
        batch.drop_column("series_id")
    op.drop_index("ix_maintenance_series_workspace_thing", table_name="maintenance_series")
    op.drop_index(op.f("ix_maintenance_series_workspace_id"), table_name="maintenance_series")
    op.drop_table("maintenance_series")
