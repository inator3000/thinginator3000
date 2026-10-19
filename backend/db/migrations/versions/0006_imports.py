"""imports: Homebox collection exports and their runs

Revision ID: 0006_imports
Revises: 0005_asset_ids
Create Date: 2026-10-19 22:16:13.889005

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006_imports"
down_revision: Union[str, Sequence[str], None] = "0005_asset_ids"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "thing_imports",
        sa.Column("source", sa.String(length=16), server_default="homebox", nullable=False),
        sa.Column("status", sa.String(length=16), server_default="ready", nullable=False),
        sa.Column("file_name", sa.String(length=200), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "conflict_policy", sa.String(length=16), server_default="renumber", nullable=False
        ),
        sa.Column(
            "preview",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "result",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column("total", sa.Integer(), server_default="0", nullable=False),
        sa.Column("done", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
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
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "conflict_policy IN ('renumber', 'skip')", name="ck_thing_imports_conflict_policy"
        ),
        sa.CheckConstraint(
            "status IN ('ready', 'queued', 'running', 'done', 'failed')",
            name="ck_thing_imports_status",
        ),
        sa.CheckConstraint("size_bytes >= 0", name="ck_thing_imports_size"),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_thing_imports_available", "thing_imports", ["available_at"], unique=False)
    op.create_index(
        "ix_thing_imports_workspace_created",
        "thing_imports",
        ["workspace_id", "created_at", "id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_thing_imports_workspace_id"), "thing_imports", ["workspace_id"], unique=False
    )
    op.add_column("things", sa.Column("import_ref", sa.String(length=120), nullable=True))
    op.create_index(
        "uq_things_workspace_import_ref",
        "things",
        ["workspace_id", "import_ref"],
        unique=True,
        postgresql_where=sa.text("import_ref IS NOT NULL"),
        sqlite_where=sa.text("import_ref IS NOT NULL"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "uq_things_workspace_import_ref",
        table_name="things",
        postgresql_where=sa.text("import_ref IS NOT NULL"),
        sqlite_where=sa.text("import_ref IS NOT NULL"),
    )
    op.drop_column("things", "import_ref")
    op.drop_index(op.f("ix_thing_imports_workspace_id"), table_name="thing_imports")
    op.drop_index("ix_thing_imports_workspace_created", table_name="thing_imports")
    op.drop_index("ix_thing_imports_available", table_name="thing_imports")
    op.drop_table("thing_imports")
