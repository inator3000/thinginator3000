"""What the instance admin may do to each account (Settings → Users).

backend-kit's admin answers every account row with what the acting admin
may do to it and why not: not one's own account (disable, delete, the admin
role: another admin does), not the last enabled admin, no reset code for a
disabled account, and no deletion without ``delete_user_fn``. Thinginator
deletes no accounts (their workspaces and things have no one else to go
to), and says so in its own words; the rest are the kit's.
"""

from __future__ import annotations

from inator_backend_kit.admin import AdminUserRowOut

NO_DELETION = "Thinginator doesn’t delete accounts: disable it instead"


def account_row(row: AdminUserRowOut, _admin_id: str) -> AdminUserRowOut:
    """The kit's row with Thinginator's reason for keeping every account
    (the kit turns Delete off by it, as it does for its own reasons)."""

    return row.model_copy(
        update={"reasons": row.reasons.model_copy(update={"delete": NO_DELETION})}
    )


__all__ = ["NO_DELETION", "account_row"]
