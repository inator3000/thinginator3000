from __future__ import annotations

from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from inator_backend_kit import (
    AdminUserFieldsMixin,
    BrowserSessionClientMixin,
    BrowserSessionSignInMixin,
    InviteCodeHintMixin,
    KitSettingMixin,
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
from inator_backend_kit.avatars import UUIDv7UserAvatarMixin
from inator_backend_kit.notifications import (
    NotificationDeliveryMixin,
    NotificationMixin,
    NotificationPreferenceMixin,
    NotificationSettingsMixin,
)
from inator_backend_kit.oidc import (
    BrowserSessionOidcMixin,
    OidcIdentityPictureMixin,
    UUIDv7OidcIdentityMixin,
)
from inator_backend_kit.preferences import UUIDv7UserPreferencesMixin
from inator_backend_kit.push import UUIDv7PushSubscriptionMixin
from inator_backend_kit.workspace_avatars import WorkspaceAvatarMixin
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    Uuid,
    false,
    func,
    text,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.secret_storage import EncryptedText
from db.base import Base


class User(UUIDv7AuthUserMixin, AdminUserFieldsMixin, Base):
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


class UserAvatar(UUIDv7UserAvatarMixin, Base):
    """The account's picture (backend-kit ``avatars``): a 256 px WebP the
    server re-encoded, one row per account, gone with it."""

    __tablename__ = "user_avatars"


class UserPreferences(UUIDv7UserPreferencesMixin, Base):
    """How the account wants dates and times written (backend-kit
    ``preferences``): date format, clock, first day of the week and zone, the
    same in every browser and in its notifications. One row per account, none
    until its first change, gone with it."""

    __tablename__ = "user_preferences"


class WorkspaceAvatar(WorkspaceAvatarMixin, Base):
    """The workspace's picture (backend-kit ``workspace_avatars``): a 256 px
    WebP the server re-encoded, one row per workspace, gone with it. Its
    owners and editors set it; every member sees it."""

    __tablename__ = "workspace_avatars"


class BrowserSession(
    UUIDv7BrowserSessionMixin,
    BrowserSessionClientMixin,
    BrowserSessionSignInMixin,
    BrowserSessionOidcMixin,
    Base,
):
    """One signed-in browser; the User-Agent and address it last refreshed from
    and how it signed in (password or single sign-on, with the provider's name)
    for Settings → Security → Sessions (backend-kit records them). `oidc_sid`:
    the provider's session a single sign-on started, which a back-channel
    logout from the provider ends (backend-kit 2.25)."""

    __tablename__ = "browser_sessions"


# A workspace's default currency until its owner picks another.
DEFAULT_CURRENCY = "EUR"
WARRANTY_SOON_DAYS = 30
WARRANTY_ENDED_DAYS = 7
# What the Things page shows before anything is typed, for a workspace that
# has not set its own (``workspaces.default_search`` NULL): what one owns,
# without the places that hold it.
DEFAULT_SEARCH = "status:owned -is:place"


class Workspace(UUIDv7UserWorkspaceMixin, Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        CheckConstraint("kind IN ('personal', 'shared')", name="ck_workspaces_kind"),
        CheckConstraint(
            "(kind = 'personal' AND personal_owner_user_id IS NOT NULL) OR "
            "(kind = 'shared' AND personal_owner_user_id IS NULL)",
            name="ck_workspaces_personal_owner",
        ),
        CheckConstraint(
            "length(default_currency) = 3 AND upper(default_currency) = default_currency",
            name="ck_workspaces_default_currency",
        ),
    )

    # ISO 4217: what new Things, maintenance costs and imports are priced in
    # when they name no currency themselves.
    default_currency: Mapped[str] = mapped_column(
        String(3), default=DEFAULT_CURRENCY, server_default=DEFAULT_CURRENCY
    )
    # A warranty "ends soon" (amber, and on the dashboard) this many days
    # before its end; an ended one stays on the dashboard this many days after.
    warranty_soon_days: Mapped[int] = mapped_column(
        Integer, default=WARRANTY_SOON_DAYS, server_default=str(WARRANTY_SOON_DAYS)
    )
    warranty_ended_days: Mapped[int] = mapped_column(
        Integer, default=WARRANTY_ENDED_DAYS, server_default=str(WARRANTY_ENDED_DAYS)
    )
    # The query the Things page lays its search box over; NULL is
    # ``DEFAULT_SEARCH``, '' searches everything.
    default_search: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # The highest asset id printed on a blank label (a code with no Thing yet);
    # Add blank's first code goes past it. Things are numbered without it.
    # NULL: none printed.
    asset_ids_issued_through: Mapped[int | None] = mapped_column(Integer, nullable=True)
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


class InviteCode(UUIDv7InviteCodeMixin, InviteCodeHintMixin, Base):
    # `code` holds the SHA-256 of the code; `code_hint` its last four characters.
    __tablename__ = "invite_codes"


class OidcIdentity(UUIDv7OidcIdentityMixin, OidcIdentityPictureMixin, Base):
    # Which single sign-on account signs which user in, by (issuer, subject)
    # only; `email` is shown in Settings → Account and never looked up.
    # `picture_url`/`picture_sha256`: the provider's picture that became the
    # account's avatar (backend-kit 2.23); an uploaded avatar is never replaced.
    __tablename__ = "oidc_identities"


class KitSetting(KitSettingMixin, Base):
    # Registration mode, who may create invites, the default invite lifetime
    # and the bootstrap claim, edited in Settings → Admin.
    __tablename__ = "kit_settings"


WORKSPACE_INVITE_ROLES = ("editor", "viewer")


class WorkspaceInvite(UUIDv7PrimaryKeyMixin, Base):
    """A link that lets one existing account join a workspace, once.

    Only the code's SHA-256 is kept: the link is shown once, to the owner
    who makes it. It is pending until it is used, revoked or past
    ``expires_at``. Looked up by its code from outside the workspace, so the
    table is not workspace-scoped (``tests/test_workspace_isolation.py``).
    """

    __tablename__ = "workspace_invites"
    __table_args__ = (
        CheckConstraint(f"role IN {WORKSPACE_INVITE_ROLES!r}", name="ck_workspace_invites_role"),
        Index("ix_workspace_invites_workspace_id", "workspace_id"),
    )

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE")
    )
    code_hash: Mapped[str] = mapped_column(String(64), unique=True)
    role: Mapped[str] = mapped_column(String(16))
    note: Mapped[str | None] = mapped_column(String(128), nullable=True)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    used_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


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
        CheckConstraint("quantity >= 0", name="ck_things_quantity"),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_things_not_own_parent"),
        Index("ix_things_workspace_parent", "workspace_id", "parent_id"),
        Index("ix_things_workspace_name_key", "workspace_id", "name_key", "id"),
        Index("ix_things_workspace_created", "workspace_id", "created_at", "id"),
        Index("ix_things_workspace_updated", "workspace_id", "updated_at", "id"),
        Index("ix_things_workspace_warranty", "workspace_id", "warranty_until"),
        Index(
            "ix_things_name_stale",
            "workspace_id",
            "id",
            postgresql_where=text("name_stale"),
            sqlite_where=text("name_stale"),
        ),
        # The class field (an ``item`` field of a class applied to the parent)
        # this Thing fills. No ON DELETE action: a composite SET NULL would
        # clear the workspace too, so the application clears slots before it
        # deletes a field.
        ForeignKeyConstraint(
            ["slot_field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_things_slot_field_workspace",
        ),
        CheckConstraint(
            "slot_field_id IS NULL OR parent_id IS NOT NULL", name="ck_things_slot_has_parent"
        ),
        Index("ix_things_workspace_parent_slot", "workspace_id", "parent_id", "slot_field_id"),
        # Homebox's asset id: the number on a printed label, one per Thing of a
        # workspace; a Thing may have none.
        CheckConstraint("asset_id IS NULL OR asset_id >= 1", name="ck_things_asset_id"),
        # Money rules the API keeps, held by the database too (0011): a write
        # path that forgets them fails instead of dropping a price from every
        # total (value totals skip a price with no currency).
        CheckConstraint("price IS NULL OR price >= 0", name="ck_things_price"),
        CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_things_currency",
        ),
        CheckConstraint("price IS NULL OR currency IS NOT NULL", name="ck_things_priced_currency"),
        Index(
            "uq_things_workspace_asset_id",
            "workspace_id",
            "asset_id",
            unique=True,
            postgresql_where=text("asset_id IS NOT NULL"),
            sqlite_where=text("asset_id IS NOT NULL"),
        ),
        Index(
            "uq_things_workspace_import_ref",
            "workspace_id",
            "import_ref",
            unique=True,
            postgresql_where=text("import_ref IS NOT NULL"),
            sqlite_where=text("import_ref IS NOT NULL"),
        ),
    )

    parent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    slot_field_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    asset_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    # ``name_key(name)``, kept in step by ``_set_name_key``: lists sort by it.
    # Casefolding can lengthen a name (``ß`` → ``ss``) up to three times.
    name_key: Mapped[str] = mapped_column(String(600))
    # Nobody typed the name: its first class's name template gives it, kept in
    # step with the Thing's values (``application.things.auto_names``).
    name_is_auto: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # An auto name a class change may have changed, renamed in the background.
    name_stale: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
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
    # Where it was bought online (``app.contracts.links``).
    link: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    warranty_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The built-in classes (``app.application.things.builtin``) the Thing shows.
    details_shown: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    purchase_shown: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Where an imported Thing came from (``homebox:<entity id>``): a second
    # run of the same import finds it and adds nothing.
    import_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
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


# The colours a tag may have: names, which the app draws in its own shades.
TAG_COLORS = ("red", "orange", "yellow", "green", "teal", "blue", "purple", "pink", "grey")


class Tag(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """A workspace's label for filtering Things; one per name, whatever its case.

    A tag may sit under another (``parent_id``, the same workspace's), five
    levels deep at most and never under itself or a tag below it
    (``application.things.tags``); filtering by a tag finds the Things of the
    tags below it too. ``icon``: a name of the kit's icon set or one emoji;
    ``color``: one of ``TAG_COLORS``. Without them a tag looks as it always did.
    """

    __tablename__ = "tags"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_tags_id_workspace"),
        UniqueConstraint("workspace_id", "name_key", name="uq_tags_workspace_name_key"),
        ForeignKeyConstraint(
            ["parent_id", "workspace_id"],
            ["tags.id", "tags.workspace_id"],
            name="fk_tags_parent_workspace",
        ),
        CheckConstraint("parent_id IS NULL OR parent_id <> id", name="ck_tags_not_own_parent"),
        CheckConstraint(f"color IS NULL OR color IN {TAG_COLORS!r}", name="ck_tags_color"),
        Index("ix_tags_workspace_parent", "workspace_id", "parent_id"),
    )

    name: Mapped[str] = mapped_column(String(64))
    name_key: Mapped[str] = mapped_column(String(192))
    parent_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
    color: Mapped[str | None] = mapped_column(String(16), nullable=True)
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
    """History of a Thing, written in the transaction of the change. Nothing
    rewrites an entry but a run of quantity presses, which carries its newest
    entry on (``history.carry_quantity``); the owner may delete one (the
    delete leaves no entry).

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
    # The field edits one save writes (``updated``, ``fields_changed``) share it;
    # NULL on other entries and on those written before 0015.
    save_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class ThingBulkEdit(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """An Edit N things applied (``things.bulk_edit``): what each Thing it
    changed held before and after it, so its undo puts them back as they were
    while each still holds what the edit wrote. ``undone_at``: undone, once.
    ``things`` names Things by id with no foreign key: one deleted since is
    left out of the undo. Goes with the workspace."""

    __tablename__ = "thing_bulk_edits"

    count: Mapped[int] = mapped_column(Integer)
    things: Mapped[list] = mapped_column(json_type(), default=list)
    undone_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


FIELD_TYPES = ("text", "number", "url", "date", "choice", "boolean", "item")
BUILTIN_KEYS = ("details", "purchase")


class ThingClass(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A workspace's template for Things (Server, Phone, Memory module): ordered
    fields a Thing of the class fills in, and item fields (slots) for the
    Things inside it."""

    __tablename__ = "thing_classes"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_thing_classes_id_workspace"),
        # Names are unique among custom classes: one may be called Details.
        Index(
            "uq_thing_classes_workspace_name_key",
            "workspace_id",
            "name_key",
            unique=True,
            postgresql_where=text("builtin_key IS NULL"),
            sqlite_where=text("builtin_key IS NULL"),
        ),
        CheckConstraint(
            f"builtin_key IS NULL OR builtin_key IN {BUILTIN_KEYS!r}",
            name="ck_thing_classes_builtin_key",
        ),
        Index(
            "uq_thing_classes_workspace_builtin_key",
            "workspace_id",
            "builtin_key",
            unique=True,
            postgresql_where=text("builtin_key IS NOT NULL"),
            sqlite_where=text("builtin_key IS NOT NULL"),
        ),
    )

    name: Mapped[str] = mapped_column(String(120))
    name_key: Mapped[str] = mapped_column(String(360))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The class it extends (SSD extends Storage; ``app.application.classes.tree``):
    # its Things carry the parent too, as an inherited link. Custom classes
    # only, one parent, no loops, at most ``MAX_DEPTH`` deep.
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("thing_classes.id", ondelete="SET NULL", name="fk_thing_classes_parent"),
        nullable=True,
    )
    # How its Things nobody named are named (``app.contracts.name_templates``);
    # ``NULL``: the default, ``{class} {maker} {model}``.
    name_template: Mapped[str | None] = mapped_column(String(300), nullable=True)
    # Its Things are counted (consumables): − and + beside their quantity on
    # their page and in lists. A class extending it is counted too.
    counted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    # Set on a workspace's row of a built-in class (``app.application.things.builtin``):
    # its fields are the custom fields Things showing the block fill. Never a
    # custom class: never listed, applied or accepted by a slot.
    builtin_key: Mapped[str | None] = mapped_column(String(16), nullable=True)
    # A built-in row's columns the workspace hides; their values stay.
    hidden_columns: Mapped[list] = mapped_column(
        json_type(), default=list, server_default=text("'[]'")
    )
    # A built-in row's fields in the workspace's order: its columns by name,
    # its custom fields by id (``builtin.field_order``); empty is the spec's order.
    field_order: Mapped[list] = mapped_column(
        json_type(), default=list, server_default=text("'[]'")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )

    fields: Mapped[list[ClassField]] = relationship(
        order_by="ClassField.position",
        primaryjoin="ThingClass.id == ClassField.class_id",
        foreign_keys="ClassField.class_id",
        viewonly=True,
    )

    @validates("name")
    def _set_name_key(self, _key: str, name: str) -> str:
        self.name_key = name_key(name)
        return name


class ClassField(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """One field of a class: ``text``, ``number``, ``url``, ``date``, ``choice``
    or ``boolean`` (a value per Thing), or
    ``item`` (a slot the Thing's children fill, ``min_count`` of them required
    and at most ``max_count``, ``NULL`` = no limit)."""

    __tablename__ = "class_fields"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_class_fields_id_workspace"),
        ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_class_fields_class_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(f"field_type IN {FIELD_TYPES!r}", name="ck_class_fields_type"),
        CheckConstraint("min_count >= 0", name="ck_class_fields_min"),
        CheckConstraint(
            "max_count IS NULL OR (max_count >= 1 AND max_count >= min_count)",
            name="ck_class_fields_max",
        ),
        Index("ix_class_fields_workspace_class", "workspace_id", "class_id", "position"),
    )

    class_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    position: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(80))
    field_type: Mapped[str] = mapped_column(String(16))
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    required: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    min_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    max_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ``text``, ``number`` and ``url``: the value a Thing gets when the class is
    # applied to it (or, on a built-in class's row, when it shows the block),
    # stored as the field stores a value; never written into Things that have
    # the class already unless the editor asks for it (``fill_empty``).
    default_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    # The source this field follows (``app.application.classes.follow``): another
    # field of the workspace, or a built-in column (``price``). A change of the
    # source's value on a Thing is written into this field on that Thing, until
    # this field is changed by hand there (``ThingFieldUnfollowed``).
    follows_field_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("class_fields.id", ondelete="SET NULL"), nullable=True
    )
    follows_column: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # ``choice`` only: the values it takes, in order (``NULL`` for the other types).
    options: Mapped[list[str] | None] = mapped_column(json_type(), nullable=True)

    # ``item`` only: the classes the slot is meant for, in order (none = any thing).
    accepts: Mapped[list[ClassFieldAccept]] = relationship(
        order_by="ClassFieldAccept.position",
        primaryjoin="ClassField.id == ClassFieldAccept.field_id",
        foreign_keys="ClassFieldAccept.field_id",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    @property
    def accepts_class_ids(self) -> list[UUID]:
        return [row.class_id for row in self.accepts]

    def set_accepts(self, class_ids: list[UUID]) -> None:
        """The slot's accepted classes in ``class_ids`` order (repeats dropped);
        a class it keeps keeps its row: a delete and an insert of one key in a
        flush would collide."""

        rows = {row.class_id: row for row in self.accepts}
        self.accepts = [
            rows.get(class_id)
            or ClassFieldAccept(workspace_id=self.workspace_id, class_id=class_id)
            for class_id in dict.fromkeys(class_ids)
        ]
        for position, row in enumerate(self.accepts):
            row.position = position


class ClassFieldAccept(WorkspaceOwnedMixin, Base):
    """A class an ``item`` field's slot is meant for; a slot may accept several
    (Storage: HDD, SSD, NVMe). A soft rule: a Thing of none of them still goes
    in, flagged. The row goes with its field and with the accepted class."""

    __tablename__ = "class_field_accepts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_class_field_accepts_field_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_class_field_accepts_class_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_class_field_accepts_workspace_class", "workspace_id", "class_id"),
    )

    field_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    class_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)


class ThingClassLink(WorkspaceOwnedMixin, Base):
    """A class applied to a Thing; a Thing may carry several, in order."""

    __tablename__ = "thing_class_links"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_class_links_thing_workspace",
            ondelete="CASCADE",
        ),
        # No cascade: deleting a class that Things carry is an explicit detach.
        ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_thing_class_links_class_workspace",
        ),
        Index("ix_thing_class_links_workspace_class", "workspace_id", "class_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    class_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    # Carried because a class the Thing carries extends it (SSD → Storage):
    # it comes and goes with that class, never on its own.
    inherited: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class ThingFieldValue(WorkspaceOwnedMixin, Base):
    """A Thing's value of a field that is not a slot; no row = empty. A number
    is in ``number_value``; the rest in ``text_value``: a date as
    ``2026-11-29`` (so text order is date order), a ``boolean`` as ``true`` or
    ``false``, a ``choice`` as the option."""

    __tablename__ = "thing_field_values"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_field_values_thing_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_thing_field_values_field_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_thing_field_values_workspace_field", "workspace_id", "field_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    field_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    text_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    number_value: Mapped[Decimal | None] = mapped_column(Numeric(24, 6), nullable=True)


class ThingFieldUnfollowed(WorkspaceOwnedMixin, Base):
    """A Thing on which a following field was changed by hand: it lives on its
    own there, whatever its source does next. Goes with the Thing and the field."""

    __tablename__ = "thing_field_unfollowed"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_field_unfollowed_thing_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_thing_field_unfollowed_field_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_thing_field_unfollowed_workspace_field", "workspace_id", "field_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    field_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)


class ThingArchivedValue(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """A value a Thing held in a field it no longer has, or that its field's new
    type cannot hold (``app.application.things.archive``): kept, never searched,
    until a matching field takes it back or somebody deletes it. Matched by its
    class (``class_id``, or by name once that class is gone) and the field's
    name. ``archive.archive_rows`` keeps one per Thing, class and field name
    (the newest); the table itself does not insist (an own import adds what
    its file holds). ``value`` is the text the field
    stored (a number as ``2.5``, a yes/no as ``true``), read as ``field_type``."""

    __tablename__ = "thing_archived_values"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_archived_values_thing_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_thing_archived_values_workspace_thing", "workspace_id", "thing_id"),
        Index("ix_thing_archived_values_workspace_field_key", "workspace_id", "field_key"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    # No foreign key: the class may be deleted, the value stays (``class_name``).
    class_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    class_name: Mapped[str] = mapped_column(String(120))
    class_key: Mapped[str] = mapped_column(String(360))
    field_name: Mapped[str] = mapped_column(String(80))
    field_key: Mapped[str] = mapped_column(String(240))
    field_type: Mapped[str] = mapped_column(String(16))
    unit: Mapped[str | None] = mapped_column(String(16), nullable=True)
    value: Mapped[str] = mapped_column(Text)
    # Why it was archived: ``class_removed``, ``class_deleted``,
    # ``field_deleted``, ``type_changed``, ``option_removed``.
    reason: Mapped[str] = mapped_column(String(24))
    archived_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class WorkspaceDefaultClass(WorkspaceOwnedMixin, Base):
    """A class every new Thing of the workspace gets (Settings → Default classes
    for new things), in order; not a place. Goes with the class."""

    __tablename__ = "workspace_default_classes"
    __table_args__ = (
        ForeignKeyConstraint(
            ["class_id", "workspace_id"],
            ["thing_classes.id", "thing_classes.workspace_id"],
            name="fk_workspace_default_classes_class_workspace",
            ondelete="CASCADE",
        ),
    )

    class_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)


class ThingSlotOverride(WorkspaceOwnedMixin, Base):
    """One Thing's own ``min``/``max`` for an item field ("this board has 4 DIMM")."""

    __tablename__ = "thing_slot_overrides"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_slot_overrides_thing_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["field_id", "workspace_id"],
            ["class_fields.id", "class_fields.workspace_id"],
            name="fk_thing_slot_overrides_field_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint("min_count >= 0", name="ck_thing_slot_overrides_min"),
        CheckConstraint(
            "max_count IS NULL OR (max_count >= 1 AND max_count >= min_count)",
            name="ck_thing_slot_overrides_max",
        ),
        Index("ix_thing_slot_overrides_workspace_field", "workspace_id", "field_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    field_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    min_count: Mapped[int] = mapped_column(Integer)
    max_count: Mapped[int | None] = mapped_column(Integer, nullable=True)


FILE_ROLES = ("photo", "document")
DOCUMENT_KINDS = ("manual", "receipt", "warranty", "other")


class ThingFile(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A photo or a document of a Thing; its bytes live in the file store under
    the workspace's and its own id, never under a client-supplied name.

    Photos keep an order (``position``); the first one is the Thing's cover.
    Rows go with their Thing (``ON DELETE CASCADE``); the files on disk are
    removed by the application once that delete has committed.
    """

    __tablename__ = "thing_files"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_files_thing_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(f"role IN {FILE_ROLES!r}", name="ck_thing_files_role"),
        CheckConstraint(f"kind IS NULL OR kind IN {DOCUMENT_KINDS!r}", name="ck_thing_files_kind"),
        CheckConstraint("size_bytes >= 0", name="ck_thing_files_size"),
        Index(
            "ix_thing_files_workspace_thing_role", "workspace_id", "thing_id", "role", "position"
        ),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    role: Mapped[str] = mapped_column(String(16))
    # Display name: the uploaded file's name, a document's can be renamed.
    name: Mapped[str] = mapped_column(String(200))
    content_type: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    # Photos only, after the EXIF orientation is applied.
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # Documents only.
    kind: Mapped[str | None] = mapped_column(String(16), nullable=True)
    position: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class ThingPurchase(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """One purchase of a Thing: when, where, how many and what they cost
    together (``total``, in ``currency``; one of them is ``total / quantity``).

    The Thing's own purchase columns (``purchased_at``, ``price`` per unit,
    ``currency``, ``vendor``, ``link``) read as its ``shown`` purchase, one at
    most per Thing (``application.things.purchases``): kept in step in the
    same transaction. ``total`` holds any price of one times any quantity.
    ``receipt_file_id`` names one of the Thing's documents; that key is the
    file id alone, so a deleted document only clears it (the workspace column
    is never nulled with it). Rows go with their Thing.
    """

    __tablename__ = "thing_purchases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_purchases_thing_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint("quantity >= 1", name="ck_thing_purchases_quantity"),
        CheckConstraint("total IS NULL OR total >= 0", name="ck_thing_purchases_total"),
        CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_thing_purchases_currency",
        ),
        CheckConstraint(
            "total IS NULL OR currency IS NOT NULL", name="ck_thing_purchases_priced_currency"
        ),
        Index("ix_thing_purchases_workspace_thing", "workspace_id", "thing_id"),
        Index("ix_thing_purchases_receipt", "receipt_file_id"),
        # The purchase the Thing's own purchase columns show: one at most.
        Index(
            "ux_thing_purchases_shown",
            "workspace_id",
            "thing_id",
            unique=True,
            postgresql_where=text("shown"),
            sqlite_where=text("shown"),
        ),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    purchased_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    vendor: Mapped[str | None] = mapped_column(String(200), nullable=True)
    link: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    quantity: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    # Up to the largest price of one times the largest quantity.
    total: Mapped[Decimal | None] = mapped_column(Numeric(20, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    shown: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    receipt_file_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("thing_files.id", name="fk_thing_purchases_receipt", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class MaintenanceSeries(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A Thing's repeating maintenance: the rule (``every`` ``unit``s, counted
    from the day it was done or on its own calendar from ``starts_on``) and
    the template each next occurrence copies. Its occurrences are ordinary
    ``thing_maintenance`` rows naming it; at most one of them is open.

    Rows go with their Thing (``ON DELETE CASCADE``).
    """

    __tablename__ = "maintenance_series"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_maintenance_series_thing_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint("every BETWEEN 1 AND 999", name="ck_maintenance_series_every"),
        CheckConstraint(
            "unit IN ('day', 'week', 'month', 'year')", name="ck_maintenance_series_unit"
        ),
        CheckConstraint("anchor IN ('done', 'calendar')", name="ck_maintenance_series_anchor"),
        CheckConstraint("cost IS NULL OR cost >= 0", name="ck_maintenance_series_cost"),
        CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_maintenance_series_currency",
        ),
        CheckConstraint(
            "cost IS NULL OR currency IS NOT NULL", name="ck_maintenance_series_costed_currency"
        ),
        Index("ix_maintenance_series_workspace_thing", "workspace_id", "thing_id"),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    every: Mapped[int] = mapped_column(SmallInteger)
    unit: Mapped[str] = mapped_column(String(5))
    anchor: Mapped[str] = mapped_column(String(8))
    starts_on: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


# An occurrence nobody has done or skipped yet.
MAINTENANCE_OPEN = "done_on IS NULL AND skipped_on IS NULL"


class ThingMaintenance(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """One maintenance entry of a Thing: planned (``done_on`` and
    ``skipped_on`` empty, maybe a ``scheduled_on`` day), done or skipped (a
    series' occurrence only). Its cost keeps the money rules of a price.

    Rows go with their Thing (``ON DELETE CASCADE``); a removed series leaves
    its history as one-off entries (``ON DELETE SET NULL``). That key is the
    series id alone, so the workspace column is never nulled with it: the
    commands check that a series and its rows share a workspace.
    """

    __tablename__ = "thing_maintenance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_thing_maintenance_thing_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint("cost IS NULL OR cost >= 0", name="ck_thing_maintenance_cost"),
        CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_thing_maintenance_currency",
        ),
        CheckConstraint(
            "cost IS NULL OR currency IS NOT NULL", name="ck_thing_maintenance_costed_currency"
        ),
        CheckConstraint(
            "done_on IS NULL OR skipped_on IS NULL", name="ck_thing_maintenance_one_outcome"
        ),
        Index("ix_thing_maintenance_workspace_thing", "workspace_id", "thing_id"),
        # The dashboard's "Maintenance due": planned entries by their day.
        Index(
            "ix_thing_maintenance_workspace_planned",
            "workspace_id",
            "scheduled_on",
            postgresql_where=text(MAINTENANCE_OPEN),
            sqlite_where=text(MAINTENANCE_OPEN),
        ),
        Index("ix_thing_maintenance_series", "series_id"),
        # A series has one open occurrence at most: a second Mark done of the
        # same one can never plan two next ones.
        Index(
            "ux_thing_maintenance_series_open",
            "series_id",
            unique=True,
            postgresql_where=text(f"series_id IS NOT NULL AND {MAINTENANCE_OPEN}"),
            sqlite_where=text(f"series_id IS NOT NULL AND {MAINTENANCE_OPEN}"),
        ),
    )

    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    title: Mapped[str] = mapped_column(String(200))
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(14, 2), nullable=True)
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    scheduled_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    done_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    skipped_on: Mapped[date | None] = mapped_column(Date, nullable=True)
    series_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey(
            "maintenance_series.id", name="fk_thing_maintenance_series", ondelete="SET NULL"
        ),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


LIST_VIEW_MODES = ("rows", "cards", "table")
LIST_KINDS = ("dynamic", "static")
# Whether a static list's public link takes reservations and whether its
# members see who reserved what (``shown``) or only how many (``surprise``).
LIST_RESERVATION_MODES = ("off", "shown", "surprise")
MANUAL_SORT = "manual"


class ThingList(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A named list of the workspace's Things, shared by its members, of one
    of two kinds that never changes.

    A ``dynamic`` list is a saved search: its Things are the ones its search
    and filters find now (``q``, ``status``, ``place_id``, ``tag``).
    ``place_id`` is a filter's value, not a link: it names a Thing of the
    workspace when saved; one deleted since filters to nothing, as it would
    in the address.

    A ``static`` list holds the Things picked into it (``items``), in the
    order they were put in, and has no filters; only it can sort by that
    order (``sort: manual``).

    Both show their Things as rows, cards or a table with its columns, in a
    sort."""

    __tablename__ = "lists"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_lists_id_workspace"),
        Index("uq_lists_workspace_name_key", "workspace_id", "name_key", unique=True),
        CheckConstraint(f"view IN {LIST_VIEW_MODES!r}", name="ck_lists_view"),
        CheckConstraint(f"kind IN {LIST_KINDS!r}", name="ck_lists_kind"),
        CheckConstraint(
            "kind = 'dynamic' OR (q = '' AND status IS NULL AND place_id IS NULL AND tag IS NULL)",
            name="ck_lists_static_no_filters",
        ),
        CheckConstraint(
            f"kind = 'static' OR sort <> '{MANUAL_SORT}'", name="ck_lists_manual_static"
        ),
        CheckConstraint(
            f"reservations IN {LIST_RESERVATION_MODES!r}", name="ck_lists_reservations"
        ),
        CheckConstraint(
            "kind = 'static' OR reservations = 'off'", name="ck_lists_reservations_static"
        ),
    )

    kind: Mapped[str] = mapped_column(String(8), default="dynamic", server_default="dynamic")
    name: Mapped[str] = mapped_column(String(80))
    name_key: Mapped[str] = mapped_column(String(240))
    q: Mapped[str] = mapped_column(Text, default="", server_default="")
    status: Mapped[str | None] = mapped_column(String(16), nullable=True)
    place_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    view: Mapped[str] = mapped_column(String(8), default="rows", server_default="rows")
    # Its own text, shown on its page and its public link (``contracts.lists``).
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A static list's only: ``off`` unless its link takes reservations.
    reservations: Mapped[str] = mapped_column(String(8), default="off", server_default="off")
    # Column keys in order: built-in ones (``name``, ``status``) and class fields (``server.ram``).
    columns: Mapped[list] = mapped_column(json_type(), default=list, server_default=text("'[]'"))
    # The columns held at the table's left edge after Name (two at most).
    pins: Mapped[list] = mapped_column(json_type(), default=list, server_default=text("'[]'"))
    sort: Mapped[str] = mapped_column(String(16), default="name", server_default="name")
    sort_field: Mapped[str | None] = mapped_column(String(401), nullable=True)
    direction: Mapped[str | None] = mapped_column(String(4), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )

    @validates("name")
    def _set_name_key(self, _key: str, name: str) -> str:
        self.name_key = name_key(name)
        return name


class ListItem(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A Thing picked into a static list, once per list, at ``position``
    (0, 1, 2… in the list's own order), with an optional short note. It goes
    with its list and with its Thing."""

    __tablename__ = "list_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["list_id", "workspace_id"],
            ["lists.id", "lists.workspace_id"],
            name="fk_list_items_list_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_list_items_thing_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint("list_id", "thing_id", name="uq_list_items_list_thing"),
        # What a reservation's composite foreign key points at.
        UniqueConstraint("id", "workspace_id", name="uq_list_items_id_workspace"),
        Index("ix_list_items_list_position", "list_id", "position"),
        Index("ix_list_items_workspace_thing", "workspace_id", "thing_id"),
    )

    list_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    position: Mapped[int] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class ListReservation(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """A visitor's reservation of a Thing on a static list's public link:
    ``count`` of its quantity, under an optional ``name``, once per visitor
    per item. It goes with its item, and so with its list or its Thing.

    Visitors have no account: ``holder_hash`` is an HMAC, under the app's
    ``JWT_SECRET``, of the visitor's key bound to this list
    (``application.lists.reservations``). No key, IP address or user agent
    is stored, and the hash names no visitor across lists. Exports leave
    reservations out, as they do shares."""

    __tablename__ = "list_reservations"
    __table_args__ = (
        ForeignKeyConstraint(
            ["list_item_id", "workspace_id"],
            ["list_items.id", "list_items.workspace_id"],
            name="fk_list_reservations_item_workspace",
            ondelete="CASCADE",
        ),
        UniqueConstraint("list_item_id", "holder_hash", name="uq_list_reservations_item_holder"),
        CheckConstraint("count >= 1", name="ck_list_reservations_count"),
        CheckConstraint(
            "name IS NULL OR length(name) BETWEEN 1 AND 40",
            name="ck_list_reservations_name",
        ),
    )

    list_item_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    holder_hash: Mapped[str] = mapped_column(String(64))
    name: Mapped[str | None] = mapped_column(String(40), nullable=True)
    count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


DASHBOARD_CARD_KINDS = ("query", "group", "chart")
# How a query card shows its Things in a look of its own (0031): as photo
# tiles, as places with what is in them, with their warranty's end,
# their maintenance due, what their classes miss, or the classes they are in.
# Each takes ``top_n`` (how many it shows) and no field, as ``rows`` does.
DASHBOARD_FORMATS = ("tiles", "places", "warranty", "due", "missing", "classes")
DASHBOARD_AGGREGATES = ("count", "sum", "avg", "top", "rows", *DASHBOARD_FORMATS)
DASHBOARD_TILE_AGGREGATES = ("count", "sum", "avg")
DASHBOARD_COLUMNS = ("wide", "narrow")
DASHBOARD_SPANS = ("column", "row")
DASHBOARD_CHART_BY = ("bought", "added")
DASHBOARD_CHART_STEPS = ("week", "month", "year")


class ListShare(WorkspaceOwnedMixin, Base):
    """A list's public link: anyone holding it reads the list's name and its
    Things' names, statuses, covers and notes (``/l/<token>``), without an
    account. A list has one link or none; a new one replaces it (the old
    one stops working at once), turning it off deletes the row, and it goes
    with its list.

    The token is an HMAC of ``nonce`` under the app's ``JWT_SECRET``, so the
    server can show the link again; the database holds the nonce and the
    token's sha256 (``token_hash``, the lookup key), never the token, and a
    copy of it alone opens nothing. Exports leave shares out: a restored
    list is not shared."""

    __tablename__ = "list_shares"
    __table_args__ = (
        ForeignKeyConstraint(
            ["list_id", "workspace_id"],
            ["lists.id", "lists.workspace_id"],
            name="fk_list_shares_list_workspace",
            ondelete="CASCADE",
        ),
    )

    list_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    nonce: Mapped[str] = mapped_column(String(43))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    # Of the current token: a new link starts again.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    created_by_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    # When someone last opened it, to the hour at most (written once an hour).
    last_viewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Dashboard(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A dashboard (a page of the dashboard) of the workspace, at ``position``
    among those of its scope.

    Without ``owner_id`` it is shared: every member sees it, owners and
    editors change it. With one it is that member's own, seen by them alone,
    and goes with their membership."""

    __tablename__ = "dashboards"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_dashboards_id_workspace"),
        ForeignKeyConstraint(
            ["workspace_id", "owner_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_dashboards_owner_membership",
            ondelete="CASCADE",
        ),
        Index("ix_dashboards_workspace_owner_position", "workspace_id", "owner_id", "position"),
    )

    owner_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    name: Mapped[str] = mapped_column(String(40))
    position: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class DashboardLastOpened(WorkspaceOwnedMixin, Base):
    """The dashboard a member opened last in a workspace; gone with either."""

    __tablename__ = "dashboard_last_opened"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_dashboard_last_opened_membership",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["dashboard_id", "workspace_id"],
            ["dashboards.id", "dashboards.workspace_id"],
            name="fk_dashboard_last_opened_dashboard",
            ondelete="CASCADE",
        ),
    )

    # The workspace's own column (scoped as every workspace table is), first of the key.
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    dashboard_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))


class ScanSession(WorkspaceOwnedMixin, Base):
    """A member's Scan several in a workspace: the Things gathered on the Scan
    page, on any of their devices (``ScanSessionItem``). ``updated_at``: the
    last change; 24 hours after it the session is over. ``added``: how many
    Things it took in, the next one's ``position``. Goes with the membership."""

    __tablename__ = "scan_sessions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_scan_sessions_membership",
            ondelete="CASCADE",
        ),
    )

    # The workspace's own column (scoped as every workspace table is), first of the key.
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    added: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class ScanSessionItem(WorkspaceOwnedMixin, Base):
    """A Thing in a member's Scan several, once, at ``position`` (the newest
    the highest). Goes with the session and with the Thing."""

    __tablename__ = "scan_session_items"
    __table_args__ = (
        ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["scan_sessions.workspace_id", "scan_sessions.user_id"],
            name="fk_scan_session_items_session",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_scan_session_items_thing_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_scan_session_items_workspace_thing", "workspace_id", "thing_id"),
    )

    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    position: Mapped[int] = mapped_column(Integer)
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )


class DashboardCard(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A card of a dashboard, at ``position``, in its ``column`` (or across the
    ``row``), shown unless ``hidden``.

    ``query``: the Things a search finds (``query``; empty, every Thing)
    counted, added up, averaged, the top of them by ``field`` (``price`` or a
    number field as ``class.field``), the first ``top_n`` rows in the search's
    own sort, or the first ``top_n`` of them in a format (``DASHBOARD_FORMATS``).
    ``group``: tiles (``DashboardTile``), each a figure of its own search.
    ``chart``: the Things of ``query`` counted or added up per week, month or
    year (``chart_step``) by when they were bought or added (``chart_by``),
    over the last ``chart_steps``.

    ``list_id`` is the list a ``query`` card was made from by 0030 (its
    search is ``list:"<name>"``), kept for that migration's downgrade only."""

    __tablename__ = "dashboard_cards"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_dashboard_cards_id_workspace"),
        CheckConstraint(f"kind IN {DASHBOARD_CARD_KINDS!r}", name="ck_dashboard_cards_kind"),
        CheckConstraint(f'"column" IN {DASHBOARD_COLUMNS!r}', name="ck_dashboard_cards_column"),
        CheckConstraint(f"span IN {DASHBOARD_SPANS!r}", name="ck_dashboard_cards_span"),
        CheckConstraint(
            f"aggregate IS NULL OR aggregate IN {DASHBOARD_AGGREGATES!r}",
            name="ck_dashboard_cards_aggregate",
        ),
        CheckConstraint(
            "(kind = 'query' AND query IS NOT NULL AND aggregate IS NOT NULL"
            " AND chart_by IS NULL)"
            " OR (kind = 'group' AND list_id IS NULL AND query IS NULL"
            " AND aggregate IS NULL AND field IS NULL AND top_n IS NULL AND chart_by IS NULL)"
            " OR (kind = 'chart' AND list_id IS NULL AND query IS NOT NULL"
            " AND aggregate IN ('count', 'sum') AND top_n IS NULL AND chart_by IS NOT NULL)",
            name="ck_dashboard_cards_shape",
        ),
        CheckConstraint(
            "kind = 'group'"
            f" OR (aggregate IN {('count', 'rows', *DASHBOARD_FORMATS)!r}) = (field IS NULL)",
            name="ck_dashboard_cards_field",
        ),
        CheckConstraint(
            "kind = 'group'"
            f" OR (aggregate IN {('top', 'rows', *DASHBOARD_FORMATS)!r}) = (top_n IS NOT NULL)",
            name="ck_dashboard_cards_top_n",
        ),
        CheckConstraint(
            "top_n IS NULL OR top_n BETWEEN 1 AND 20", name="ck_dashboard_cards_top_n_range"
        ),
        CheckConstraint(
            "(chart_by IS NULL AND chart_step IS NULL AND chart_steps IS NULL)"
            f" OR (chart_by IN {DASHBOARD_CHART_BY!r} AND chart_step IN {DASHBOARD_CHART_STEPS!r}"
            " AND chart_steps BETWEEN 1 AND 60)",
            name="ck_dashboard_cards_chart",
        ),
        ForeignKeyConstraint(
            ["dashboard_id", "workspace_id"],
            ["dashboards.id", "dashboards.workspace_id"],
            name="fk_dashboard_cards_dashboard_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_dashboard_cards_dashboard_position", "dashboard_id", "position"),
    )

    dashboard_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    kind: Mapped[str] = mapped_column(String(8))
    list_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    query: Mapped[str | None] = mapped_column(String(500), nullable=True)
    aggregate: Mapped[str | None] = mapped_column(String(8), nullable=True)
    field: Mapped[str | None] = mapped_column(String(401), nullable=True)
    top_n: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    title: Mapped[str | None] = mapped_column(String(80), nullable=True)
    # Its own icon: a name of the app's icon set or one emoji; none, its usual one.
    icon: Mapped[str | None] = mapped_column(String(32), nullable=True)
    chart_by: Mapped[str | None] = mapped_column(String(8), nullable=True)
    chart_step: Mapped[str | None] = mapped_column(String(8), nullable=True)
    chart_steps: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    position: Mapped[int] = mapped_column(Integer)
    column: Mapped[str] = mapped_column(String(8), default="narrow", server_default="narrow")
    span: Mapped[str] = mapped_column(String(8), default="column", server_default="column")
    click_through: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    hidden: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class DashboardTile(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A tile of a ``group`` card, at ``position``: the Things ``query`` finds
    counted, or their ``field`` added up or averaged, under ``label``.
    ``note`` is a line under the figure; ``{n}`` in it is how many Things
    ``note_query`` finds ("+{n} this week")."""

    __tablename__ = "dashboard_tiles"
    __table_args__ = (
        CheckConstraint(
            f"aggregate IN {DASHBOARD_TILE_AGGREGATES!r}", name="ck_dashboard_tiles_aggregate"
        ),
        CheckConstraint("(aggregate = 'count') = (field IS NULL)", name="ck_dashboard_tiles_field"),
        CheckConstraint("tone IS NULL OR tone = 'brand'", name="ck_dashboard_tiles_tone"),
        ForeignKeyConstraint(
            ["card_id", "workspace_id"],
            ["dashboard_cards.id", "dashboard_cards.workspace_id"],
            name="fk_dashboard_tiles_card_workspace",
            ondelete="CASCADE",
        ),
        Index("ix_dashboard_tiles_card_position", "card_id", "position"),
    )

    card_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True))
    position: Mapped[int] = mapped_column(Integer)
    label: Mapped[str] = mapped_column(String(40))
    query: Mapped[str] = mapped_column(String(500))
    aggregate: Mapped[str] = mapped_column(String(8))
    field: Mapped[str | None] = mapped_column(String(401), nullable=True)
    tone: Mapped[str | None] = mapped_column(String(8), nullable=True)
    note: Mapped[str | None] = mapped_column(String(60), nullable=True)
    note_query: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


IMPORT_STATUSES = ("ready", "queued", "running", "done", "failed")
IMPORT_CONFLICT_POLICIES = ("renumber", "skip")


class ThingImport(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """One uploaded export (Homebox's collection ZIP) and its import into a workspace.

    ``ready``: uploaded and previewed, waiting for the owner's go. ``queued``
    and ``running``: the background worker holds it through the kit's
    ``LeaseQueue`` columns; a worker that dies loses its lease and the next
    one carries on with the Things no attempt has handled (``ThingImportRef``).
    ``done`` or ``failed`` close it; the archive on disk
    goes once it is done or discarded.
    """

    __tablename__ = "thing_imports"
    __table_args__ = (
        CheckConstraint(f"status IN {IMPORT_STATUSES!r}", name="ck_thing_imports_status"),
        CheckConstraint(
            f"conflict_policy IN {IMPORT_CONFLICT_POLICIES!r}",
            name="ck_thing_imports_conflict_policy",
        ),
        CheckConstraint("size_bytes >= 0", name="ck_thing_imports_size"),
        CheckConstraint(
            "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
            name="ck_thing_imports_currency",
        ),
        Index("ix_thing_imports_workspace_created", "workspace_id", "created_at", "id"),
        Index("ix_thing_imports_available", "available_at"),
    )

    source: Mapped[str] = mapped_column(String(16), default="homebox", server_default="homebox")
    status: Mapped[str] = mapped_column(String(16), default="ready", server_default="ready")
    file_name: Mapped[str] = mapped_column(String(200))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    conflict_policy: Mapped[str] = mapped_column(
        String(16), default="renumber", server_default="renumber"
    )
    # What the export's prices are in (Homebox records none); set when it is started.
    currency: Mapped[str | None] = mapped_column(String(3), nullable=True)
    # Tags every Thing the run creates gets, next to its own; set when it is started.
    tags: Mapped[list | None] = mapped_column(json_type(), nullable=True)
    # The Thing its top-level Things go into; none = the top level. No foreign
    # key: one deleted while the import waits leaves them at the top level.
    destination_id: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    # What a Thinginator export's classes and fields do here, as the start chose
    # (``classes`` and ``fields``: an export's id → ``add``, ``skip`` or
    # ``extras``; one not named is added), and the class its run made for the
    # extras (``extras_class_id``), so a run that carries on finds it. None: all added.
    choices: Mapped[dict | None] = mapped_column(json_type(), nullable=True)
    # What the archive holds, measured once at upload (counts, conflicts,
    # warnings), and what the run did so far.
    preview: Mapped[dict] = mapped_column(json_type(), default=dict)
    result: Mapped[dict] = mapped_column(json_type(), default=dict)
    total: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    done: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # The kit's lease columns (``LeaseQueue``); ``available_at`` NULL = not queued.
    lease_token: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    lease_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    available_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    attempt_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ThingImportRef(Base):
    """A Thing of the archive an import has handled (imported, or skipped as a
    conflict), committed with it: an attempt that carries on leaves these out
    by their ``import_ref``, whatever order it reads the archive in. Gone once
    the import is done."""

    __tablename__ = "thing_import_refs"

    import_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("thing_imports.id", ondelete="CASCADE"), primary_key=True
    )
    ref: Mapped[str] = mapped_column(String(120), primary_key=True)


class PushSubscription(UUIDv7PushSubscriptionMixin, Base):
    """A browser's Web Push subscription (the kit's store and routes)."""

    __tablename__ = "push_subscriptions"


# The daily maintenance digest's defaults: off, at 09:00, on Kyiv's clock
# until the browser that turns it on names its own zone.
DIGEST_DEFAULT_AT = time(9, 0)
DIGEST_DEFAULT_ZONE = "Europe/Kyiv"


class MaintenanceDigestSetting(Base):
    """An account's daily maintenance digest over Web Push: whether it gets
    one and at what time, on its Preferences zone's clock (``user_preferences``).
    One per account, for every workspace it is a member of."""

    __tablename__ = "maintenance_digest_settings"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    # No server default: a row is written only by the account's own PUT, with
    # every field. (backend-kit's schema check cannot compare a time default.)
    send_at: Mapped[time] = mapped_column(Time, default=DIGEST_DEFAULT_AT)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class MaintenanceNoticeState(Base):
    """The day an account last got a workspace's digest: claimed before it is
    sent, so a restart or a second replica never sends it twice."""

    __tablename__ = "maintenance_notice_state"

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    workspace_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), primary_key=True
    )
    last_sent_on: Mapped[date] = mapped_column(Date)


class MaintenanceRule(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A maintenance rule: a name and a search. Every Thing the search finds
    is on the Maintenance page under the rule, found anew on each read; no row
    per Thing is kept but its snooze or ignore (``maintenance_rule_things``).
    Goes with the workspace."""

    __tablename__ = "maintenance_rules"
    __table_args__ = (
        UniqueConstraint("id", "workspace_id", name="uq_maintenance_rules_id_workspace"),
    )

    name: Mapped[str] = mapped_column(String(80))
    q: Mapped[str] = mapped_column(String(500))
    # Muted: what it finds still shows under it, but it tells no one (no
    # notification, no digest count, not in the nav's badge).
    muted: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class MaintenanceRuleThing(WorkspaceOwnedMixin, Base):
    """What was done about one Thing under one rule: snoozed until a day
    (hidden before it), ignored (hidden until undone), or both. No row: as
    the search finds it. Goes with the rule and with the Thing."""

    __tablename__ = "maintenance_rule_things"
    __table_args__ = (
        ForeignKeyConstraint(
            ["rule_id", "workspace_id"],
            ["maintenance_rules.id", "maintenance_rules.workspace_id"],
            name="fk_maintenance_rule_things_rule_workspace",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["thing_id", "workspace_id"],
            ["things.id", "things.workspace_id"],
            name="fk_maintenance_rule_things_thing_workspace",
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "ignored OR snoozed_until IS NOT NULL", name="ck_maintenance_rule_things_state"
        ),
        Index("ix_maintenance_rule_things_workspace_thing", "workspace_id", "thing_id"),
    )

    rule_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    thing_id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    snoozed_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    ignored: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )


class MaintenanceRuleNotice(Base):
    """A Thing an account was told matches a rule. The daily notices tell an
    account of each Thing a rule finds that it has no row for, and drop the
    rows of those it no longer finds (edited, snoozed, ignored), so a Thing is
    told of once each time it starts to match: again after a snooze ends."""

    __tablename__ = "maintenance_rule_notices"
    __table_args__ = (Index("ix_maintenance_rule_notices_rule", "rule_id"),)

    user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    rule_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("maintenance_rules.id", ondelete="CASCADE"),
        primary_key=True,
    )
    thing_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("things.id", ondelete="CASCADE"), primary_key=True
    )


class Notification(NotificationMixin, Base):
    """A notification in an account's inbox behind the bell (backend-kit's
    notifications): unique per account by its dedupe key, gone with the
    account or its workspace."""

    __tablename__ = "notifications"


class NotificationDelivery(NotificationDeliveryMixin, Base):
    """A notification on its way to a device (Web Push), retried by the
    delivery worker under a lease."""

    __tablename__ = "notification_deliveries"


class NotificationPreference(NotificationPreferenceMixin, Base):
    """An account's choice of one event on one channel; no row is the
    event's default (app/infrastructure/notifications.py)."""

    __tablename__ = "notification_preferences"


class NotificationSettings(NotificationSettingsMixin, Base):
    """An account's quiet hours, on its zone's clock, and its own ntfy topic
    URL and access token (encrypted with the keyring, never answered)."""

    __tablename__ = "notification_settings"
    # The purpose is part of every stored envelope (0037_encrypted_ntfy_tokens).
    __ntfy_token_type__ = EncryptedText("notification_settings.ntfy_token")


class LabelTemplate(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, UUIDv7ActorAuditMixin, Base):
    """A workspace's own label template for printing labels (Print on
    Niimbot): its ``definition`` as the template editor sends it (JSON;
    app/application/label_templates/definition.py says what it holds), the
    label size it is drawn for (``size``, ``12x40``) and its name, one per
    name whatever its case. Every member prints with it; owners and editors
    change it. Goes with the workspace."""

    __tablename__ = "label_templates"
    __table_args__ = (
        Index("uq_label_templates_workspace_name_key", "workspace_id", "name_key", unique=True),
    )

    name: Mapped[str] = mapped_column(String(80))
    # ``name_key(name)``, kept in step by ``_set_name_key``.
    name_key: Mapped[str] = mapped_column(String(240))
    size: Mapped[str] = mapped_column(String(16))
    definition: Mapped[dict] = mapped_column(json_type())
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, server_default=func.now(), onupdate=utc_now
    )

    @validates("name")
    def _set_name_key(self, _key: str, name: str) -> str:
        self.name_key = name_key(name)
        return name


class LabelTemplateDefault(UUIDv7PrimaryKeyMixin, WorkspaceOwnedMixin, Base):
    """The template a workspace's print dialog starts with for one label size
    (``size``, ``12x40``): a built-in one by its id (``builtin``, ``qr-code``)
    or one of the workspace's own (``template_id``, gone with it). No row: the
    built-in "QR + code"."""

    __tablename__ = "label_template_defaults"
    __table_args__ = (
        UniqueConstraint("workspace_id", "size", name="uq_label_template_defaults_size"),
        CheckConstraint(
            "(builtin IS NULL) <> (template_id IS NULL)",
            name="ck_label_template_defaults_one_template",
        ),
    )

    size: Mapped[str] = mapped_column(String(16))
    builtin: Mapped[str | None] = mapped_column(String(32), nullable=True)
    template_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("label_templates.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
