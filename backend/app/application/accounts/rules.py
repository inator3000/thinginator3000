"""What the instance admin may do to each account (Settings → Users).

backend-kit's admin service refuses disabling or deleting one's own account
and taking the role from the last enabled admin. Thinginator adds that an
admin cannot take their own admin role away either (another admin does), and
it deletes no accounts: their workspaces and things have no one else to go
to. Each row the account routes answer carries what the acting admin may do
to it, so the page offers only what the server allows and says why the rest
is off.

The acting admin is an enabled admin, so the kit's last-admin refusal only
ever meets their own account, which is refused here first: a row needs no
count of the admins, and no read after the service's commit.

Each command is one call for its route: the kit's :class:`AdminService`
command (its own transaction), then the row built from its answer.
"""

from __future__ import annotations

from typing import Any
from uuid import UUID

from inator_backend_kit.admin import AdminService, AdminUserOut
from inator_backend_kit.admin.errors import OwnAccount

from app.contracts.admin import AdminUserReasonsOut, AdminUserRowOut

OWN_ACCOUNT = "That’s you: another admin can do this"
NO_DELETION = "Thinginator doesn’t delete accounts: disable it instead"
DISABLED = "Enable the account first"


def account_row(user: AdminUserOut, *, actor_id: Any) -> AdminUserRowOut:
    """The kit's row with what ``actor_id``, an enabled admin, may do to it."""

    own = user.id == str(actor_id)
    reset_password = DISABLED if user.disabled else None
    return AdminUserRowOut(
        **user.model_dump(),
        can_disable=not own,
        can_delete=False,
        can_change_admin=not own,
        can_reset_password=reset_password is None,
        reasons=AdminUserReasonsOut(
            disable=OWN_ACCOUNT if own else None,
            delete=NO_DELETION,
            change_admin=OWN_ACCOUNT if own else None,
            reset_password=reset_password,
        ),
    )


def _same_account(user_id: str, actor_id: Any) -> bool:
    try:
        return UUID(user_id) == UUID(str(actor_id))
    except ValueError:
        return False


async def list_users(service: AdminService, *, actor_id: Any) -> list[AdminUserRowOut]:
    return [account_row(user, actor_id=actor_id) for user in await service.list_users()]


async def disable_user(service: AdminService, user_id: str, *, actor_id: Any) -> AdminUserRowOut:
    user = await service.disable_user(user_id, actor_id=actor_id)
    return account_row(user, actor_id=actor_id)


async def enable_user(service: AdminService, user_id: str, *, actor_id: Any) -> AdminUserRowOut:
    return account_row(await service.enable_user(user_id), actor_id=actor_id)


async def set_admin(
    service: AdminService, user_id: str, *, is_admin: bool, actor_id: Any
) -> AdminUserRowOut:
    """Make an account an admin or take the role; not one's own (409 ``own_account``)."""

    if not is_admin and _same_account(user_id, actor_id):
        raise OwnAccount("You can’t remove your own admin role; another admin can")
    user = await service.update_user(user_id, is_admin=is_admin)
    return account_row(user, actor_id=actor_id)
