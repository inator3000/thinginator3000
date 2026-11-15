"""What the instance admin may do to each account (Settings → Users).

backend-kit's admin service refuses disabling or deleting one's own account
and taking the role from the last enabled admin. Thinginator adds that an
admin cannot take their own admin role away either (another admin does), and
it deletes no accounts: their workspaces and things have no one else to go
to. Each row of the users list carries the answer, so the page offers only
what the server allows and says why the rest is off.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from inator_backend_kit.admin import AdminUserOut
from inator_backend_kit.admin.errors import OwnAccount
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.contracts.admin import AdminUserReasonsOut, AdminUserRowOut
from db.models import User

OWN_ACCOUNT = "That’s you: another admin can do this"
LAST_ADMIN = "The last admin stays an enabled admin"
NO_DELETION = "Thinginator doesn’t delete accounts: disable it instead"
DISABLED = "Enable the account first"


async def enabled_admins(db: AsyncSession) -> set[str]:
    """The ids of every admin who can sign in."""

    rows = await db.execute(
        select(User.id).where(User.is_admin.is_(True), User.disabled_at.is_(None))
    )
    return {str(user_id) for user_id in rows.scalars()}


def account_row(user: AdminUserOut, *, actor_id: Any, admins: set[str]) -> AdminUserRowOut:
    """The kit's row with what ``actor_id``, an admin, may do to it."""

    own = user.id == str(actor_id)
    last_admin = user.is_admin and not user.disabled and admins <= {user.id}
    disable = OWN_ACCOUNT if own else LAST_ADMIN if last_admin else None
    change_admin = OWN_ACCOUNT if own else LAST_ADMIN if last_admin else None
    reset_password = DISABLED if user.disabled else None
    return AdminUserRowOut(
        **user.model_dump(),
        can_disable=disable is None,
        can_delete=False,
        can_change_admin=change_admin is None,
        can_reset_password=reset_password is None,
        reasons=AdminUserReasonsOut(
            disable=disable,
            delete=NO_DELETION,
            change_admin=change_admin,
            reset_password=reset_password,
        ),
    )


def refuse_own_admin_role(user_id: str, *, actor_id: Any, is_admin: bool) -> None:
    """An admin does not take their own admin role away (409 ``own_account``)."""

    try:
        own = UUID(user_id) == UUID(str(actor_id))
    except ValueError:
        own = False
    if not is_admin and own:
        raise OwnAccount("You can’t remove your own admin role; another admin can")
