"""``/admin``: backend-kit's admin router with Thinginator's account rules.

The routes that answer account rows (the list, disable, enable, the admin
role) are Thinginator's here: each is one call into
``app/application/accounts/rules.py``, which runs the kit's
:class:`AdminService` command (its refusals and transaction unchanged) and
says on each row what the admin may do to it. The password reset, the delete
and the instance settings are the kit's routes as they are.

Until backend-kit's admin answers the row flags itself, the kit's four routes
are taken out of its router; one it no longer has fails the app at start
instead of leaving the kit's next to Thinginator's.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.routing import APIRoute
from inator_backend_kit import (
    DependencyErrorResponse,
    application_error_responses,
    declare_dependency_error_responses,
)
from inator_backend_kit.admin import (
    ADMIN_ERROR_CATALOG,
    ADMIN_REQUIRED,
    LAST_ADMIN,
    OWN_ACCOUNT,
    USER_NOT_FOUND,
    AdminConfig,
    AdminService,
    AdminUserPatch,
    create_admin_router,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.accounts import rules
from app.contracts.admin import AdminUserRowOut

# The kit's routes these replace: (path, method).
_REPLACED = {
    ("/admin/users", "GET"),
    ("/admin/users/{user_id}/disable", "POST"),
    ("/admin/users/{user_id}/enable", "POST"),
    ("/admin/users/{user_id}", "PATCH"),
}


def _refusals(*codes: str) -> dict[int | str, dict[str, Any]]:
    return application_error_responses(ADMIN_ERROR_CATALOG, *codes)


def _without_replaced(kit: APIRouter) -> APIRouter:
    found = {
        (route.path, method)
        for route in kit.routes
        if isinstance(route, APIRoute)
        for method in route.methods
    }
    missing = _REPLACED - found
    if missing:
        raise RuntimeError(f"backend-kit's admin router no longer has {sorted(missing)}")
    kit.routes = [
        route
        for route in kit.routes
        if not (
            isinstance(route, APIRoute)
            and any((route.path, method) in _REPLACED for method in route.methods)
        )
    ]
    return kit


def create_router(cfg: AdminConfig) -> APIRouter:
    """The kit's admin router for ``cfg``, its account-row routes Thinginator's."""

    router = APIRouter()

    async def require_admin(user: Any = Depends(cfg.get_current_user)) -> Any:
        if not getattr(user, "is_admin", False):
            raise HTTPException(
                403, {"code": ADMIN_REQUIRED, "message": "Only an admin may do this"}
            )
        return user

    declare_dependency_error_responses(
        require_admin,
        DependencyErrorResponse(403, "The caller is not an admin", codes=(ADMIN_REQUIRED,)),
    )

    def service(db: AsyncSession = Depends(cfg.get_db)) -> AdminService:
        return AdminService.for_session(cfg, db)

    @router.get("/admin/users", response_model=list[AdminUserRowOut], tags=["admin"])
    async def list_users(
        admin: Any = Depends(require_admin),
        accounts: AdminService = Depends(service),
    ) -> list[AdminUserRowOut]:
        return await rules.list_users(accounts, actor_id=admin.id)

    @router.post(
        "/admin/users/{user_id}/disable",
        response_model=AdminUserRowOut,
        tags=["admin"],
        responses=_refusals(USER_NOT_FOUND, LAST_ADMIN, OWN_ACCOUNT),
    )
    async def disable_user(
        user_id: str,
        admin: Any = Depends(require_admin),
        accounts: AdminService = Depends(service),
    ) -> AdminUserRowOut:
        return await rules.disable_user(accounts, user_id, actor_id=admin.id)

    @router.post(
        "/admin/users/{user_id}/enable",
        response_model=AdminUserRowOut,
        tags=["admin"],
        responses=_refusals(USER_NOT_FOUND),
    )
    async def enable_user(
        user_id: str,
        admin: Any = Depends(require_admin),
        accounts: AdminService = Depends(service),
    ) -> AdminUserRowOut:
        return await rules.enable_user(accounts, user_id, actor_id=admin.id)

    @router.patch(
        "/admin/users/{user_id}",
        response_model=AdminUserRowOut,
        tags=["admin"],
        responses=_refusals(USER_NOT_FOUND, LAST_ADMIN, OWN_ACCOUNT),
    )
    async def update_user(
        user_id: str,
        payload: AdminUserPatch,
        admin: Any = Depends(require_admin),
        accounts: AdminService = Depends(service),
    ) -> AdminUserRowOut:
        """Make an account an admin or take the role (not one's own)."""

        return await rules.set_admin(
            accounts, user_id, is_admin=payload.is_admin, actor_id=admin.id
        )

    router.include_router(_without_replaced(create_admin_router(cfg)))
    return router


__all__ = ["create_router"]
