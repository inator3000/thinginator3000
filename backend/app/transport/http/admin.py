"""``/admin``: backend-kit's admin router with Thinginator's account rules.

The routes that answer account rows (the list, disable, enable, the admin
role) are Thinginator's here: each row says what the admin may do to it
(``app/application/accounts/rules.py``), and the admin role refuses the
caller's own demotion. They call the kit's :class:`AdminService`, so its own
refusals (``last_admin``, ``own_account``) and its transaction are unchanged.
The password reset, the delete and the instance settings are the kit's routes
as they are.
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


def create_router(cfg: AdminConfig) -> APIRouter:
    """The kit's admin router for ``cfg``, its account-row routes Thinginator's."""

    kit = create_admin_router(cfg)
    kit.routes = [
        route
        for route in kit.routes
        if not (
            isinstance(route, APIRoute)
            and any((route.path, method) in _REPLACED for method in route.methods)
        )
    ]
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

    async def rows(db: AsyncSession, actor_id: Any, *users: Any) -> list[AdminUserRowOut]:
        admins = await rules.enabled_admins(db)
        return [rules.account_row(user, actor_id=actor_id, admins=admins) for user in users]

    @router.get("/admin/users", response_model=list[AdminUserRowOut], tags=["admin"])
    async def list_users(
        admin: Any = Depends(require_admin),
        db: AsyncSession = Depends(cfg.get_db),
    ) -> list[AdminUserRowOut]:
        actor_id = admin.id
        users = await AdminService.for_session(cfg, db).list_users()
        return await rows(db, actor_id, *users)

    @router.post(
        "/admin/users/{user_id}/disable",
        response_model=AdminUserRowOut,
        tags=["admin"],
        responses=_refusals(USER_NOT_FOUND, LAST_ADMIN, OWN_ACCOUNT),
    )
    async def disable_user(
        user_id: str,
        admin: Any = Depends(require_admin),
        db: AsyncSession = Depends(cfg.get_db),
    ) -> AdminUserRowOut:
        actor_id = admin.id
        user = await AdminService.for_session(cfg, db).disable_user(user_id, actor_id=actor_id)
        return (await rows(db, actor_id, user))[0]

    @router.post(
        "/admin/users/{user_id}/enable",
        response_model=AdminUserRowOut,
        tags=["admin"],
        responses=_refusals(USER_NOT_FOUND),
    )
    async def enable_user(
        user_id: str,
        admin: Any = Depends(require_admin),
        db: AsyncSession = Depends(cfg.get_db),
    ) -> AdminUserRowOut:
        actor_id = admin.id
        user = await AdminService.for_session(cfg, db).enable_user(user_id)
        return (await rows(db, actor_id, user))[0]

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
        db: AsyncSession = Depends(cfg.get_db),
    ) -> AdminUserRowOut:
        """Make an account an admin or take the role (not one's own)."""

        actor_id = admin.id
        rules.refuse_own_admin_role(user_id, actor_id=actor_id, is_admin=payload.is_admin)
        user = await AdminService.for_session(cfg, db).update_user(
            user_id, is_admin=payload.is_admin
        )
        return (await rows(db, actor_id, user))[0]

    router.include_router(kit)
    return router


__all__ = ["create_router"]
