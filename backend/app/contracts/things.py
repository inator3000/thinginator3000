"""Request and response schemas of the Things API."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    BoundedDate,
    Notes20000,
    StrictRequestModel,
    StrictResponseModel,
    Tag64,
    bounded_collection,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator, Field, field_validator


class ThingStatus(StrEnum):
    OWNED = "owned"
    WANTED = "wanted"
    GONE = "gone"


class ChildrenPolicy(StrEnum):
    """What deleting a Thing does with the Things inside it."""

    MOVE_TO_PARENT = "move_to_parent"
    DELETE_SUBTREE = "delete_subtree"


class ThingSort(StrEnum):
    NAME = "name"
    CREATED_DESC = "created_desc"
    UPDATED_DESC = "updated_desc"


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


ThingName = Annotated[str, bounded_string(min_length=1, max_length=200, strip_whitespace=True)]
Text200 = Annotated[str, bounded_string(max_length=200)]
OptionalText200 = Annotated[Text200 | None, BeforeValidator(_blank_to_none)]
OptionalNotes = Annotated[Notes20000 | None, BeforeValidator(_blank_to_none)]
CurrencyCode = Annotated[str, BeforeValidator(_upper), Field(pattern=r"^[A-Z]{3}$")]
Price = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Quantity = Annotated[int, Field(ge=1, le=1_000_000)]
ThingTags = Annotated[
    list[Tag64], bounded_collection(max_length=32), AfterValidator(_distinct_tags)
]


class _ThingFields(StrictRequestModel):
    notes: OptionalNotes = None
    manufacturer: OptionalText200 = None
    model: OptionalText200 = None
    serial_number: OptionalText200 = None
    purchased_at: BoundedDate | None = None
    price: Price | None = None
    currency: CurrencyCode | None = None
    vendor: OptionalText200 = None
    warranty_until: BoundedDate | None = None


class ThingIn(_ThingFields):
    name: ThingName
    parent_id: UUID | None = None
    is_place: bool = False
    status: ThingStatus = ThingStatus.OWNED
    quantity: Quantity = 1
    tags: ThingTags = Field(default_factory=list)


class ThingPatch(_ThingFields):
    """Only the fields sent change; ``null`` clears an optional one. Moving is
    ``POST /api/things/{id}/move``."""

    name: ThingName | None = None
    is_place: bool | None = None
    status: ThingStatus | None = None
    quantity: Quantity | None = None
    tags: ThingTags | None = None

    @field_validator("name", "is_place", "status", "quantity", "tags")
    @classmethod
    def _required_fields_are_not_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null")
        return value


class ThingMoveIn(StrictRequestModel):
    """The new parent; ``null`` moves the Thing to the top level."""

    parent_id: UUID | None


class ThingRefOut(StrictResponseModel):
    id: UUID
    name: str
    is_place: bool


class ThingSummaryOut(StrictResponseModel):
    id: UUID
    parent_id: UUID | None
    name: str
    is_place: bool
    status: ThingStatus
    quantity: int
    manufacturer: str | None
    model: str | None
    purchased_at: date | None
    price: Decimal | None
    currency: str | None
    warranty_until: date | None
    tags: list[str]
    # Ancestors from the top level down to the parent; empty at the top level.
    path: list[ThingRefOut]
    children_count: int
    created_at: datetime
    updated_at: datetime


class ThingOut(ThingSummaryOut):
    notes: str | None
    serial_number: str | None
    vendor: str | None
    descendants_count: int


class ThingPageOut(StrictResponseModel):
    items: list[ThingSummaryOut]
    next_cursor: str | None
    has_more: bool
    # Every Thing the filters match, across all pages.
    total: int


class ThingDeletedOut(StrictResponseModel):
    ok: bool
    # Things deleted with it (``delete_subtree``), itself not counted.
    deleted_descendants: int
    # Things it held that now hang from its parent (``move_to_parent``).
    moved_children: int


class ThingEventOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    event_type: str
    payload: dict
    created_by_id: UUID | None
    created_at: datetime


class ThingEventPageOut(StrictResponseModel):
    items: list[ThingEventOut]
    next_cursor: str | None
    has_more: bool


class TagOut(StrictResponseModel):
    id: UUID
    name: str
    things_count: int


class PlaceSummaryOut(StrictResponseModel):
    id: UUID
    name: str
    children_count: int
    descendants_count: int
    # A few of the Things directly inside, by name.
    preview: list[str]


class PlacesOut(StrictResponseModel):
    items: list[PlaceSummaryOut]


class PlaceNodeOut(StrictResponseModel):
    id: UUID
    parent_id: UUID | None
    name: str
    children_count: int
    descendants_count: int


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


class DashboardOut(StrictResponseModel):
    things: int
    status_counts: StatusCountsOut
    places: int
    top_level_places: int
    added_last_7_days: int
    recently_added: list[ThingSummaryOut]
    # Owned Things whose warranty ends within 60 days or ended within the last 30.
    warranties_ending: list[WarrantyOut]
    # Owned non-place Things with no purchase date or no price.
    needs_attention_count: int
    needs_attention: list[ThingSummaryOut]
