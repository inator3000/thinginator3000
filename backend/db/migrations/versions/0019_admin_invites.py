"""admin panel, hashed invites, instance settings (backend-kit 1.10)

Revision ID: 0019_admin_invites
Revises: 0018_warranty_windows
Create Date: 2026-11-13 23:00:00.000000

What changes in existing data, and only this:

- ``invite_codes``: a new ``code_hint`` column, and every code replaced by
  its SHA-256 (``hash_plaintext_invite_codes``). Unused codes keep
  redeeming however they are typed (``WI-XXXX-XX`` from older kits too);
  the table no longer holds a code anyone could read.
- ``users``: three new NULL columns (``disabled_at``, ``password_reset_hash``,
  ``password_reset_expires_at``); no account is disabled and none has a
  reset code. If no account is an admin (backend-kit before 1.10 never made
  one), the oldest account (``created_at``, then ``id``) becomes the admin,
  as the first account registered with ``BOOTSTRAP_CODE`` is on a new
  install. An instance that already has an admin keeps its roles as they are.

``kit_settings`` is new and starts empty: every setting has its old
behaviour until an admin changes it (invite-only registration, everyone may
create invites).

Downgrade drops the new table and columns. Invites stay hashed (the codes
cannot be recovered), so on the older release they no longer redeem; the
admin role stays where it was given.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from inator_backend_kit import hash_plaintext_invite_codes

# revision identifiers, used by Alembic.
revision: str = "0019_admin_invites"
down_revision: Union[str, Sequence[str], None] = "0018_warranty_windows"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

USERS = sa.table(
    "users",
    sa.column("id", sa.Uuid()),
    sa.column("created_at", sa.DateTime(timezone=True)),
    sa.column("is_admin", sa.Boolean()),
)


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("disabled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("users", sa.Column("password_reset_hash", sa.String(length=64), nullable=True))
    op.add_column(
        "users", sa.Column("password_reset_expires_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_unique_constraint("uq_users_password_reset_hash", "users", ["password_reset_hash"])

    op.add_column("invite_codes", sa.Column("code_hint", sa.String(length=8), nullable=True))
    hash_plaintext_invite_codes(op.get_bind(), prefix="THING")

    op.create_table(
        "kit_settings",
        sa.Column("key", sa.String(length=64), nullable=False),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("key"),
    )

    # The oldest account becomes the admin, only where no account is one.
    # The subqueries read the table under their own names, so neither can be
    # taken as the row being updated.
    first, admins = USERS.alias("oldest_user"), USERS.alias("admin_user")
    oldest = (
        sa.select(first.c.id).order_by(first.c.created_at, first.c.id).limit(1).scalar_subquery()
    )
    no_admin = ~sa.exists().where(admins.c.is_admin.is_(True))
    op.execute(sa.update(USERS).where(USERS.c.id == oldest, no_admin).values(is_admin=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("kit_settings")
    op.drop_column("invite_codes", "code_hint")
    op.drop_constraint("uq_users_password_reset_hash", "users", type_="unique")
    op.drop_column("users", "password_reset_expires_at")
    op.drop_column("users", "password_reset_hash")
    op.drop_column("users", "disabled_at")
