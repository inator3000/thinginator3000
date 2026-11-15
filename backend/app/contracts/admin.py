"""The instance admin's account rows: backend-kit's, and what the admin may do
to each (the flags Settings → Users reads)."""

from __future__ import annotations

from inator_backend_kit import StrictResponseModel
from inator_backend_kit.admin import AdminUserOut


class AdminUserReasonsOut(StrictResponseModel):
    """Why an action is off for the row, by action; null where it is on."""

    disable: str | None = None
    delete: str | None = None
    change_admin: str | None = None
    reset_password: str | None = None


class AdminUserRowOut(AdminUserOut):
    # Disable, and Enable for a disabled account.
    can_disable: bool
    can_delete: bool
    # Make admin / Remove admin.
    can_change_admin: bool
    can_reset_password: bool
    reasons: AdminUserReasonsOut


__all__ = ["AdminUserReasonsOut", "AdminUserRowOut"]
