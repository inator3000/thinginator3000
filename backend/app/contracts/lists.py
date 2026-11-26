"""Request and response schemas of lists: a workspace's named lists of its
Things. A dynamic list is a saved search (what it finds now); a static one
holds the Things put in it, in their own order, each with a short note."""

from __future__ import annotations

import re
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator, Field, model_validator

from app.contracts.things import SortDirection, ThingListItemOut, ThingSort, ThingStatus

MAX_COLUMNS = 40
# The Things a static list holds at most.
MAX_ITEMS = 500
NAME_MAX_LENGTH = 80
QUERY_MAX_LENGTH = 500
TAG_MAX_LENGTH = 64
NOTE_MAX_LENGTH = 200
DESCRIPTION_MAX_LENGTH = 2000
# A built-in column (``name``, ``status``), a class field (``server.ram``) or
# a sum (``sum(price)``, ``sum(server.ram)``; ``total(...)`` is the same).
COLUMN = re.compile(
    r"^(?:[\w-]{1,200}(\.[\w-]{1,200})?|(?:sum|total)\([\w-]{1,200}(\.[\w-]{1,200})?\))$",
    re.IGNORECASE,
)


class ListKind(StrEnum):
    DYNAMIC = "dynamic"
    STATIC = "static"


# A static list's own order, the one its Things were put in and moved to.
MANUAL = "manual"
ListSort = ThingSort | Literal["manual"]


class ReservationMode(StrEnum):
    """Whether a static list's public link takes reservations, and what its
    members see of them: who reserved what (``shown``) or only how many
    (``surprise``)."""

    OFF = "off"
    SHOWN = "shown"
    SURPRISE = "surprise"


RESERVER_NAME_MAX_LENGTH = 40
# A visitor's key, which the page shows as its recovery code: ten Crockford
# base32 characters (50 bits), upper case, without the dashes it is shown with.
VISITOR_KEY = re.compile(r"[0-9A-HJKMNP-TV-Z]{10}")
MAX_RESERVE_COUNT = 1000


class ViewMode(StrEnum):
    ROWS = "rows"
    CARDS = "cards"
    TABLE = "table"


def _column_key(value: str) -> str:
    if not COLUMN.match(value):
        raise ValueError(
            "A column is a built-in one (status), a class field (server.ram) or a sum (sum(price))"
        )
    return value


def _distinct(values: list[str]) -> list[str]:
    if len(set(values)) != len(values):
        raise ValueError("Each column is shown once")
    return values


# The columns Columns holds at the table's left edge after Name: two at most.
MAX_PINS = 2


# The Things table's columns when none are chosen (the frontend's
# ``DEFAULT_COLUMNS``; the CSV export's too).
DEFAULT_COLUMNS = ("name", "class", "place", "status", "quantity")


def shown_pins(columns: list[str], pins: list[str]) -> list[str]:
    """The pins among the columns a list shows: its ``columns``, or with none
    of its own the default ones. A list holds only columns it shows."""

    shown = columns or DEFAULT_COLUMNS
    return [pin for pin in pins if pin in shown]


def _not_name(values: list[str]) -> list[str]:
    if "name" in values:
        raise ValueError("Name is held at the left edge anyway: it is not pinned")
    return values


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


ListName = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=NAME_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
# Plain text that keeps its lines (an address, a date); blank is none.
ListDescription = Annotated[
    Annotated[str, bounded_string(max_length=DESCRIPTION_MAX_LENGTH, strip_whitespace=True)] | None,
    BeforeValidator(_blank_to_none),
]
ColumnKey = Annotated[str, AfterValidator(_column_key)]
ViewColumns = Annotated[
    list[ColumnKey], bounded_collection(max_length=MAX_COLUMNS), AfterValidator(_distinct)
]
ViewPins = Annotated[
    list[ColumnKey],
    bounded_collection(max_length=MAX_PINS),
    AfterValidator(_distinct),
    AfterValidator(_not_name),
]
ViewQuery = Annotated[str, bounded_string(max_length=QUERY_MAX_LENGTH, single_line=True)]
OptionalTag = Annotated[
    Annotated[str, bounded_string(max_length=TAG_MAX_LENGTH, single_line=True)] | None,
    BeforeValidator(_blank_to_none),
]
OptionalSortField = Annotated[
    Annotated[str, AfterValidator(_column_key), bounded_string(max_length=401)] | None,
    BeforeValidator(_blank_to_none),
]


class _ListState(StrictRequestModel):
    q: ViewQuery = ""
    status: ThingStatus | None = None
    place_id: UUID | None = None
    tag: OptionalTag = None
    view: ViewMode = ViewMode.ROWS
    # The table's columns in order; kept whatever ``view`` is.
    columns: ViewColumns = Field(default_factory=list)
    # The columns held at the table's left edge after Name, in order; none
    # unless sent (a list saved before pins has none). Only shown columns:
    # one ``columns`` lacks is left out (``shown_pins``).
    pins: ViewPins = Field(default_factory=list)
    # ``None``: a static list's own order (``manual``), a dynamic one's ``name``.
    sort: ListSort | None = None
    # With ``sort: field``, the class field (``server.ram``); no other sort has one.
    sort_field: OptionalSortField = None
    direction: SortDirection | None = None

    @model_validator(mode="after")
    def _shown_pins(self) -> Self:
        self.pins = shown_pins(self.columns, self.pins)
        return self


# The older sorts with their direction built in; the list refuses the other one.
_BUILT_IN_DIRECTIONS = {
    ThingSort.CREATED_DESC: SortDirection.DESC,
    ThingSort.UPDATED_DESC: SortDirection.DESC,
}


def _check_sort(
    sort: ListSort | None, sort_field: str | None, direction: SortDirection | None
) -> None:
    if sort is None:
        return
    if sort == MANUAL:
        if sort_field is not None or direction is not None:
            raise ValueError("sort manual is the list's own order: no field, no direction")
        return
    if (sort == ThingSort.FIELD) != (sort_field is not None) or (
        sort_field is not None and "." not in sort_field
    ):
        raise ValueError("sort field takes sort_field, a class field as class.field; no other does")
    built_in = _BUILT_IN_DIRECTIONS.get(sort)
    if built_in is not None and direction not in (None, built_in):
        raise ValueError(f"sort {sort.value} sorts {built_in.value} only")


class ListIn(_ListState):
    """A dynamic list takes the search, filters, view, columns and sort; a
    static one only the view, columns and sort (its own order by default)."""

    kind: ListKind = ListKind.DYNAMIC
    name: ListName
    description: ListDescription = None

    @model_validator(mode="after")
    def _kind(self) -> ListIn:
        if self.sort is None:
            self.sort = MANUAL if self.kind == ListKind.STATIC else ThingSort.NAME
        _check_sort(self.sort, self.sort_field, self.direction)
        return self


class ListPatch(StrictRequestModel):
    """Only the fields sent change; a sort is sent with its ``sort_field``.
    A list keeps its kind."""

    name: ListName | None = None
    # ``null`` (or blank) takes it away.
    description: ListDescription = None
    q: ViewQuery | None = None
    status: ThingStatus | None = None
    place_id: UUID | None = None
    tag: OptionalTag = None
    view: ViewMode | None = None
    columns: ViewColumns | None = None
    pins: ViewPins | None = None
    sort: ListSort | None = None
    sort_field: OptionalSortField = None
    direction: SortDirection | None = None
    # A static list's only; a dynamic one is refused (list.reservations_static).
    reservations: ReservationMode | None = None

    @model_validator(mode="after")
    def _sort(self) -> ListPatch:
        sent = self.model_fields_set
        for name in ("sort_field", "direction"):
            if name in sent and "sort" not in sent:
                raise ValueError(f"{name} is sent with its sort")
        for name in ("name", "q", "view", "columns", "pins", "sort", "reservations"):
            if name in sent and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        _check_sort(self.sort, self.sort_field, self.direction)
        return self


class ListOut(StrictResponseModel):
    id: UUID
    kind: ListKind
    name: str
    description: str | None
    # A static list's are empty: it has no search or filters.
    q: str
    status: ThingStatus | None
    place_id: UUID | None
    tag: str | None
    view: ViewMode
    columns: list[str]
    pins: list[str]
    sort: ListSort
    sort_field: str | None
    direction: SortDirection | None
    # How many Things a static list holds; a dynamic one's are found when shown.
    item_count: int | None
    # Whether the list has a public link; only owners and editors read the link.
    shared: bool
    # Whether its link takes reservations; a dynamic list's are ``off``.
    reservations: ReservationMode
    created_at: datetime
    updated_at: datetime


class ListListOut(StrictResponseModel):
    # By name.
    items: list[ListOut]


class ListDeletedOut(StrictResponseModel):
    id: UUID


ItemNote = Annotated[
    Annotated[
        str,
        bounded_string(max_length=NOTE_MAX_LENGTH, strip_whitespace=True, single_line=True),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


class ListItemIn(StrictRequestModel):
    thing_id: UUID
    note: ItemNote = None


class ListItemPatch(StrictRequestModel):
    # ``null`` or blank: no note.
    note: ItemNote


class ListItemOut(StrictResponseModel):
    # The Thing as the Things list shows it, with the class fields asked for.
    thing: ThingListItemOut
    note: str | None
    # Its place in the list's own order, from 0.
    position: int
    added_at: datetime


class ListItemsOut(StrictResponseModel):
    # In the list's sort: its own order (``manual``) or the Things' sort.
    items: list[ListItemOut]
    total: int


class ListItemRemovedOut(StrictResponseModel):
    list_id: UUID
    thing_id: UUID


class ListOrderIn(StrictRequestModel):
    """Every Thing the list holds, each once, in the order wanted."""

    thing_ids: Annotated[list[UUID], bounded_collection(max_length=MAX_ITEMS)]

    @model_validator(mode="after")
    def _once(self) -> ListOrderIn:
        if len(set(self.thing_ids)) != len(self.thing_ids):
            raise ValueError("Each Thing is named once")
        return self


class ListOrderOut(StrictResponseModel):
    thing_ids: list[UUID]


class ThingListRefOut(StrictResponseModel):
    id: UUID
    name: str


class ThingListsOut(StrictResponseModel):
    # The static lists holding the Thing, by name.
    items: list[ThingListRefOut]


class ListShareOut(StrictResponseModel):
    """A list's public link, for its owners and editors."""

    # ``/l/<token>`` on the app's own origin; the same until a new link replaces it.
    path: str
    created_at: datetime
    # When someone last opened it, to the hour; none yet.
    last_viewed_at: datetime | None


class PublicMoneyOut(StrictResponseModel):
    amount: Decimal
    currency: str | None


class PublicThingOut(StrictResponseModel):
    """A Thing as a list's public link shows it: nothing that names where it
    is, what else it holds, or how to find it in the workspace."""

    name: str
    status: ThingStatus
    # The list item's own note (a static list's), not the Thing's notes.
    note: str | None
    # The Thing's own price while it shows its Purchase block.
    price: PublicMoneyOut | None
    # The cover's thumbnail, through the link.
    photo_url: str | None
    # The same cover larger (up to 1280px, never the original), for the dialog.
    photo_large_url: str | None
    # The Thing's Link, an ``http(s)`` address only, while it shows its
    # Purchase block and the workspace does not hide the field.
    link: str | None
    # The rest is the list's reservations (all ``null``, and ``reservable``
    # false, while it takes none). ``ref`` names the item for this link only
    # (a new link, new refs) and is no id of anything.
    ref: str | None
    # Wanted, and on a list that takes reservations.
    reservable: bool
    # How many the list wants (the Thing's quantity), and how many of them
    # are reserved, never more than that.
    wanted: int | None
    reserved: int | None
    # How many the visitor's key reserved (``X-Visitor-Key``); null without one.
    mine: int | None


class PublicListOut(StrictResponseModel):
    name: str
    # Plain text: the page links only its http(s) addresses.
    description: str | None
    kind: ListKind
    # ``table`` reads as ``rows``.
    view: Literal["rows", "cards"]
    things: list[PublicThingOut]
    # More Things than a link shows (a dynamic list that finds a great many).
    truncated: bool
    reservations: ReservationMode
    # The list, for the page's own keeping of a visitor's key: opaque, and
    # the same under a new link. Null while the list takes no reservations.
    visitor_scope: str | None


ReserverName = Annotated[
    Annotated[
        str,
        bounded_string(
            max_length=RESERVER_NAME_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


class ReserveIn(StrictRequestModel):
    """How many of a Thing the visitor reserves (all of theirs, not more),
    and the name the list's members see in ``shown`` mode; none is anonymous."""

    count: int = Field(default=1, ge=1, le=MAX_RESERVE_COUNT)
    name: ReserverName = None


class PublicReservationOut(StrictResponseModel):
    """One Thing's reservations as the link shows them, after a change."""

    ref: str
    reservable: bool
    wanted: int
    reserved: int
    mine: int


class ListReservationOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    # The visitor's own name for it; null is anonymous.
    name: str | None
    count: int
    created_at: datetime


class ListReservationsOut(StrictResponseModel):
    """A list's reservations for its members: every one in ``shown`` mode,
    only how many there are otherwise (``items`` null). Kept while the list
    takes none, and back when it takes them again."""

    reservations: ReservationMode
    # The Things reserved, counted (a reservation of 2 is 2).
    total: int
    items: list[ListReservationOut] | None
