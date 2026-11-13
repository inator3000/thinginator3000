"""Request and response schemas of the workspace management routes."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from inator_backend_kit import StrictRequestModel, StrictResponseModel, bounded_string
from pydantic import BeforeValidator, Field

from app.contracts.things import CurrencyCode

WORKSPACE_NAME_MAX_LENGTH = 80
INVITE_NOTE_MAX_LENGTH = 128
INVITE_DAYS_MAX = 30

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


class InviteRole(StrEnum):
    """An invite makes an editor or a viewer; an owner promotes them after."""

    EDITOR = "editor"
    VIEWER = "viewer"


class WorkspaceCreateIn(StrictRequestModel):
    name: WorkspaceName


class WorkspaceUpdateIn(StrictRequestModel):
    name: WorkspaceName | None = None
    default_currency: CurrencyCode | None = None


class WorkspaceDeleteIn(StrictRequestModel):
    # The workspace's name, typed by hand: the delete takes everything in it.
    confirm_name: str = Field(max_length=200)


class MemberRoleIn(StrictRequestModel):
    role: WorkspaceRoleName


class InviteCreateIn(StrictRequestModel):
    role: InviteRole = InviteRole.EDITOR
    note: InviteNote = None
    expires_in_days: int = Field(default=7, ge=1, le=INVITE_DAYS_MAX)


class WorkspaceSummaryOut(StrictResponseModel):
    id: str
    name: str
    kind: Literal["personal", "shared"]
    role: WorkspaceRoleName


class WorkspaceContentsOut(StrictResponseModel):
    things: int
    places: int
    classes: int
    photos: int
    documents: int
    file_bytes: int


class MemberOut(StrictResponseModel):
    user_id: str
    username: str
    role: WorkspaceRoleName
    joined_at: datetime | None
    you: bool
    # The personal workspace's own owner: always an owner, never removed.
    personal_owner: bool


class InviteOut(StrictResponseModel):
    id: str
    role: InviteRole
    note: str | None
    created_at: datetime | None
    expires_at: datetime
    created_by: str | None


class InviteCreatedOut(InviteOut):
    # Shown once: only its hash is kept.
    code: str


class WorkspaceDetailOut(StrictResponseModel):
    id: str
    name: str
    kind: Literal["personal", "shared"]
    role: WorkspaceRoleName
    default_currency: str
    created_at: datetime | None
    contents: WorkspaceContentsOut
    members: list[MemberOut]
    # The pending invites: an owner's view only (empty for the others).
    invites: list[InviteOut]
    # Why the caller cannot leave ("personal", "last_owner"), or null.
    leave_blocked: Literal["personal", "last_owner"] | None
    # Why it cannot be deleted by the caller ("personal", "not_owner"), or null.
    delete_blocked: Literal["personal", "not_owner"] | None


class InvitePreviewOut(StrictResponseModel):
    workspace_name: str
    role: InviteRole
    invited_by: str | None
    expires_at: datetime
    already_member: bool


__all__ = [
    "InviteCreateIn",
    "InviteCreatedOut",
    "InviteOut",
    "InvitePreviewOut",
    "InviteRole",
    "MemberOut",
    "MemberRoleIn",
    "WorkspaceContentsOut",
    "WorkspaceCreateIn",
    "WorkspaceDeleteIn",
    "WorkspaceDetailOut",
    "WorkspaceRoleName",
    "WorkspaceSummaryOut",
    "WorkspaceUpdateIn",
]
