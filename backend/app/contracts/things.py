"""Request and response schemas of the Things API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    BoundedDate,
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator, Field, field_validator, model_validator
from pydantic_core import PydanticCustomError

from app.contracts.asset_ids import MAX_ASSET_ID, parse_asset_id
from app.contracts.classes import ClassFieldOut, ClassRefOut, FieldSourceOut, FieldType
from app.contracts.currencies import is_currency
from app.contracts.files import ThingCoverOut
from app.contracts.links import OptionalLink
from app.contracts.name_templates import NAME_MAX_LENGTH


class ThingStatus(StrEnum):
    OWNED = "owned"
    WANTED = "wanted"
    GONE = "gone"


class ChildrenPolicy(StrEnum):
    """What deleting a Thing does with the Things inside it."""

    MOVE_TO_PARENT = "move_to_parent"
    DELETE_SUBTREE = "delete_subtree"


class BuiltinBlock(StrEnum):
    """A built-in class: columns of every Thing, shown or hidden per Thing."""

    DETAILS = "details"
    PURCHASE = "purchase"


class ThingSort(StrEnum):
    NAME = "name"
    ADDED = "added"
    PRICE = "price"
    WARRANTY = "warranty"
    # A table's columns: missing values last in both directions, ties by name.
    STATUS = "status"
    QUANTITY = "quantity"
    MAKER = "maker"
    MODEL = "model"
    SERIAL = "serial"
    SHOP = "shop"
    ASSET = "asset"
    BOUGHT = "bought"
    CLASS = "class"
    PLACE = "place"
    # A class field, named by ``sort_field`` (``server.ram``).
    FIELD = "field"
    # Older values, each with its direction built in.
    CREATED_DESC = "created_desc"
    UPDATED_DESC = "updated_desc"


class SortDirection(StrEnum):
    ASC = "asc"
    DESC = "desc"


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


def _upper(value: object) -> object:
    return value.strip().upper() if isinstance(value, str) else value


def _distinct_tags(tags: list[str]) -> list[str]:
    """One tag per name whatever its case; the first spelling wins."""

    seen: set[str] = set()
    distinct = []
    for tag in tags:
        key = tag.casefold()
        if key not in seen:
            seen.add(key)
            distinct.append(tag)
    return distinct


# A Thing's bounds; the Homebox import clamps what it brings to the same ones.
TEXT_MAX_LENGTH = 200
NOTES_MAX_LENGTH = 20_000
TAG_MAX_LENGTH = 64
TAGS_MAX = 32
QUANTITY_MAX = 1_000_000

# Names, labels and the short texts beside them are one line: Enter, Tab or a
# control character answers 422 naming the field. Notes keep their lines.
ThingName = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=NAME_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
# Left out, ``null`` or blank: nobody named the Thing, its class's name
# template names it and keeps the name in step with its values.
AutoThingName = Annotated[ThingName | None, BeforeValidator(_blank_to_none)]
Text200 = Annotated[str, bounded_string(max_length=TEXT_MAX_LENGTH, single_line=True)]
OptionalText200 = Annotated[Text200 | None, BeforeValidator(_blank_to_none)]
Notes = Annotated[str, bounded_string(max_length=NOTES_MAX_LENGTH)]
OptionalNotes = Annotated[Notes | None, BeforeValidator(_blank_to_none)]
STATUS_NOTE_MAX_LENGTH = 500
# Why the status changed ("sold on OLX"): one line, kept on the history entry.
StatusNote = Annotated[
    str,
    bounded_string(max_length=STATUS_NOTE_MAX_LENGTH, single_line=True),
]
OptionalStatusNote = Annotated[StatusNote | None, BeforeValidator(_blank_to_none)]


def _iso_currency(value: str) -> str:
    if not is_currency(value):
        raise PydanticCustomError(
            "currency_unknown",
            "Unknown currency {code}: use an ISO 4217 code such as EUR",
            {"code": value},
        )
    return value


# Any case in, stored upper case; only an ISO 4217 code is a currency.
CurrencyCode = Annotated[
    str, BeforeValidator(_upper), Field(pattern=r"^[A-Z]{3}$"), AfterValidator(_iso_currency)
]
Price = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
# 0 is out of stock: the Thing stays where it is.
Quantity = Annotated[int, Field(ge=0, le=QUANTITY_MAX)]
# How many of a Thing move: at least one.
MovedQuantity = Annotated[int, Field(ge=1, le=QUANTITY_MAX)]


def _asset_id_text(value: object) -> object:
    """A label as Homebox writes it (``"000-001"``) is read as its number."""

    if isinstance(value, str):
        parsed = parse_asset_id(value)
        return value if parsed is None else parsed
    return value


AssetId = Annotated[int, Field(ge=1, le=MAX_ASSET_ID), BeforeValidator(_asset_id_text)]
TagName = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=TAG_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
ThingTags = Annotated[
    list[TagName], bounded_collection(max_length=TAGS_MAX), AfterValidator(_distinct_tags)
]


def _distinct_ids(ids: list[UUID]) -> list[UUID]:
    return list(dict.fromkeys(ids))


ClassIds = Annotated[list[UUID], bounded_collection(max_length=16), AfterValidator(_distinct_ids)]
FieldValue = Annotated[str, bounded_string(max_length=2000, single_line=True)]


class FieldValueIn(StrictRequestModel):
    """A value of a field of one of the Thing's classes (not a slot); numbers
    as text (``"32"``, ``"2.5"``), a ``url`` an ``http://`` or ``https://``
    address, a ``date`` as ``2026-11-29``, a ``choice`` one of its options (in
    any case), a ``boolean`` ``true``/``false`` (or ``yes``/``no``); ``null``
    or blank empties it."""

    field_id: UUID
    value: Annotated[FieldValue | None, BeforeValidator(_blank_to_none)]


def _distinct_fields(values: list[FieldValueIn]) -> list[FieldValueIn]:
    ids = [value.field_id for value in values]
    if len(set(ids)) != len(ids):
        raise ValueError("a field may appear once")
    return values


FieldValues = Annotated[
    list[FieldValueIn], bounded_collection(max_length=128), AfterValidator(_distinct_fields)
]


# The columns each built-in class holds; a request that hides a block cannot
# set them as well.
BUILTIN_COLUMNS = {
    "details_shown": ("manufacturer", "model", "serial_number", "quantity"),
    "purchase_shown": ("purchased_at", "price", "currency", "vendor", "link", "warranty_until"),
}


def _hidden_blocks_left_empty(model: StrictRequestModel, written: set[str]) -> None:
    for flag, columns in BUILTIN_COLUMNS.items():
        if getattr(model, flag) is False and written.intersection(columns):
            raise ValueError(f"{flag} is false: its fields cannot be set in the same request")


class _ThingFields(StrictRequestModel):
    notes: OptionalNotes = None
    manufacturer: OptionalText200 = None
    model: OptionalText200 = None
    serial_number: OptionalText200 = None
    purchased_at: BoundedDate | None = None
    price: Price | None = None
    currency: CurrencyCode | None = None
    vendor: OptionalText200 = None
    # Where it was bought online: an ``http://`` or ``https://`` address.
    link: OptionalLink = None
    warranty_until: BoundedDate | None = None


class ThingIn(_ThingFields):
    name: AutoThingName = None
    parent_id: UUID | None = None
    # The parent's slot (an item field of a class applied to it) the new Thing fills.
    slot_field_id: UUID | None = None
    is_place: bool = False
    status: ThingStatus = ThingStatus.OWNED
    quantity: Quantity = 1
    tags: ThingTags = Field(default_factory=list)
    # Left out: the workspace's next free number. ``null``: none.
    asset_id: AssetId | None = None
    # Classes applied at once, in order; ``field_values`` may fill their fields.
    class_ids: ClassIds = Field(default_factory=list)
    field_values: FieldValues = Field(default_factory=list)
    # Left out: both shown, a new place's Purchase & warranty only with a value
    # in it. ``false`` creates the Thing without the block; its fields stay empty.
    details_shown: bool | None = None
    purchase_shown: bool | None = None

    @model_validator(mode="after")
    def _hidden_blocks_empty(self) -> ThingIn:
        written = {
            name
            for name in self.model_fields_set
            if getattr(self, name) is not None and not (name == "quantity" and self.quantity == 1)
        }
        _hidden_blocks_left_empty(self, written)
        return self


class ThingPatch(_ThingFields):
    """Only the fields sent change; ``null`` clears an optional one. Moving is
    ``POST /api/things/{id}/move``.

    One request saves the whole edit form in one transaction: ``false`` for
    ``details_shown`` / ``purchase_shown`` removes the block (its values
    cleared, quantity back to 1), ``true`` shows it; ``remove_class_ids`` are
    removed with their values (one the Thing no longer carries changes
    nothing), then ``add_class_ids`` applied after the others (one it carries
    already changes nothing); ``field_values`` then fills fields of the classes
    it carries. Only the classes named change: one applied from elsewhere
    meanwhile stays. A request that hides a block cannot set its fields.
    """

    # ``null`` or blank: the class's name template names it from now on.
    name: AutoThingName = None
    is_place: bool | None = None
    status: ThingStatus | None = None
    # Why ``status`` changes; written on the ``status_changed`` history entry,
    # left out when the status stays as it is.
    status_note: OptionalStatusNote = None
    # With ``status``: every Thing inside this one, at any depth, takes it too in
    # this save, each with its own ``status_changed`` entry (the note and the
    # ``container`` it went with). One that has it already stays as it is.
    status_inside: bool = False
    quantity: Quantity | None = None
    tags: ThingTags | None = None
    # ``null`` takes the number off the Thing.
    asset_id: AssetId | None = None
    details_shown: bool | None = None
    purchase_shown: bool | None = None
    remove_class_ids: ClassIds | None = None
    add_class_ids: ClassIds | None = None
    field_values: FieldValues | None = None

    @field_validator(
        "is_place",
        "status",
        "quantity",
        "tags",
        "details_shown",
        "purchase_shown",
        "remove_class_ids",
        "add_class_ids",
        "field_values",
    )
    @classmethod
    def _required_fields_are_not_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null")
        return value

    @model_validator(mode="after")
    def _hidden_blocks_empty(self) -> ThingPatch:
        _hidden_blocks_left_empty(self, set(self.model_fields_set))
        if set(self.remove_class_ids or ()) & set(self.add_class_ids or ()):
            raise ValueError("a class cannot be both removed and added")
        if self.status_note is not None and self.status is None:
            raise ValueError("a status note needs the status it explains")
        if self.status_inside and self.status is None:
            raise ValueError("status_inside needs the status the things inside take")
        return self


class ThingMoveIn(StrictRequestModel):
    """The new parent; ``null`` moves the Thing to the top level. A move leaves
    the Thing's slot unless ``slot_field_id`` names one of the new parent's.

    ``quantity``: how many of it go. Left out, or all of them, the Thing itself
    moves. Fewer splits it: a new Thing of that many (the same in every field,
    with copies of its photos and documents and the next free asset id) goes
    there, and the Thing stays where it is with the rest. ``parent_id`` may be
    the place the Thing is in: the new Thing then stands beside it, a split
    where it is. More than the Thing has now is a 409 ``thing.move_quantity``
    naming how many it has."""

    parent_id: UUID | None
    slot_field_id: UUID | None = None
    quantity: MovedQuantity | None = None


class ThingSlotIn(StrictRequestModel):
    """The parent's item field the Thing fills; ``null`` leaves it just inside."""

    slot_field_id: UUID | None


class ThingClassIn(StrictRequestModel):
    class_id: UUID


class ThingFieldValuesIn(StrictRequestModel):
    """Only the fields named change."""

    values: FieldValues


class SlotOverrideIn(StrictRequestModel):
    """This Thing's own ``min``/``max`` for one item field, in place of the class's."""

    min: Annotated[int, Field(ge=0, le=100)]
    max: Annotated[int, Field(ge=1, le=1000)] | None

    @model_validator(mode="after")
    def _max_not_below_min(self) -> SlotOverrideIn:
        if self.max is not None and self.max < self.min:
            raise ValueError("max must not be below min")
        return self


class ThingRefOut(StrictResponseModel):
    id: UUID
    name: str
    is_place: bool


class ThingPathStepOut(ThingRefOut):
    # A Thing on the way: one gone (sold, given away) can still hold others.
    status: ThingStatus


class ThingSummaryOut(StrictResponseModel):
    id: UUID
    parent_id: UUID | None
    name: str
    # Nobody typed ``name``: its first class's name template gives it.
    name_is_auto: bool
    asset_id: int | None
    # ``asset_id`` as Homebox prints it: ``000-001``.
    asset_label: str | None
    is_place: bool
    status: ThingStatus
    quantity: int
    manufacturer: str | None
    model: str | None
    serial_number: str | None
    purchased_at: date | None
    price: Decimal | None
    currency: str | None
    warranty_until: date | None
    tags: list[str]
    # Ancestors from the top level down to the parent; empty at the top level.
    path: list[ThingPathStepOut]
    # Every Thing directly inside, gone ones too (what a delete or a move acts on).
    children_count: int
    # The Things directly inside that are not gone: what its Inside lists.
    inside_count: int
    # The parent's item field this Thing fills, if any.
    slot_field_id: UUID | None
    classes: list[ClassRefOut]
    # One of its classes (or one they extend) is counted: its quantity has −
    # and + on its page and in lists.
    counted: bool
    # Names of required fields left empty and slots holding fewer Things than
    # their minimum; empty = nothing missing.
    missing_required: list[str]
    # The workspace's built-in fields (``serial_number``, ``warranty_until``…)
    # its pages leave out; their values are kept and still match a search.
    hidden_fields: list[str]
    cover: ThingCoverOut | None
    created_at: datetime
    updated_at: datetime


class SlotStateOut(StrictResponseModel):
    """An item field as this Thing has it."""

    # Effective, after this Thing's own override.
    min: int
    max: int | None
    class_min: int
    class_max: int | None
    overridden: bool
    count: int
    # Required Things still missing: ``max(0, min - count)``.
    missing: int
    # Room left; ``null`` = no limit.
    free: int | None
    accepts_classes: list[ClassRefOut]
    # The Things in the slot, by name.
    children: list[ThingSummaryOut]
    # Those of ``children`` of none of the accepted classes (allowed, flagged).
    off_class_ids: list[UUID]


class ThingFieldOut(StrictResponseModel):
    id: UUID
    name: str
    type: FieldType
    unit: str | None
    required: bool
    # ``choice``: the values it takes, in order (empty for the other types).
    options: list[str]
    # Every field but a slot; numbers as text, a date ``2026-11-29``, a
    # ``boolean`` ``true`` or ``false``.
    value: str | None
    # A required field left empty, or a slot short of its minimum.
    missing: bool
    slot: SlotStateOut | None
    # The source the field follows (``null``: none), as its class says.
    follows: FieldSourceOut | None
    # It follows a source but was changed by hand on this Thing: the
    # source's changes are no longer written into it here.
    unfollowed: bool
    # A field the class has from a class it extends ("from Storage"); ``null``
    # for its own (and a built-in class's).
    from_class: ClassRefOut | None = None


class AppliedClassOut(StrictResponseModel):
    """A class the Thing was given, with the fields of the classes it extends
    first (each once on the page: under the first class that brings it)."""

    id: UUID
    name: str
    description: str | None
    fields: list[ThingFieldOut]


class BuiltinFieldOut(StrictResponseModel):
    # The Thing's own field: ``quantity``, ``price``…
    key: str
    name: str
    # ``text``, ``number``, ``url``, ``date`` or ``money`` (a price with its currency).
    type: str
    # Quantity and price drive totals and counts: they always show.
    hideable: bool
    # Left out of the workspace's pages; the values stay.
    hidden: bool
    # How the search, ``sort:`` and the table name it (``maker``), and the other
    # names the search reads as that key (``manufacturer``).
    query_key: str
    aliases: list[str]


class BuiltinClassOut(StrictResponseModel):
    """Its own fields cannot be renamed, retyped or deleted, nor can the class;
    the workspace may hide some, and add custom fields after them."""

    key: BuiltinBlock
    name: str
    fields: list[BuiltinFieldOut]
    # Fields the workspace added, like a class's (text, number and url only).
    custom_fields: list[ClassFieldOut]
    # Every field in the workspace's order, built-in and custom mixed: a
    # built-in one by its ``key`` (``quantity``), a custom one by its ``id``.
    order: list[str]
    # Things that show it.
    things_count: int
    # The workspace's last change to it (``null``: none yet); a save sends it back.
    updated_at: datetime | None


class BuiltinValuesOut(StrictResponseModel):
    """A Thing's values of the custom fields of each built-in class, whether it
    shows the block or not (a hidden block's are empty)."""

    details: list[ThingFieldOut]
    purchase: list[ThingFieldOut]


class BuiltinOrderOut(StrictResponseModel):
    """Each built-in class's fields in the workspace's order: a built-in one by
    its column (``quantity``), a custom one by its id (``BuiltinClassOut.order``)."""

    details: list[str]
    purchase: list[str]


class BuiltinClassesOut(StrictResponseModel):
    items: list[BuiltinClassOut]


class ThingSlotRefOut(StrictResponseModel):
    """The slot of its parent this Thing fills."""

    field_id: UUID
    field_name: str
    class_id: UUID
    class_name: str
    accepts_classes: list[ClassRefOut]
    # The slot asks for classes this Thing carries none of.
    off_class: bool


class CurrencyTotalOut(StrictResponseModel):
    currency: str
    total: Decimal
    # Things whose price is in the total (Things, not pieces: a Thing of
    # quantity 3 is one).
    things: int


class ContentsValueOut(StrictResponseModel):
    """What the Things below one Thing cost: owned ones with a price, each
    price times its quantity, per currency, never converted. Each list leads
    with the Thing's currency (or the workspace's)."""

    # What fills its slots, with everything below those parts.
    parts: list[CurrencyTotalOut]
    # Everything else below it.
    inside: list[CurrencyTotalOut]
    # ``parts`` and ``inside`` together.
    total: list[CurrencyTotalOut]
    # Its own price times its quantity (empty when it has none or is not
    # owned).
    own: list[CurrencyTotalOut]
    # ``own`` and ``total`` together.
    with_self: list[CurrencyTotalOut]
    # Owned Things below it without a price (places, which have none by
    # nature, and Things without Purchase & warranty aside).
    unpriced: int


class ArchivedRestoreOut(StrictResponseModel):
    """The field of the Thing an archived value goes back into, and what it holds now."""

    class_id: UUID
    class_name: str
    field_id: UUID
    field_name: str
    current: str | None


class ArchivedValueOut(StrictResponseModel):
    """A value the Thing held in a field it lost (its class removed or deleted,
    the field deleted, or its type changed): kept, never searched. ``value``
    as its field stored it, read as ``type``."""

    id: UUID
    class_name: str
    field_name: str
    type: FieldType
    unit: str | None
    value: str
    # ``class_removed``, ``class_deleted``, ``field_deleted``, ``type_changed``,
    # ``option_removed``.
    reason: str
    archived_at: datetime
    # ``null``: no field of the Thing's classes of its name reads it.
    restore: ArchivedRestoreOut | None


class ThingOut(ThingSummaryOut):
    notes: str | None
    # Whether the page shows Details (manufacturer, model, serial number,
    # quantity) and Purchase & warranty. Removing a block clears its values
    # and hides it; a request that writes a value into a hidden one shows it.
    details_shown: bool
    purchase_shown: bool
    vendor: str | None
    link: str | None
    descendants_count: int
    contents_value: ContentsValueOut
    applied_classes: list[AppliedClassOut]
    builtin_fields: BuiltinValuesOut
    builtin_order: BuiltinOrderOut
    slot: ThingSlotRefOut | None
    photos_count: int
    documents_count: int
    # Newest first (``ArchivedValueOut``).
    archived_values: list[ArchivedValueOut]


class ShopSuggestionOut(StrictResponseModel):
    # ``null`` when no Thing of the workspace with a Link on the domain names a Shop.
    shop: str | None


class NextAssetIdOut(StrictResponseModel):
    # ``null`` when the workspace's highest number is the largest there is.
    asset_id: int | None
    asset_label: str | None


class FreeAssetIdOut(StrictResponseModel):
    asset_id: int
    asset_label: str


class FreeAssetIdsOut(StrictResponseModel):
    # In order from the start asked for; fewer than asked past the largest number.
    items: list[FreeAssetIdOut]


class IssuedAssetIdsIn(StrictRequestModel):
    # The highest number of the blank labels added; below the largest there
    # is, so a next free number is left.
    through: int = Field(ge=1, le=MAX_ASSET_ID - 1)
    # The next free number the codes were chosen against: when it has moved
    # since (another device's blank labels, a Thing made), nothing is kept
    # and the answer is 409 ``thing.asset_ids_moved`` with the next free one.
    next: int | None = Field(default=None, ge=1, le=MAX_ASSET_ID)


class ThingListItemOut(ThingSummaryOut):
    # The class fields the request named (``fields=server.ram``), each by the
    # path it was named by: the value as the Thing's page shows it, ``null``
    # where it has none (or its class is not applied, or the path names no
    # field of the workspace's, or a slot).
    fields: dict[str, str | None]


class ThingPageOut(StrictResponseModel):
    items: list[ThingListItemOut]
    next_cursor: str | None
    has_more: bool
    # Every Thing the filters match, across all pages.
    total: int


class ThingChildrenPageOut(ThingPageOut):
    # The Thing these are directly inside, as it was asked for.
    parent_id: UUID


class ThingChildrenOut(StrictResponseModel):
    # One page per parent, in the order the parents were asked for, each once.
    parents: list[ThingChildrenPageOut]


class SlotCandidateOut(StrictResponseModel):
    thing: ThingSummaryOut
    # It sits in another Thing or another slot now: filling moves it.
    will_move: bool


class SlotCandidatesOut(StrictResponseModel):
    accepts_classes: list[ClassRefOut]
    # Loose inside the Thing already: filling only puts them in the slot.
    inside: list[SlotCandidateOut]
    # Things of an accepted class (empty when the slot takes anything).
    accepted: list[SlotCandidateOut]
    others: list[SlotCandidateOut]


class ThingDeletedOut(StrictResponseModel):
    ok: bool
    # Things deleted with it (``delete_subtree``), itself not counted.
    deleted_descendants: int
    # Things it held that now hang from its parent (``move_to_parent``).
    moved_children: int


class PlaceSummaryOut(StrictResponseModel):
    id: UUID
    name: str
    children_count: int
    descendants_count: int
    # A few of the Things directly inside, by name.
    preview: list[str]
    cover: ThingCoverOut | None


class PlacesOut(StrictResponseModel):
    items: list[PlaceSummaryOut]


class PlaceNodeOut(StrictResponseModel):
    id: UUID
    # The nearest place it is in: a place inside a Thing that is not a place
    # hangs from the place above that Thing.
    parent_id: UUID | None
    name: str
    # Where it really is: its ancestors from the top level down to its
    # parent, the Things that are not places included.
    path: list[ThingPathStepOut]
    # A gone place (sold with the shelf, say) is still listed: it can hold others.
    status: ThingStatus
    children_count: int
    # The Things directly inside that are not gone; 0: nothing to show inside.
    inside_count: int
    descendants_count: int
    contents_value: ContentsValueOut
    cover: ThingCoverOut | None


class PlaceTreeOut(StrictResponseModel):
    # Every place, parents before their children, siblings by name. A place
    # inside a non-place Thing has that Thing's nearest place ancestor (or
    # nothing) as ``parent_id``.
    items: list[PlaceNodeOut]


class StatusCountsOut(StrictResponseModel):
    owned: int
    wanted: int
    gone: int


class WarrantyOut(StrictResponseModel):
    thing: ThingSummaryOut
    days_left: int


class MaintenanceDueOut(StrictResponseModel):
    """A planned maintenance entry the dashboard names, with its Thing."""

    id: UUID
    title: str
    scheduled_on: date
    cost: Decimal | None
    currency: str | None
    # Days until ``scheduled_on``; below zero: overdue by that many days.
    days_left: int
    thing: ThingSummaryOut


class ClassCountOut(StrictResponseModel):
    id: UUID
    name: str
    things_count: int


class DashboardOut(StrictResponseModel):
    # Things that are not places; ``status_counts`` and ``added_last_7_days``
    # count the same set, ``places`` the rest.
    things: int
    status_counts: StatusCountsOut
    places: int
    top_level_places: int
    added_last_7_days: int
    recently_added: list[ThingSummaryOut]
    # Owned Things whose warranty ends within the workspace's
    # ``warranty_soon_days`` or ended within its ``warranty_ended_days``.
    warranties_ending: list[WarrantyOut]
    # The ``warranty_soon_days`` that list was picked with: how far ahead it
    # looks, and from how many days left a warranty "ends soon".
    warranty_soon_days: int
    # Planned maintenance of owned Things due within 30 days or overdue (however
    # long ago), the soonest first: the first few, and how many there are.
    maintenance_due: list[MaintenanceDueOut]
    maintenance_due_count: int
    # Of those, the ones whose day has passed (all of them, not only the few named).
    maintenance_overdue_count: int
    # Owned Things with a required field empty or a slot short of its
    # minimum (``missing_required`` says which); the newest few.
    needs_attention_count: int
    needs_attention: list[ThingSummaryOut]
    # Every class with how many Things carry it, most used first.
    classes: list[ClassCountOut]
    # What the owned Things cost (each recorded purchase price times the
    # Thing's quantity), one total per currency, the workspace's default
    # first, then the most used: prices in different currencies are never
    # added together.
    paid_by_currency: list[CurrencyTotalOut]
