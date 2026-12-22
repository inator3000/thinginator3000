"""The user's workspaces: the kit's list, and their management (create,
rename, delete; members, roles, invites). A browser session only: an API
token acts inside one workspace and cannot manage workspaces."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends
from inator_backend_kit import StrictResponseModel, create_workspaces_router
from sqlalchemy.ext.asyncio import AsyncSession

from app import config
from app.application import errors
from app.application.workspaces import commands
from app.contracts.workspaces import (
    DefaultClassesIn,
    DefaultClassesOut,
    DefaultSearchIn,
    DefaultSearchOut,
    WorkspaceCreateIn,
    WorkspaceDeleteIn,
    WorkspaceDetailOut,
    WorkspaceHoldingOut,
    WorkspaceInviteCreatedOut,
    WorkspaceInviteCreateIn,
    WorkspaceInvitePreviewOut,
    WorkspaceItemKind,
    WorkspaceMemberOut,
    WorkspaceMemberRoleIn,
    WorkspaceSummaryOut,
    WorkspaceUpdateIn,
)
from app.infrastructure import notifications
from app.infrastructure.file_store import get_file_store
from app.infrastructure.import_archives import get_import_archives
from app.ports.files import FileStore
from app.ports.imports import ImportArchives
from app.transport.dependencies import (
    get_db,
    get_jwt_user,
    jwt_workspace_config,
    mutation_uow_factory,
)
from app.transport.http_errors import error_responses


class WorkspaceOkOut(StrictResponseModel):
    ok: bool


router = APIRouter()
router.include_router(create_workspaces_router(jwt_workspace_config))

NOT_FOUND = errors.WORKSPACE_NOT_FOUND
OWNER = errors.WORKSPACE_OWNER_REQUIRED
EDITOR = errors.WORKSPACE_EDITOR_REQUIRED


@router.post(
    "/workspaces",
    response_model=WorkspaceSummaryOut,
    status_code=201,
    tags=["workspaces"],
)
async def create_workspace(
    payload: WorkspaceCreateIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """A new shared workspace with the caller as its owner."""

    return await commands.create(
        db,
        user,
        payload.name,
        mutation_uow_factory(db),
        starter_classes=config.THING_STARTER_CLASSES,
    )


@router.get(
    "/workspaces/holding/{kind}/{item_id}",
    response_model=WorkspaceHoldingOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND),
)
async def find_holding_workspace(
    kind: WorkspaceItemKind,
    item_id: UUID,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Which of the caller's workspaces has this Thing, list or class, for a
    link opened in another one. 404 ``workspace.not_found`` when none of them
    does, whether it was deleted, never existed or belongs to a workspace the
    caller is not a member of."""

    return await commands.holding(db, user, kind, item_id)


@router.get(
    "/workspaces/{workspace_id}",
    response_model=WorkspaceDetailOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND),
)
async def get_workspace(
    workspace_id: UUID,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """The workspace's name, contents and members (its pending invites for an owner)."""

    return await commands.detail(db, user, workspace_id)


@router.patch(
    "/workspaces/{workspace_id}",
    response_model=WorkspaceSummaryOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND, OWNER),
)
async def update_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdateIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Rename the workspace, set its default currency or its warranty windows
    (``warranty_soon_days``, ``warranty_ended_days``: 0..365; its owners only)."""

    return await commands.update(db, user, workspace_id, payload, mutation_uow_factory(db))


@router.put(
    "/workspaces/{workspace_id}/default-search",
    response_model=DefaultSearchOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND, EDITOR, errors.QUERY_INVALID),
)
async def set_default_search(
    workspace_id: UUID,
    payload: DefaultSearchIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Set the query the workspace's Things page lays its search box over (its
    owners and editors). A query the workspace cannot search by is refused as
    a search is (422 ``thing.query_invalid``, with the span it is about);
    '' searches everything."""

    return await commands.set_default_search(
        db, user, workspace_id, payload, mutation_uow_factory(db)
    )


@router.put(
    "/workspaces/{workspace_id}/default-classes",
    response_model=DefaultClassesOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND, EDITOR, errors.DEFAULT_CLASS_NOT_FOUND),
)
async def set_default_classes(
    workspace_id: UUID,
    payload: DefaultClassesIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Set the workspace's default classes for new things (its owners and
    editors): every new Thing gets them, in this order,
    unless the request that makes it names its own ``class_ids``. Custom
    classes of the workspace only (422 ``settings.default_class_not_found``);
    ``[]`` for none. A class deleted leaves the list."""

    return await commands.set_default_classes(
        db, user, workspace_id, payload, mutation_uow_factory(db)
    )


@router.delete(
    "/workspaces/{workspace_id}",
    response_model=WorkspaceOkOut,
    tags=["workspaces"],
    responses=error_responses(
        NOT_FOUND,
        OWNER,
        errors.WORKSPACE_PERSONAL,
        errors.WORKSPACE_CONFIRM_MISMATCH,
        errors.WORKSPACE_IMPORT_RUNNING,
    ),
)
async def delete_workspace(
    workspace_id: UUID,
    payload: WorkspaceDeleteIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
    store: FileStore = Depends(get_file_store),
    archives: ImportArchives = Depends(get_import_archives),
):
    """Delete the workspace and everything in it, for every member (its
    owners only; not a personal workspace). ``confirm_name`` is its name,
    typed by hand."""

    await commands.delete_workspace(
        db, user, workspace_id, payload.confirm_name, mutation_uow_factory(db), store, archives
    )
    return WorkspaceOkOut(ok=True)


@router.patch(
    "/workspaces/{workspace_id}/members/{user_id}",
    response_model=WorkspaceMemberOut,
    tags=["workspaces"],
    responses=error_responses(
        NOT_FOUND,
        OWNER,
        errors.WORKSPACE_MEMBER_NOT_FOUND,
        errors.WORKSPACE_PERSONAL,
        errors.WORKSPACE_LAST_OWNER,
    ),
)
async def set_member_role(
    workspace_id: UUID,
    user_id: UUID,
    payload: WorkspaceMemberRoleIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Change a member's role (its owners only). The last owner stays an owner."""

    return await commands.set_role(
        db, user, workspace_id, user_id, payload.role.value, mutation_uow_factory(db)
    )


@router.delete(
    "/workspaces/{workspace_id}/members/{user_id}",
    response_model=WorkspaceOkOut,
    tags=["workspaces"],
    responses=error_responses(
        NOT_FOUND,
        OWNER,
        errors.WORKSPACE_MEMBER_NOT_FOUND,
        errors.WORKSPACE_PERSONAL,
        errors.WORKSPACE_LAST_OWNER,
    ),
)
async def remove_member(
    workspace_id: UUID,
    user_id: UUID,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Remove a member (an owner), or leave (the caller's own id). The last
    owner cannot leave; a personal workspace's owner neither."""

    await commands.remove_member(
        db,
        user,
        workspace_id,
        user_id,
        mutation_uow_factory(db),
        forget_notifications=notifications.notifier().forget,
    )
    return WorkspaceOkOut(ok=True)


@router.post(
    "/workspaces/{workspace_id}/invites",
    response_model=WorkspaceInviteCreatedOut,
    status_code=201,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND, OWNER),
)
async def create_invite(
    workspace_id: UUID,
    payload: WorkspaceInviteCreateIn,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """A link for one account to join as an editor or a viewer (its owners
    only). ``code`` is shown once."""

    return await commands.create_invite(db, user, workspace_id, payload, mutation_uow_factory(db))


@router.delete(
    "/workspaces/{workspace_id}/invites/{invite_id}",
    response_model=WorkspaceOkOut,
    tags=["workspaces"],
    responses=error_responses(NOT_FOUND, OWNER, errors.WORKSPACE_INVITE_NOT_FOUND),
)
async def revoke_invite(
    workspace_id: UUID,
    invite_id: UUID,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Revoke a pending invite (its owners only)."""

    await commands.revoke_invite(db, user, workspace_id, invite_id, mutation_uow_factory(db))
    return WorkspaceOkOut(ok=True)


@router.get(
    "/workspace-invites/{code}",
    response_model=WorkspaceInvitePreviewOut,
    tags=["workspaces"],
    responses=error_responses(errors.WORKSPACE_INVITE_NOT_FOUND),
)
async def preview_invite(
    code: str,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """What a pending invite is for: the workspace's name and the role."""

    return await commands.preview_invite(db, user, code)


@router.post(
    "/workspace-invites/{code}/accept",
    response_model=WorkspaceSummaryOut,
    tags=["workspaces"],
    responses=error_responses(errors.WORKSPACE_INVITE_NOT_FOUND, errors.WORKSPACE_ALREADY_MEMBER),
)
async def accept_invite(
    code: str,
    user: Any = Depends(get_jwt_user),
    db: AsyncSession = Depends(get_db),
):
    """Join the invite's workspace; the invite is used up."""

    return await commands.accept_invite(db, user, code, mutation_uow_factory(db))
