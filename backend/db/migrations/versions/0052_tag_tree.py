"""tag tree: a tag may sit under another, and have an icon and a colour

Revision ID: 0052_tag_tree
Revises: 0051_notification_withdrawn
Create Date: 2026-11-28 23:30:00

Three nullable columns on ``tags``, nothing written: every tag stays at the
top, without an icon or a colour, as it was.

- ``parent_id``: the tag it sits under, in the same workspace
  (``fk_tags_parent_workspace``, never itself: ``ck_tags_not_own_parent``),
  indexed with the workspace for walking the tree.
- ``icon``: a name of the kit's icon set or one emoji.
- ``color``: one of the app's named colours (``ck_tags_color``).

Additive and idempotent: a column that exists already (a rerun after a
partial upgrade) is left as it is. The downgrade drops them: every tag keeps
its name and its Things, only where it sat and how it looked is lost.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0052_tag_tree"
down_revision: Union[str, Sequence[str], None] = "0051_notification_withdrawn"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "grey")


def _tag_columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("tags")}


def upgrade() -> None:
    """Upgrade schema."""
    if "parent_id" in _tag_columns():
        return
    with op.batch_alter_table("tags") as batch:
        batch.add_column(sa.Column("parent_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("icon", sa.String(length=32), nullable=True))
        batch.add_column(sa.Column("color", sa.String(length=16), nullable=True))
        batch.create_foreign_key(
            "fk_tags_parent_workspace",
            "tags",
            ["parent_id", "workspace_id"],
            ["id", "workspace_id"],
        )
        batch.create_check_constraint(
            "ck_tags_not_own_parent", "parent_id IS NULL OR parent_id <> id"
        )
        batch.create_check_constraint("ck_tags_color", f"color IS NULL OR color IN {COLORS!r}")
        batch.create_index("ix_tags_workspace_parent", ["workspace_id", "parent_id"])


def downgrade() -> None:
    """Downgrade schema."""
    if "parent_id" not in _tag_columns():
        return
    with op.batch_alter_table("tags") as batch:
        batch.drop_index("ix_tags_workspace_parent")
        batch.drop_constraint("ck_tags_color", type_="check")
        batch.drop_constraint("ck_tags_not_own_parent", type_="check")
        batch.drop_constraint("fk_tags_parent_workspace", type_="foreignkey")
        batch.drop_column("color")
        batch.drop_column("icon")
        batch.drop_column("parent_id")
