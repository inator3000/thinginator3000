"""classes

Revision ID: 0003_classes
Revises: 0002_things
Create Date: 2026-10-19 12:20:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0003_classes"
down_revision: Union[str, Sequence[str], None] = "0002_things"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _actor_columns() -> list:
    return [
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
    ]


def _thing_and_field_keys(table: str) -> list:
    return [
        sa.Column("thing_id", sa.Uuid(), nullable=False),
        sa.Column("field_id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name=f"fk_{table}_thing_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name=f"fk_{table}_field_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("thing_id", "field_id"),
    ]


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "thing_classes",
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("name_key", sa.String(length=360), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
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
        *_actor_columns(),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_thing_classes_id_workspace"),
        sa.UniqueConstraint("workspace_id", "name_key", name="uq_thing_classes_workspace_name_key"),
    )
    op.create_index(
        op.f("ix_thing_classes_workspace_id"), "thing_classes", ["workspace_id"], unique=False
    )
    op.create_table(
        "class_fields",
        sa.Column("class_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("field_type", sa.String(length=16), nullable=False),
        sa.Column("unit", sa.String(length=16), nullable=True),
        sa.Column("required", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("min_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("max_count", sa.Integer(), nullable=True),
        sa.Column("accepts_class_id", sa.Uuid(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("field_type IN ('text', 'number', 'item')", name="ck_class_fields_type"),
        sa.CheckConstraint("min_count >= 0", name="ck_class_fields_min"),
        sa.CheckConstraint(
            "max_count IS NULL OR (max_count >= 1 AND max_count >= min_count)",
            name="ck_class_fields_max",
        ),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_class_fields_class_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["accepts_class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_class_fields_accepts_class_workspace",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_class_fields_id_workspace"),
    )
    op.create_index(
        op.f("ix_class_fields_workspace_id"), "class_fields", ["workspace_id"], unique=False
    )
    op.create_index(
        "ix_class_fields_workspace_class",
        "class_fields",
        ["workspace_id", "class_id", "position"],
        unique=False,
    )
    op.create_table(
        "thing_class_links",
        sa.Column("thing_id", sa.Uuid(), nullable=False),
        sa.Column("class_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_class_links_thing_workspace",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_thing_class_links_class_workspace",
        ),
        sa.PrimaryKeyConstraint("thing_id", "class_id"),
    )
    op.create_index(
        op.f("ix_thing_class_links_workspace_id"),
        "thing_class_links",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_thing_class_links_workspace_class",
        "thing_class_links",
        ["workspace_id", "class_id"],
        unique=False,
    )
    op.create_table(
        "thing_field_values",
        sa.Column("text_value", sa.Text(), nullable=True),
        sa.Column("number_value", sa.Numeric(precision=24, scale=6), nullable=True),
        *_thing_and_field_keys("thing_field_values"),
    )
    op.create_index(
        op.f("ix_thing_field_values_workspace_id"),
        "thing_field_values",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_thing_field_values_workspace_field",
        "thing_field_values",
        ["workspace_id", "field_id"],
        unique=False,
    )
    op.create_table(
        "thing_slot_overrides",
        sa.Column("min_count", sa.Integer(), nullable=False),
        sa.Column("max_count", sa.Integer(), nullable=True),
        *_thing_and_field_keys("thing_slot_overrides"),
        sa.CheckConstraint("min_count >= 0", name="ck_thing_slot_overrides_min"),
        sa.CheckConstraint(
            "max_count IS NULL OR (max_count >= 1 AND max_count >= min_count)",
            name="ck_thing_slot_overrides_max",
        ),
    )
    op.create_index(
        op.f("ix_thing_slot_overrides_workspace_id"),
        "thing_slot_overrides",
        ["workspace_id"],
        unique=False,
    )
    op.create_index(
        "ix_thing_slot_overrides_workspace_field",
        "thing_slot_overrides",
        ["workspace_id", "field_id"],
        unique=False,
    )
    op.add_column("things", sa.Column("slot_field_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_things_slot_field_workspace",
        "things",
        "class_fields",
        ["slot_field_id", "workspace_id"],
        ["id", "workspace_id"],
    )
    op.create_check_constraint(
        "ck_things_slot_has_parent", "things", "slot_field_id IS NULL OR parent_id IS NOT NULL"
    )
    op.create_index(
        "ix_things_workspace_parent_slot",
        "things",
        ["workspace_id", "parent_id", "slot_field_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_things_workspace_parent_slot", table_name="things")
    op.drop_constraint("ck_things_slot_has_parent", "things", type_="check")
    op.drop_constraint("fk_things_slot_field_workspace", "things", type_="foreignkey")
    op.drop_column("things", "slot_field_id")
    op.drop_index("ix_thing_slot_overrides_workspace_field", table_name="thing_slot_overrides")
    op.drop_index(op.f("ix_thing_slot_overrides_workspace_id"), table_name="thing_slot_overrides")
    op.drop_table("thing_slot_overrides")
    op.drop_index("ix_thing_field_values_workspace_field", table_name="thing_field_values")
    op.drop_index(op.f("ix_thing_field_values_workspace_id"), table_name="thing_field_values")
    op.drop_table("thing_field_values")
    op.drop_index("ix_thing_class_links_workspace_class", table_name="thing_class_links")
    op.drop_index(op.f("ix_thing_class_links_workspace_id"), table_name="thing_class_links")
    op.drop_table("thing_class_links")
    op.drop_index("ix_class_fields_workspace_class", table_name="class_fields")
    op.drop_index(op.f("ix_class_fields_workspace_id"), table_name="class_fields")
    op.drop_table("class_fields")
    op.drop_index(op.f("ix_thing_classes_workspace_id"), table_name="thing_classes")
    op.drop_table("thing_classes")
