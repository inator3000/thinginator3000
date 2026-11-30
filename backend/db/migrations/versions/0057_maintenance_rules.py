"""maintenance rules: a name and a search, a Thing's snooze or ignore under one

Revision ID: 0057_maintenance_rules
Revises: 0056_date_choice_boolean_fields
Create Date: 2026-11-30 16:00:00

New tables, nothing written:

- ``maintenance_rules``: a workspace's rule, its name and its search; goes
  with the workspace.
- ``maintenance_rule_things``: one Thing under one rule, snoozed until a day
  or ignored; goes with the rule and with the Thing.
- ``maintenance_rule_notices``: the Things an account was told a rule finds;
  goes with the account, the rule and the Thing.

Additive and idempotent: a table or index that exists already (a rerun after
a partial upgrade) is left as it is. The downgrade drops the three: the rules,
their snoozes and ignores are lost.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0057_maintenance_rules"
down_revision: Union[str, Sequence[str], None] = "0056_date_choice_boolean_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _inspect():
    return sa.inspect(op.get_bind())


def _indexes(table: str) -> set[str]:
    return {item["name"] for item in _inspect().get_indexes(table)}


def upgrade() -> None:
    """Upgrade schema."""
    tables = set(_inspect().get_table_names())
    if "maintenance_rules" not in tables:
        op.create_table(
            "maintenance_rules",
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("name", sa.String(length=80), nullable=False),
            sa.Column("q", sa.String(length=500), nullable=False),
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
            sa.UniqueConstraint("id", "workspace_id", name="uq_maintenance_rules_id_workspace"),
        )
    if "ix_maintenance_rules_workspace_id" not in _indexes("maintenance_rules"):
        op.create_index(
            op.f("ix_maintenance_rules_workspace_id"), "maintenance_rules", ["workspace_id"]
        )
    if "maintenance_rule_things" not in tables:
        op.create_table(
            "maintenance_rule_things",
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("rule_id", sa.Uuid(), nullable=False),
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.Column("snoozed_until", sa.Date(), nullable=True),
            sa.Column("ignored", sa.Boolean(), server_default=sa.text("false"), nullable=False),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.text("now()"),
                nullable=False,
            ),
            sa.CheckConstraint(
                "ignored OR snoozed_until IS NOT NULL", name="ck_maintenance_rule_things_state"
            ),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(
                ["rule_id", "workspace_id"],
                ["maintenance_rules.id", "maintenance_rules.workspace_id"],
                name="fk_maintenance_rule_things_rule_workspace",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["thing_id", "workspace_id"],
                ["things.id", "things.workspace_id"],
                name="fk_maintenance_rule_things_thing_workspace",
                ondelete="CASCADE",
            ),
            sa.PrimaryKeyConstraint("rule_id", "thing_id"),
        )
    indexes = _indexes("maintenance_rule_things")
    if "ix_maintenance_rule_things_workspace_id" not in indexes:
        op.create_index(
            op.f("ix_maintenance_rule_things_workspace_id"),
            "maintenance_rule_things",
            ["workspace_id"],
        )
    if "ix_maintenance_rule_things_workspace_thing" not in indexes:
        op.create_index(
            "ix_maintenance_rule_things_workspace_thing",
            "maintenance_rule_things",
            ["workspace_id", "thing_id"],
        )
    if "maintenance_rule_notices" not in tables:
        op.create_table(
            "maintenance_rule_notices",
            sa.Column("user_id", sa.Uuid(), nullable=False),
            sa.Column("rule_id", sa.Uuid(), nullable=False),
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["rule_id"], ["maintenance_rules.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["thing_id"], ["things.id"], ondelete="CASCADE"),
            sa.PrimaryKeyConstraint("user_id", "rule_id", "thing_id"),
        )
    if "ix_maintenance_rule_notices_rule" not in _indexes("maintenance_rule_notices"):
        op.create_index("ix_maintenance_rule_notices_rule", "maintenance_rule_notices", ["rule_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_maintenance_rule_notices_rule", table_name="maintenance_rule_notices")
    op.drop_table("maintenance_rule_notices")
    op.drop_index(
        "ix_maintenance_rule_things_workspace_thing", table_name="maintenance_rule_things"
    )
    op.drop_index(
        op.f("ix_maintenance_rule_things_workspace_id"), table_name="maintenance_rule_things"
    )
    op.drop_table("maintenance_rule_things")
    op.drop_index(op.f("ix_maintenance_rules_workspace_id"), table_name="maintenance_rules")
    op.drop_table("maintenance_rules")
