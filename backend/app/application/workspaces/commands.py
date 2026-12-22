"""The user's workspaces: create, rename, delete; members, their roles and
invites.

Who may do what (the conservative reading of the existing roles):

- every member reads a workspace's name, contents and members;
- its owners rename it, set its default currency and warranty windows,
  change roles, remove
  members, make and revoke invites, and delete it;
- any member leaves it (removes their own membership), except the last
  owner, and except the owner of a personal workspace, who also cannot be
  removed or demoted: a personal workspace stays with its owner;
- a personal workspace cannot be deleted;
- each row of the members list says what the caller may do to that member
  and why not (``member_permissions``); nobody removes their own row there,
  leaving is the workspace's Leave;
- an invite makes an editor or a viewer, never an owner, and is used once,
  by an account that is already signed in; the open invites an owner made
  are revoked when they stop being one (demoted, removed, or gone by their
  own choice), and let no one in while their account is disabled.

A workspace the user is not a member of answers 404, as one that never
existed.
"""

from __future__ import annotations

import hashlib
import secrets
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import anyio
from inator_backend_kit.avatars import avatar_urls
from sqlalchemy import delete, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors, thing_query
from app.application.classes import starter
from app.application.files.cleanup import remove_stored
from app.application.imports.preview import is_active
from app.application.settings import workspace_defaults
from app.application.settings.commands import default_search
from app.contracts.workspaces import (
    DefaultClassesIn,
    DefaultClassesOut,
    DefaultSearchIn,
    DefaultSearchOut,
    WorkspaceContentsOut,
    WorkspaceDetailOut,
    WorkspaceHoldingOut,
    WorkspaceInviteCreatedOut,
    WorkspaceInviteCreateIn,
    WorkspaceInviteOut,
    WorkspaceInvitePreviewOut,
    WorkspaceItemKind,
    WorkspaceMemberOut,
    WorkspaceMemberReasonsOut,
    WorkspaceSummaryOut,
    WorkspaceUpdateIn,
)
from app.ports.files import FileStore
from app.ports.imports import ImportArchives
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ApiToken,
    BrowserSession,
    Thing,
    ThingClass,
    ThingFile,
    ThingImport,
    ThingList,
    User,
    UserAvatar,
    Workspace,
    WorkspaceInvite,
    WorkspaceMembership,
)

OWNER = "owner"
EDITOR = "editor"
INVITE_CODE_BYTES = 24


def _now() -> datetime:
    return datetime.now(UTC)


def _hash_code(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


def _aware(value: datetime | None) -> datetime | None:
    # SQLite hands back naive datetimes; they were written in UTC.
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


@dataclass(frozen=True)
class Membership:
    workspace: Workspace
    membership: WorkspaceMembership

    @property
    def is_owner(self) -> bool:
        return self.membership.role == OWNER


async def _membership(
    db: AsyncSession, user: Any, workspace_id: UUID, *, for_update: bool = False
) -> Membership:
    statement = (
        select(Workspace, WorkspaceMembership)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(Workspace.id == workspace_id, WorkspaceMembership.user_id == user.id)
    )
    if for_update:
        statement = statement.with_for_update()
    row = (await db.execute(statement)).first()
    if row is None:
        raise errors.workspace_not_found()
    return Membership(workspace=row[0], membership=row[1])


def _require_owner(found: Membership) -> None:
    if not found.is_owner:
        raise errors.workspace_owner_required()


def summary(workspace: Workspace, membership: WorkspaceMembership) -> WorkspaceSummaryOut:
    return WorkspaceSummaryOut(
        id=str(workspace.id), name=workspace.name, kind=workspace.kind, role=membership.role
    )


_ITEM_MODELS = {
    WorkspaceItemKind.THING: Thing,
    WorkspaceItemKind.LIST: ThingList,
    WorkspaceItemKind.CLASS: ThingClass,
}


async def holding(
    db: AsyncSession, user: Any, kind: WorkspaceItemKind, item_id: UUID
) -> WorkspaceHoldingOut:
    """Which of the user's workspaces has this Thing, list or class. One read
    joined to their memberships: what is in someone else's workspace answers
    404, as what never existed."""

    model = _ITEM_MODELS[kind]
    found = (
        await db.execute(
            select(model.workspace_id)
            .join(WorkspaceMembership, WorkspaceMembership.workspace_id == model.workspace_id)
            .where(model.id == item_id, WorkspaceMembership.user_id == user.id)
        )
    ).scalar_one_or_none()
    if found is None:
        raise errors.workspace_not_found()
    return WorkspaceHoldingOut(workspace_id=found)


async def _owner_count(db: AsyncSession, workspace_id: UUID) -> int:
    return (
        await db.execute(
            select(func.count())
            .select_from(WorkspaceMembership)
            .where(
                WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.role == OWNER
            )
        )
    ).scalar_one()


async def _contents(db: AsyncSession, workspace_id: UUID) -> WorkspaceContentsOut:
    things = (
        await db.execute(select(func.count()).where(Thing.workspace_id == workspace_id))
    ).scalar_one()
    classes = (
        await db.execute(
            select(func.count())
            .select_from(ThingClass)
            .where(ThingClass.workspace_id == workspace_id)
        )
    ).scalar_one()
    files = (
        await db.execute(
            select(ThingFile.role, func.count(), func.coalesce(func.sum(ThingFile.size_bytes), 0))
            .where(ThingFile.workspace_id == workspace_id)
            .group_by(ThingFile.role)
        )
    ).all()
    by_role = {role: (count, size) for role, count, size in files}
    return WorkspaceContentsOut(
        things=things,
        classes=classes,
        photos=by_role.get("photo", (0, 0))[0],
        documents=by_role.get("document", (0, 0))[0],
        file_bytes=int(sum(size for _count, size in by_role.values())),
    )


def _leave_blocked(found: Membership, owners: int, user: Any) -> str | None:
    if found.workspace.personal_owner_user_id == user.id:
        return "personal"
    if found.is_owner and owners <= 1:
        return "last_owner"
    return None


YOURSELF = "That’s you: leave from General"
REMOVE_OWNER_ONLY = "Only an owner removes members"
ROLE_OWNER_ONLY = "Only an owner changes roles"
THEIR_PERSONAL = "It’s their personal workspace: it stays theirs"
YOUR_PERSONAL = "Your personal workspace stays yours"
LAST_OWNER = "The only owner stays an owner: make another member an owner first"


def member_permissions(
    *, caller_is_owner: bool, you: bool, personal_owner: bool, owner: bool, owners: int
) -> tuple[bool, bool, WorkspaceMemberReasonsOut]:
    """What the caller may do to a member: remove them, change their role,
    and why not (the refusals ``remove_member`` and ``set_role`` answer)."""

    last_owner = owner and owners <= 1
    if you:
        remove = YOURSELF
    elif not caller_is_owner:
        remove = REMOVE_OWNER_ONLY
    elif personal_owner:
        remove = THEIR_PERSONAL
    elif last_owner:
        remove = LAST_OWNER
    else:
        remove = None
    if not caller_is_owner:
        change_role = ROLE_OWNER_ONLY
    elif personal_owner:
        change_role = YOUR_PERSONAL if you else THEIR_PERSONAL
    elif last_owner:
        change_role = LAST_OWNER
    else:
        change_role = None
    reasons = WorkspaceMemberReasonsOut(remove=remove, change_role=change_role)
    return remove is None, change_role is None, reasons


async def _last_seen(db: AsyncSession, user_ids: list[UUID]) -> dict[UUID, datetime]:
    """Per user, the latest browser-session activity or API-token use."""

    seen: dict[UUID, datetime] = {}
    for column, owner in (
        (BrowserSession.updated_at, BrowserSession.user_id),
        (ApiToken.last_used_at, ApiToken.user_id),
    ):
        rows = await db.execute(
            select(owner, func.max(column)).where(owner.in_(user_ids)).group_by(owner)
        )
        for user_id, when in rows:
            when = _aware(when)
            if when is not None and (user_id not in seen or when > seen[user_id]):
                seen[user_id] = when
    return seen


def _member_out(
    membership: WorkspaceMembership,
    username: str,
    *,
    caller: Membership,
    user: Any,
    owners: int,
    seen: dict[UUID, datetime],
    avatars: dict[UUID, str],
) -> WorkspaceMemberOut:
    you = membership.user_id == user.id
    personal_owner = membership.user_id == caller.workspace.personal_owner_user_id
    can_remove, can_change_role, reasons = member_permissions(
        caller_is_owner=caller.is_owner,
        you=you,
        personal_owner=personal_owner,
        owner=membership.role == OWNER,
        owners=owners,
    )
    return WorkspaceMemberOut(
        user_id=str(membership.user_id),
        username=username,
        role=membership.role,
        joined_at=_aware(membership.created_at),
        last_seen=seen.get(membership.user_id),
        avatar=avatars.get(membership.user_id),
        you=you,
        personal_owner=personal_owner,
        can_remove=can_remove,
        can_change_role=can_change_role,
        reasons=reasons,
    )


def _invite_out(invite: WorkspaceInvite, creator: str | None) -> WorkspaceInviteOut:
    return WorkspaceInviteOut(
        id=str(invite.id),
        role=invite.role,
        note=invite.note,
        created_at=_aware(invite.created_at),
        expires_at=_aware(invite.expires_at),
        created_by=creator,
    )


async def detail(db: AsyncSession, user: Any, workspace_id: UUID) -> WorkspaceDetailOut:
    found = await _membership(db, user, workspace_id)
    workspace = found.workspace
    member_rows = (
        await db.execute(
            select(WorkspaceMembership, User.username)
            .join(User, User.id == WorkspaceMembership.user_id)
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at.asc(), User.username.asc())
        )
    ).all()
    owners = sum(1 for membership, _name in member_rows if membership.role == OWNER)
    member_ids = [membership.user_id for membership, _name in member_rows]
    seen = await _last_seen(db, member_ids)
    avatars = await avatar_urls(db, UserAvatar, member_ids)
    members = [
        _member_out(
            membership,
            username,
            caller=found,
            user=user,
            owners=owners,
            seen=seen,
            avatars=avatars,
        )
        for membership, username in member_rows
    ]
    invites: list[WorkspaceInviteOut] = []
    if found.is_owner:
        now = _now()
        rows = (
            await db.execute(
                select(WorkspaceInvite, User.username)
                .outerjoin(User, User.id == WorkspaceInvite.created_by_user_id)
                .where(
                    WorkspaceInvite.workspace_id == workspace_id,
                    WorkspaceInvite.used_at.is_(None),
                    WorkspaceInvite.revoked_at.is_(None),
                )
                .order_by(WorkspaceInvite.created_at.asc())
            )
        ).all()
        invites = [
            _invite_out(invite, creator)
            for invite, creator in rows
            if _aware(invite.expires_at) > now
        ]
    if workspace.kind == "personal":
        delete_blocked = "personal"
    elif not found.is_owner:
        delete_blocked = "not_owner"
    else:
        delete_blocked = None
    return WorkspaceDetailOut(
        id=str(workspace.id),
        name=workspace.name,
        kind=workspace.kind,
        role=found.membership.role,
        default_currency=workspace.default_currency,
        warranty_soon_days=workspace.warranty_soon_days,
        warranty_ended_days=workspace.warranty_ended_days,
        default_search=default_search(workspace),
        default_classes=[
            {"id": cls.id, "name": cls.name}
            for cls in await workspace_defaults.default_classes(db, workspace_id)
        ],
        created_at=_aware(workspace.created_at),
        contents=await _contents(db, workspace_id),
        members=members,
        invites=invites,
        leave_blocked=_leave_blocked(found, owners, user),
        delete_blocked=delete_blocked,
    )


async def create(
    db: AsyncSession,
    user: Any,
    name: str,
    uow_factory: UnitOfWorkFactory,
    *,
    starter_classes: bool = False,
) -> WorkspaceSummaryOut:
    """A shared workspace with the user as its owner, and the starter classes
    with ``starter_classes``."""

    async with uow_factory() as uow:
        workspace = Workspace(name=name, kind="shared", personal_owner_user_id=None)
        db.add(workspace)
        await db.flush()
        membership = WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role=OWNER)
        db.add(membership)
        await db.flush()
        await starter.seed(db, workspace.id, enabled=starter_classes)
        result = summary(workspace, membership)
        await uow.commit()
        return result


async def update(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    payload: WorkspaceUpdateIn,
    uow_factory: UnitOfWorkFactory,
) -> WorkspaceSummaryOut:
    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        _require_owner(found)
        if payload.name is not None:
            found.workspace.name = payload.name
        if payload.default_currency is not None:
            found.workspace.default_currency = payload.default_currency
        if payload.warranty_soon_days is not None:
            found.workspace.warranty_soon_days = payload.warranty_soon_days
        if payload.warranty_ended_days is not None:
            found.workspace.warranty_ended_days = payload.warranty_ended_days
        await db.flush()
        result = summary(found.workspace, found.membership)
        await uow.commit()
        return result


async def set_default_search(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    payload: DefaultSearchIn,
    uow_factory: UnitOfWorkFactory,
) -> DefaultSearchOut:
    """Its owners and editors, who search and change its Things, set the query
    the Things page lays its search box over. It is read as a search is, so
    one the workspace could not search by is refused with the search's
    ``thing.query_invalid`` and span."""

    text = payload.default_search.strip()
    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        if found.membership.role not in (OWNER, EDITOR):
            raise errors.workspace_editor_required()
        try:
            await thing_query.condition(db, workspace_id, text)
        except thing_query.QueryError as error:
            raise errors.query_invalid(error.message, error.start, error.end) from None
        found.workspace.default_search = text
        await db.flush()
        await uow.commit()
        return DefaultSearchOut(default_search=text)


async def set_default_classes(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    payload: DefaultClassesIn,
    uow_factory: UnitOfWorkFactory,
) -> DefaultClassesOut:
    """Its owners and editors, who add its Things, set the classes every new
    Thing gets: custom classes of the workspace, in order
    (422 ``settings.default_class_not_found`` for any other)."""

    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        if found.membership.role not in (OWNER, EDITOR):
            raise errors.workspace_editor_required()
        await workspace_defaults.set_default_classes(db, workspace_id, payload.class_ids)
        classes = await workspace_defaults.default_classes(db, workspace_id)
        await uow.commit()
        return DefaultClassesOut(
            default_classes=[{"id": cls.id, "name": cls.name} for cls in classes]
        )


async def delete_workspace(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    confirm_name: str,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
    archives: ImportArchives,
) -> None:
    """Deletes the workspace with everything in it, for every member; then
    its files and import archives on disk, once the delete committed."""

    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        _require_owner(found)
        if found.workspace.kind == "personal":
            raise errors.workspace_personal()
        if confirm_name != found.workspace.name:
            raise errors.workspace_confirm_mismatch()
        # The import rows locked, as `start_import` locks them to move a job
        # from ready to queued: a start cannot commit between this check and
        # the delete, whose cascade would take a queued job with it. Active as
        # the imports API says it: a job whose last lease ran out has failed.
        jobs = (
            await db.execute(
                select(ThingImport)
                .where(ThingImport.workspace_id == workspace_id)
                .with_for_update()
            )
        ).scalars()
        if any(is_active(job) for job in jobs):
            raise errors.workspace_import_running()
        file_ids = list(
            (await db.execute(select(ThingFile.id).where(ThingFile.workspace_id == workspace_id)))
            .scalars()
            .all()
        )
        import_ids = list(
            (
                await db.execute(
                    select(ThingImport.id).where(ThingImport.workspace_id == workspace_id)
                )
            )
            .scalars()
            .all()
        )
        # The database takes the rest with it (every workspace-owned row
        # cascades); users whose default it was get none (SET NULL).
        await db.execute(delete(Workspace).where(Workspace.id == workspace_id))
        await uow.commit()
    await remove_stored(store, workspace_id, file_ids)
    if import_ids:

        def remove_archives() -> None:
            for import_id in import_ids:
                archives.remove(workspace_id, import_id)

        with anyio.CancelScope(shield=True):
            await anyio.to_thread.run_sync(remove_archives)


async def set_role(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    member_id: UUID,
    role: str,
    uow_factory: UnitOfWorkFactory,
) -> WorkspaceMemberOut:
    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        _require_owner(found)
        target = await _member(db, workspace_id, member_id)
        if target.role != role:
            if member_id == found.workspace.personal_owner_user_id:
                raise errors.workspace_personal()
            if target.role == OWNER and await _owner_count(db, workspace_id) <= 1:
                raise errors.workspace_last_owner()
            if target.role == OWNER:
                await revoke_open_invites(db, member_id, workspace_id)
            target.role = role
            await db.flush()
        username = (
            await db.execute(select(User.username).where(User.id == member_id))
        ).scalar_one()
        # The caller's own row (the same membership object) answers for the
        # role they have now.
        result = _member_out(
            target,
            username,
            caller=found,
            user=user,
            owners=await _owner_count(db, workspace_id),
            seen=await _last_seen(db, [member_id]),
            avatars=await avatar_urls(db, UserAvatar, [member_id]),
        )
        await uow.commit()
        return result


async def _member(db: AsyncSession, workspace_id: UUID, member_id: UUID) -> WorkspaceMembership:
    target = (
        await db.execute(
            select(WorkspaceMembership)
            .where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == member_id,
            )
            .with_for_update()
        )
    ).scalar_one_or_none()
    if target is None:
        raise errors.workspace_member_not_found()
    return target


async def remove_member(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    member_id: UUID,
    uow_factory: UnitOfWorkFactory,
    forget_notifications: Callable[[AsyncSession, UUID, UUID], Awaitable[Any]] | None = None,
) -> None:
    """An owner removes a member; a member removes themselves (leaves).
    Their API tokens for the workspace go with the membership, and so do
    their notifications about it (``forget_notifications(db, member,
    workspace)``): a former member keeps no names from it. The open invites
    they made are revoked: none of them lets anyone in, themselves included."""

    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id, for_update=True)
        if member_id != user.id:
            _require_owner(found)
        target = await _member(db, workspace_id, member_id)
        if member_id == found.workspace.personal_owner_user_id:
            raise errors.workspace_personal()
        if target.role == OWNER and await _owner_count(db, workspace_id) <= 1:
            raise errors.workspace_last_owner()
        await db.execute(
            delete(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == member_id,
            )
        )
        await revoke_open_invites(db, member_id, workspace_id)
        # The workspace was the member's default: they get their own back.
        await db.execute(
            User.__table__.update()
            .where(User.id == member_id, User.default_workspace_id == workspace_id)
            .values(default_workspace_id=None)
        )
        if forget_notifications is not None:
            await forget_notifications(db, member_id, workspace_id)
        await uow.commit()


async def create_invite(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    payload: WorkspaceInviteCreateIn,
    uow_factory: UnitOfWorkFactory,
) -> WorkspaceInviteCreatedOut:
    async with uow_factory() as uow:
        # Under the lock a removal or a demotion takes: an invite made at that
        # moment is either revoked with the others or refused.
        found = await _membership(db, user, workspace_id, for_update=True)
        _require_owner(found)
        code = secrets.token_urlsafe(INVITE_CODE_BYTES)
        invite = WorkspaceInvite(
            workspace_id=workspace_id,
            code_hash=_hash_code(code),
            role=payload.role.value,
            note=payload.note,
            created_by_user_id=user.id,
            created_at=_now(),
            expires_at=_now() + timedelta(days=payload.expires_in_days),
        )
        db.add(invite)
        await db.flush()
        result = WorkspaceInviteCreatedOut(
            **_invite_out(invite, user.username).model_dump(), code=code
        )
        await uow.commit()
        return result


async def revoke_invite(
    db: AsyncSession,
    user: Any,
    workspace_id: UUID,
    invite_id: UUID,
    uow_factory: UnitOfWorkFactory,
) -> None:
    async with uow_factory() as uow:
        found = await _membership(db, user, workspace_id)
        _require_owner(found)
        invite = (
            await db.execute(
                select(WorkspaceInvite)
                .where(
                    WorkspaceInvite.id == invite_id,
                    WorkspaceInvite.workspace_id == workspace_id,
                    WorkspaceInvite.used_at.is_(None),
                    WorkspaceInvite.revoked_at.is_(None),
                )
                .with_for_update()
            )
        ).scalar_one_or_none()
        if invite is None:
            raise errors.workspace_invite_not_found()
        invite.revoked_at = _now()
        await db.flush()
        await uow.commit()


async def revoke_open_invites(
    db: AsyncSession, maker_id: UUID, workspace_id: UUID | None = None
) -> None:
    """Revoke the open invites an account made to the workspace, or to every
    workspace when the account is disabled, in the caller's transaction."""

    statement = (
        WorkspaceInvite.__table__.update()
        .where(
            WorkspaceInvite.created_by_user_id == maker_id,
            WorkspaceInvite.used_at.is_(None),
            WorkspaceInvite.revoked_at.is_(None),
        )
        .values(revoked_at=_now())
    )
    if workspace_id is not None:
        statement = statement.where(WorkspaceInvite.workspace_id == workspace_id)
    await db.execute(statement)


async def _pending_invite(
    db: AsyncSession, code: str, *, for_update: bool = False
) -> WorkspaceInvite:
    """The open invite of this code. One whose maker's account is disabled is
    none: it speaks for them."""

    statement = select(WorkspaceInvite).where(
        WorkspaceInvite.code_hash == _hash_code(code),
        WorkspaceInvite.used_at.is_(None),
        WorkspaceInvite.revoked_at.is_(None),
        ~exists().where(
            User.id == WorkspaceInvite.created_by_user_id, User.disabled_at.is_not(None)
        ),
    )
    if for_update:
        statement = statement.with_for_update()
    invite = (await db.execute(statement)).scalar_one_or_none()
    if invite is None or _aware(invite.expires_at) <= _now():
        raise errors.workspace_invite_not_found()
    return invite


async def preview_invite(db: AsyncSession, user: Any, code: str) -> WorkspaceInvitePreviewOut:
    invite = await _pending_invite(db, code)
    workspace_name = (
        await db.execute(select(Workspace.name).where(Workspace.id == invite.workspace_id))
    ).scalar_one()
    inviter = None
    if invite.created_by_user_id is not None:
        inviter = (
            await db.execute(select(User.username).where(User.id == invite.created_by_user_id))
        ).scalar_one_or_none()
    member = (
        await db.execute(
            select(WorkspaceMembership.user_id).where(
                WorkspaceMembership.workspace_id == invite.workspace_id,
                WorkspaceMembership.user_id == user.id,
            )
        )
    ).scalar_one_or_none()
    return WorkspaceInvitePreviewOut(
        workspace_name=workspace_name,
        role=invite.role,
        invited_by=inviter,
        expires_at=_aware(invite.expires_at),
        already_member=member is not None,
    )


async def accept_invite(
    db: AsyncSession, user: Any, code: str, uow_factory: UnitOfWorkFactory
) -> WorkspaceSummaryOut:
    """Joins the invite's workspace in its role; the invite is used up. A
    member already in it keeps the invite unused."""

    async with uow_factory() as uow:
        # The workspace first, then the invite: the order a removal takes them
        # in. The new membership needs this lock on the workspace anyway.
        await db.execute(
            select(Workspace.id)
            .where(
                Workspace.id.in_(
                    select(WorkspaceInvite.workspace_id).where(
                        WorkspaceInvite.code_hash == _hash_code(code)
                    )
                )
            )
            .with_for_update(read=True, key_share=True)
        )
        invite = await _pending_invite(db, code, for_update=True)
        existing = (
            await db.execute(
                select(WorkspaceMembership.user_id).where(
                    WorkspaceMembership.workspace_id == invite.workspace_id,
                    WorkspaceMembership.user_id == user.id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            raise errors.workspace_already_member()
        membership = WorkspaceMembership(
            workspace_id=invite.workspace_id, user_id=user.id, role=invite.role
        )
        db.add(membership)
        invite.used_at = _now()
        invite.used_by_user_id = user.id
        await db.flush()
        workspace = (
            await db.execute(select(Workspace).where(Workspace.id == invite.workspace_id))
        ).scalar_one()
        result = summary(workspace, membership)
        await uow.commit()
        return result
