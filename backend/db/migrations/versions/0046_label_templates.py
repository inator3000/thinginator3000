"""label templates: a workspace's own label templates and each size's default

Revision ID: 0046_label_templates
Revises: 0045_thing_bulk_edits
Create Date: 2026-11-26 20:00:00

New tables, nothing written:

- ``label_templates``: a workspace's own template for printing labels, its
  definition as JSON, one per name whatever its case; goes with the workspace.
- ``label_template_defaults``: the template the print dialog starts with for
  one label size, a built-in one by its id or one of ``label_templates`` (gone
  with it); goes with the workspace.

Additive and idempotent: a table or index that exists already (a rerun after
a partial upgrade) is left as it is. The downgrade drops both: the
workspace's own templates and its defaults are lost, the built-in templates
stay.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0046_label_templates"
down_revision: Union[str, Sequence[str], None] = "0045_thing_bulk_edits"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspect():
    return sa.inspect(op.get_bind())


def _indexes(table: str) -> set[str]:
    return {item["name"] for item in _inspect().get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    tables = set(_inspect().get_table_names())
    if "label_templates" not in tables:
        op.create_table(
            "label_templates",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("name_key", sa.String(length=240), nullable=False),
            sa.Column("size", sa.String(length=16), nullable=False),
            sa.Column(
                "definition",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=False,
            ),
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
            sa.Column("created_by_id", sa.Uuid(), nullable=True),
            sa.Column("updated_by_id", sa.Uuid(), nullable=True),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.PrimaryKeyConstraint("id"),
        )
    indexes = _indexes("label_templates")
    if "ix_label_templates_workspace_id" not in indexes:
        op.create_index(
            op.f("ix_label_templates_workspace_id"), "label_templates", ["workspace_id"]
        )
    if "uq_label_templates_workspace_name_key" not in indexes:
        op.create_index(
            "uq_label_templates_workspace_name_key",
            "label_templates",
            ["workspace_id", "name_key"],
            unique=True,
        )
    if "label_template_defaults" not in tables:
        op.create_table(
            "label_template_defaults",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("size", sa.String(length=16), nullable=False),
            sa.Column("builtin", sa.String(length=32), nullable=True),
            sa.Column("template_id", sa.Uuid(), nullable=True),
            sa.CheckConstraint(
                "(builtin IS NULL) <> (template_id IS NULL)",
                name="ck_label_template_defaults_one_template",
            ),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["template_id"], ["label_templates.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("workspace_id", "size", name="uq_label_template_defaults_size"),
        )
    indexes = _indexes("label_template_defaults")
    for column in ("workspace_id", "template_id"):
        if f"ix_label_template_defaults_{column}" not in indexes:
            op.create_index(
                op.f(f"ix_label_template_defaults_{column}"), "label_template_defaults", [column]
            )


def downgrade() -> None:
    """Downgrade schema."""
    for column in ("template_id", "workspace_id"):
        op.drop_index(
            op.f(f"ix_label_template_defaults_{column}"), table_name="label_template_defaults"
        )
    op.drop_table("label_template_defaults")
    op.drop_index("uq_label_templates_workspace_name_key", table_name="label_templates")
    op.drop_index(op.f("ix_label_templates_workspace_id"), table_name="label_templates")
    op.drop_table("label_templates")
