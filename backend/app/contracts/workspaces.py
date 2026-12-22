"""Request and response schemas of the workspace management routes."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
)
from pydantic import BeforeValidator, Field

from app.contracts.classes import ClassRefOut
from app.contracts.query_text import QueryText
from app.contracts.things import CurrencyCode

WORKSPACE_NAME_MAX_LENGTH = 80
INVITE_NOTE_MAX_LENGTH = 128
INVITE_DAYS_MAX = 30
WARRANTY_WINDOW_DAYS_MAX = 365

WorkspaceName = Annotated[
    str,
    bounded_string(
        min_length=1,
        max_length=WORKSPACE_NAME_MAX_LENGTH,
        strip_whitespace=True,
        single_line=True,
    ),
]


def _blank_to_none(value: object) -> object:
    return None if isinstance(value, str) and not value.strip() else value


InviteNote = Annotated[
    Annotated[
        str,
        bounded_string(max_length=INVITE_NOTE_MAX_LENGTH, strip_whitespace=True, single_line=True),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


class WorkspaceRoleName(StrEnum):
    OWNER = "owner"
    EDITOR = "editor"
    VIEWER = "viewer"


class WorkspaceInviteRole(StrEnum):
    """An invite makes an editor or a viewer; an owner promotes them after."""

    EDITOR = "editor"
    VIEWER = "viewer"


class WorkspaceCreateIn(StrictRequestModel):
    name: WorkspaceName


# Days a warranty window reaches: before an end ("ends soon"), or after one.
WarrantyWindowDays = Annotated[int, Field(ge=0, le=WARRANTY_WINDOW_DAYS_MAX)]


class WorkspaceUpdateIn(StrictRequestModel):
    name: WorkspaceName | None = None
    default_currency: CurrencyCode | None = None
    warranty_soon_days: WarrantyWindowDays | None = None
    warranty_ended_days: WarrantyWindowDays | None = None


class WorkspaceDeleteIn(StrictRequestModel):
    # The workspace's name, typed by hand: the delete takes everything in it.
    confirm_name: str = Field(max_length=200)


class WorkspaceMemberRoleIn(StrictRequestModel):
    role: WorkspaceRoleName


class WorkspaceInviteCreateIn(StrictRequestModel):
    role: WorkspaceInviteRole = WorkspaceInviteRole.EDITOR
    note: InviteNote = None
    expires_in_days: int = Field(default=7, ge=1, le=INVITE_DAYS_MAX)


class WorkspaceSummaryOut(StrictResponseModel):
    id: str
    name: str
    kind: Literal["personal", "shared"]
    role: WorkspaceRoleName


class WorkspaceItemKind(StrEnum):
    """What a link into a workspace opens."""

    THING = "thing"
    LIST = "list"
    CLASS = "class"


class WorkspaceHoldingOut(StrictResponseModel):
    """The caller's workspace that has the Thing, list or class asked about."""

    workspace_id: UUID


class WorkspaceContentsOut(StrictResponseModel):
    things: int
    classes: int
    photos: int
    documents: int
    file_bytes: int


class WorkspaceMemberReasonsOut(StrictResponseModel):
    """Why an action is off for the member, by action; null where it is on."""

    remove: str | None = None
    change_role: str | None = None


class WorkspaceMemberOut(StrictResponseModel):
    user_id: str
    username: str
    role: WorkspaceRoleName
    joined_at: datetime | None
    # Their latest browser-session activity or API-token use, anywhere.
    last_seen: datetime | None
    # Their picture (backend-kit avatars, ``/api/avatars/<id>/<version>``);
    # null without one: the initials stand in.
    avatar: str | None
    you: bool
    # The personal workspace's own owner: always an owner, never removed.
    personal_owner: bool
    # What the caller may do to this member (the server refuses the rest);
    # the caller leaves from the workspace's own Leave, not by removing their row.
    can_remove: bool
    can_change_role: bool
    reasons: WorkspaceMemberReasonsOut


class WorkspaceInviteOut(StrictResponseModel):
    id: str
    role: WorkspaceInviteRole
    note: str | None
    created_at: datetime | None
    expires_at: datetime
    created_by: str | None


class WorkspaceInviteCreatedOut(WorkspaceInviteOut):
    # Shown once: only its hash is kept.
    code: str


class WorkspaceDetailOut(StrictResponseModel):
    id: str
    name: str
    kind: Literal["personal", "shared"]
    role: WorkspaceRoleName
    default_currency: str
    # A warranty ends soon (amber, on the dashboard) this many days before its
    # end; an ended one stays on the dashboard this many days after it.
    warranty_soon_days: int
    warranty_ended_days: int
    # The query the Things page lays its search box over: a typed term about
    # a key replaces this one's (``key:any`` drops it). Until someone sets it,
    # ``status:owned``; '' searches everything.
    default_search: str
    # Default classes for new things: every new Thing gets them,
    # in this order, unless the request that makes it names its classes (the
    # Add form starts with them picked).
    default_classes: list[ClassRefOut]
    created_at: datetime | None
    contents: WorkspaceContentsOut
    members: list[WorkspaceMemberOut]
    # The pending invites: an owner's view only (empty for the others).
    invites: list[WorkspaceInviteOut]
    # Why the caller cannot leave ("personal", "last_owner"), or null.
    leave_blocked: Literal["personal", "last_owner"] | None
    # Why it cannot be deleted by the caller ("personal", "not_owner"), or null.
    delete_blocked: Literal["personal", "not_owner"] | None


class WorkspaceInvitePreviewOut(StrictResponseModel):
    workspace_name: str
    role: WorkspaceInviteRole
    invited_by: str | None
    expires_at: datetime
    already_member: bool


class DefaultSearchIn(StrictRequestModel):
    # In the Things search language; '' for everything. Read as a search is:
    # one longer than a search may be is refused with the search's message.
    default_search: Annotated[QueryText, Field(max_length=2000)]


class DefaultSearchOut(StrictResponseModel):
    default_search: str


class DefaultClassesIn(StrictRequestModel):
    # Custom classes of the workspace, in order; ``[]`` for none.
    class_ids: Annotated[list[UUID], bounded_collection(max_length=32)]


class DefaultClassesOut(StrictResponseModel):
    default_classes: list[ClassRefOut]


__all__ = [
    "DefaultClassesIn",
    "DefaultClassesOut",
    "DefaultSearchIn",
    "DefaultSearchOut",
    "WorkspaceContentsOut",
    "WorkspaceCreateIn",
    "WorkspaceDeleteIn",
    "WorkspaceDetailOut",
    "WorkspaceInviteCreateIn",
    "WorkspaceInviteCreatedOut",
    "WorkspaceInviteOut",
    "WorkspaceInvitePreviewOut",
    "WorkspaceInviteRole",
    "WorkspaceMemberOut",
    "WorkspaceMemberReasonsOut",
    "WorkspaceMemberRoleIn",
    "WorkspaceRoleName",
    "WorkspaceSummaryOut",
    "WorkspaceUpdateIn",
]
