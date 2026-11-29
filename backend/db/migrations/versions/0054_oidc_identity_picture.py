"""oidc identity picture: the provider's picture as the account avatar

Revision ID: 0054_oidc_identity_picture
Revises: 0053_import_choices
Create Date: 2026-11-29 21:30:00

Two nullable columns on ``oidc_identities`` (backend-kit 2.23
``OidcIdentityPictureMixin``), nothing written:

- ``picture_url``: the provider's picture URL (the ID token's ``picture``)
  the account's avatar was made from; the same URL is not fetched again.
- ``picture_sha256``: the digest of that avatar. While the account's avatar
  has it, the avatar is the provider's; any other avatar was uploaded and is
  never replaced.

An identity linked before this upgrade has neither: its next sign-in brings
the provider's picture when the account has no avatar of its own. Additive:
every identity keeps signing in. The downgrade drops both columns; avatars
stay as they are.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0054_oidc_identity_picture"
down_revision: Union[str, Sequence[str], None] = "0053_import_choices"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("oidc_identities", sa.Column("picture_url", sa.String(2048), nullable=True))
    op.add_column("oidc_identities", sa.Column("picture_sha256", sa.String(64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("oidc_identities", "picture_sha256")
    op.drop_column("oidc_identities", "picture_url")
