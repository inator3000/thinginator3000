"""workspace avatars: one square picture per workspace

Revision ID: 0042_workspace_avatars
Revises: 0041_user_preferences
Create Date: 2026-11-25 03:00:00.000000

One new table, nothing written (backend-kit ``workspace_avatars``):

- ``workspace_avatars``: at most one row per workspace (``workspace_id`` is
  the primary key, deleted with the workspace). ``image`` is the picture as
  served, a 256 x 256 WebP the server re-encoded without metadata (the upload
  itself is never kept), at most 256 KiB; ``sha256`` is its digest, whose
  start is the URL's version; ``updated_at`` when it was last set.

The downgrade drops the table and every picture with it; the initials show
again.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0042_workspace_avatars"
down_revision: Union[str, Sequence[str], None] = "0041_user_preferences"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "workspace_avatars",
        sa.Column(
            "workspace_id",
            sa.Uuid(),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("image", sa.LargeBinary(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(image) BETWEEN 1 AND 262144", name="ck_workspace_avatars_image_size"
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("workspace_avatars")
