from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from uuid import UUID

from inator_backend_kit import (
    UUIDv7ActorAuditMixin,
    UUIDv7ApiTokenMixin,
    UUIDv7AuthUserMixin,
    UUIDv7BrowserSessionMixin,
    UUIDv7InviteCodeMixin,
    UUIDv7PrimaryKeyMixin,
    UUIDv7UserWorkspaceMixin,
    UUIDv7WorkspaceMembershipMixin,
    WorkspaceOwnedMixin,
)
from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    false,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from db.base import Base


class User(UUIDv7AuthUserMixin, Base):
    __tablename__ = "users"

    default_workspace_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "workspaces.id",
            name="fk_users_default_workspace_id",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
        index=True,
    )
    workspace_memberships: Mapped[list[WorkspaceMembership]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        foreign_keys="WorkspaceMembership.user_id",
    )
    default_workspace: Mapped[Workspace | None] = relationship(
        foreign_keys=[default_workspace_id], post_update=True
    )


class BrowserSession(UUIDv7BrowserSessionMixin, Base):
    __tablename__ = "browser_sessions"


class Workspace(UUIDv7UserWorkspaceMixin, Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint("kind IN ('personal', 'shared')", name="ck_workspaces_kind"),
        CheckConstraint(
            "(kind = 'personal' AND personal_owner_user_id IS NOT NULL) OR "
            "(kind = 'shared' AND personal_owner_user_id IS NULL)",
            name="ck_workspaces_personal_owner",
        ),
    )

    memberships: Mapped[list[WorkspaceMembership]] = relationship(
        back_populates="workspace", cascade="all, delete-orphan"
    )


class WorkspaceMembership(UUIDv7WorkspaceMembershipMixin, Base):
    __tablename__ = "workspace_memberships"
    __table_args__ = (
        CheckConstraint(
            "role IN ('owner', 'editor', 'viewer')", name="ck_workspace_memberships_role"
        ),
        Index("ix_workspace_memberships_user_workspace", "user_id", "workspace_id"),
    )

    workspace: Mapped[Workspace] = relationship(back_populates="memberships")
    user: Mapped[User] = relationship(
        back_populates="workspace_memberships", foreign_keys="WorkspaceMembership.user_id"
    )


class InviteCode(UUIDv7InviteCodeMixin, Base):
    __tablename__ = "invite_codes"


class ApiToken(UUIDv7ApiTokenMixin, Base):
    __tablename__ = "api_tokens"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_api_tokens_workspace_membership",
            ondelete="CASCADE",
        ),
    )


THING_STATUSES = ("owned", "wanted", "gone")


def name_key(name: str) -> str:
    """The case-insensitive form a name sorts and matches by, the same on every database."""

    return name.strip().casefold()


def utc_now() -> datetime:
    return datetime.now(UTC)


def json_type():
    return JSON().with_variant(JSONB(), "postgresql")


class Thing(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """Anything the household owns, wants or once had; places (rooms, shelves,
    boxes) are Things too, and any Thing can hold others without limit."""

    __tablename__ = "things"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_things_id_workspace"),
        # The parent lives in the same workspace: the composite key holds even
        # where the application forgets to check. No cascade: deleting a Thing
        # that holds others is an explicit choice (move them up or delete them).
        ForeignKeyConstraint(
            ["parent_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_things_parent_workspace",
        ),
        CheckConstraint(f"status IN {THING_STATUSES!r}", name="ck_things_status"),
        CheckConstraint("quantity >= 1", name="ck_things_quantity"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_things_not_own_parent"),
        Index("ix_things_workspace_parent", "workspace_id", "parent_id"),
        Index("ix_things_workspace_name_key", "workspace_id", "name_key", "id"),
        Index("ix_things_workspace_created", "workspace_id", "created_at", "id"),
        Index("ix_things_workspace_updated", "workspace_id", "updated_at", "id"),
        Index("ix_things_workspace_warranty", "workspace_id", "warranty_until"),
    )

    parent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    # ``name_key(name)``, kept in step by ``_set_name_key``: lists sort by it.
    # Casefolding can lengthen a name (``ß`` → ``ss``) up to three times.
    name_key: Mapped[str] = mapped_column(String(600))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_place: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(String(16), default="owned", server_default="owned")
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    manufacturer: Mapped[str | None] = mapped_column(String(200), nullable=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    serial_number: Mapped[str | None] = mapped_column(String(200), nullable=True)
    purchased_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    price: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(200), nullable=True)
    warranty_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    # Stamped in Python as well: SQLite's CURRENT_TIMESTAMP has whole seconds,
    # and the list cursors compare these instants exactly.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )

    tags: Mapped[list[Tag]] = relationship(
        secondary="thing_tags",
        order_by="Tag.name_key",
        overlaps="tags",
        viewonly=True,
    )

    @validates("name")
    def _set_name_key(self, _key: str, name: str) -> str:
        self.name_key = name_key(name)
        return name


class Tag(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """A workspace's label for filtering Things; one per name, whatever its case."""

    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_tags_id_workspace"),
        UniqueConstraint("workspace_id", "name_key", name="uq_tags_workspace_name_key"),
    )

    name: Mapped[str] = mapped_column(String(64))
    name_key: Mapped[str] = mapped_column(String(192))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )

    @validates("name")
    def _set_name_key(self, _key: str, name: str) -> str:
        self.name_key = name_key(name)
        return name


class ThingTag(WorkspaceOwnedMixin, Base):
    __tablename__ = "thing_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_tags_thing_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tag_id", "workspace_id"],
            ["tags.id", "tags.workspace_id"],
            name="fk_thing_tags_tag_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_thing_tags_workspace_tag", "workspace_id", "tag_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    tag_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)


class ThingEvent(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """Append-only history of a Thing, written in the transaction of the change.

    ``thing_id`` has no foreign key on purpose: a deleted Thing's last events
    (and the decision taken for what it held) stay in the workspace's history.
    """

    __tablename__ = "thing_events"
    __table_args__ = (
        Index(
            "ix_thing_events_workspace_thing_created",
            "workspace_id",
            "thing_id",
            "created_at",
            "id",
        ),
        Index("ix_thing_events_workspace_created", "workspace_id", "created_at", "id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    event_type: Mapped[str] = mapped_column(String(32))
    payload: Mapped[dict] = mapped_column(json_type(), default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
