"""warranty windows: how early a warranty ends soon, how long an ended one shows

Revision ID: 0018_warranty_windows
Revises: 0017_workspace_invites
Create Date: 2026-11-13 22:30:00.000000

``workspaces.warranty_soon_days`` (30) and ``workspaces.warranty_ended_days``
(7) are new, with server defaults: every existing workspace gets them. No
existing row changes otherwise.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0018_warranty_windows"
down_revision: Union[str, Sequence[str], None] = "0017_workspace_invites"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "workspaces",
        sa.Column("warranty_soon_days", sa.Integer(), server_default="30", nullable=False),
    )
    op.add_column(
        "workspaces",
        sa.Column("warranty_ended_days", sa.Integer(), server_default="7", nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("workspaces", "warranty_ended_days")
    op.drop_column("workspaces", "warranty_soon_days")
