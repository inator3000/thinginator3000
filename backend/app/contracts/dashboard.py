"""Request and response schemas of the dashboards: a workspace's pages of
cards, each card one of the dashboard's own (built-in), a search's Things
counted, added up, ranked or listed (query), a group of tiles, or a chart."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator, Field, model_validator

from app.contracts.card_icon import ICON_MAX_LENGTH, is_card_icon
from app.contracts.lists import QUERY_MAX_LENGTH
from app.contracts.things import ThingSummaryOut

TITLE_MAX_LENGTH = 80
TOP_MAX = 20
# A group holds one to eight tiles.
TILES_MAX = 8
# A chart's periods at most.
CHART_STEPS_MAX = 60
TILE_LABEL_MAX_LENGTH = 40
TILE_NOTE_MAX_LENGTH = 60
# Where a tile's note shows the count of its ``note_query``.
NOTE_COUNT = "{n}"
# What ``field`` names besides a number field (``class.field``).
PRICE = "price"
# The cards a dashboard holds at most.
DASHBOARD_CARDS_MAX = 24
# Pages a workspace shares, and pages each member has of their own.
DASHBOARDS_MAX = 20
# The cards a layout names at most (a dashboard holds 24; room for a race).
MAX_LAYOUT_KEYS = 64
DASHBOARD_NAME_MAX_LENGTH = 40


class CardAggregate(StrEnum):
    COUNT = "count"
    SUM = "sum"
    AVG = "avg"
    TOP = "top"
    # The first ``top_n`` Things in the search's own sort.
    ROWS = "rows"
    # The formats of the built-in cards, each of the first ``top_n`` Things
    # in the search's own sort: photo tiles (Recently added), places with
    # what is in them (Places), with their warranty's end (Warranties
    # ending), their maintenance due within 30 days or overdue, soonest first
    # (Maintenance due), those missing what their classes require (Needs
    # attention, newest first without a sort), and the classes ranked by how
    # many of the Things are in each (Classes).
    TILES = "tiles"
    PLACES = "places"
    WARRANTY = "warranty"
    DUE = "due"
    MISSING = "missing"
    CLASSES = "classes"


# The aggregates that add up, average or rank by a field.
FIELD_AGGREGATES = frozenset({CardAggregate.SUM, CardAggregate.AVG, CardAggregate.TOP})
# Those that show so many of the Things (``top_n``): a top, rows and the formats.
SHOWN_AGGREGATES = frozenset(CardAggregate) - {
    CardAggregate.COUNT,
    CardAggregate.SUM,
    CardAggregate.AVG,
}


class CardColumn(StrEnum):
    WIDE = "wide"
    NARROW = "narrow"


class CardSpan(StrEnum):
    COLUMN = "column"
    ROW = "row"


class ChartBy(StrEnum):
    """When a chart puts a Thing: the day it was bought, or added."""

    BOUGHT = "bought"
    ADDED = "added"


class ChartStep(StrEnum):
    WEEK = "week"
    MONTH = "month"
    YEAR = "year"


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


CardTitle = Annotated[
    Annotated[
        str,
        bounded_string(
            min_length=1, max_length=TITLE_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


def _icon_shape(value: str | None) -> str | None:
    if value is not None and not is_card_icon(value):
        raise ValueError("An icon is a name from the app's icon set or one emoji")
    return value


# A card's own icon (``card_icon``); none, the card's usual one. A definition
# has the key only when the card has one, so a page without any reads as it
# did before cards had icons.
CardIcon = Annotated[
    Annotated[
        str,
        bounded_string(
            min_length=1, max_length=ICON_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
    AfterValidator(_icon_shape),
    Field(exclude_if=lambda value: value is None),
]
CardField = Annotated[
    Annotated[str, bounded_string(min_length=1, max_length=401, single_line=True)] | None,
    BeforeValidator(_blank_to_none),
]
# A search as the Things page reads it; empty, every Thing.
CardQuery = Annotated[str, bounded_string(max_length=QUERY_MAX_LENGTH, single_line=True)]


def check_shape(aggregate: CardAggregate, field: str | None, top_n: int | None) -> None:
    if (aggregate in FIELD_AGGREGATES) != (field is not None):
        raise ValueError(
            "A sum, an average and a top take a field; a count, rows and a format take none"
        )
    if (aggregate in SHOWN_AGGREGATES) != (top_n is not None):
        raise ValueError(
            "A top, rows and a format take top_n, how many they show; a figure does not"
        )


class DashboardPageOut(StrictResponseModel):
    id: UUID
    name: str
    # ``shared`` with the workspace's members, or the asking member's own.
    scope: Literal["shared", "personal"]
    # Whether the asking member may change its cards.
    can_edit: bool


DashboardName = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=DASHBOARD_NAME_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]


class DashboardIn(StrictRequestModel):
    """A new dashboard, without cards, last of its scope: ``shared`` with the
    workspace (owners and editors), or the member's own (any member)."""

    name: DashboardName
    scope: Literal["shared", "personal"] = "personal"


class DashboardPatch(StrictRequestModel):
    """A new name; ``scope: shared`` makes an owner's or editor's own
    dashboard the workspace's, last of the shared ones."""

    name: DashboardName | None = None
    scope: Literal["shared"] | None = None


class DashboardOrderIn(StrictRequestModel):
    """The shared dashboards, or the member's own, each once, in the order wanted."""

    ids: Annotated[list[UUID], bounded_collection(min_length=1, max_length=MAX_LAYOUT_KEYS)]


class DashboardLastIn(StrictRequestModel):
    id: UUID


class DashboardsOut(StrictResponseModel):
    """The dashboards the asking member sees: the shared ones in their
    order, then their own."""

    dashboards: list[DashboardPageOut]
    # The one they opened last, if it is still there.
    last_id: UUID | None = None
    # Whether they may add shared dashboards (owners and editors).
    can_add_shared: bool


class QueryCardIn(StrictRequestModel):
    """A card of the Things ``query`` finds: counted, added up or averaged by
    ``field``, the ``top_n`` of them by it (``price``, or a number field as
    ``class.field``), or the first ``top_n`` of them in the search's own sort
    (``rows``, or a built-in card's format: ``CardAggregate``). Without a
    title it is called "Things"."""

    kind: Literal["query"] = "query"
    query: CardQuery = ""
    aggregate: CardAggregate
    field: CardField = None
    top_n: Annotated[int | None, Field(ge=1, le=TOP_MAX)] = None
    title: CardTitle = None
    icon: CardIcon = None
    column: CardColumn = CardColumn.NARROW
    span: CardSpan = CardSpan.COLUMN
    click_through: bool = True

    @model_validator(mode="after")
    def _shape(self) -> QueryCardIn:
        check_shape(self.aggregate, self.field, self.top_n)
        return self


TileLabel = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=TILE_LABEL_MAX_LENGTH, strip_whitespace=True, single_line=True
    ),
]
TileNote = Annotated[
    Annotated[
        str,
        bounded_string(
            min_length=1, max_length=TILE_NOTE_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]
TileNoteQuery = Annotated[
    Annotated[str, bounded_string(min_length=1, max_length=QUERY_MAX_LENGTH, single_line=True)]
    | None,
    BeforeValidator(_blank_to_none),
]


class ChartContentIn(StrictRequestModel):
    """A chart's Things (``query``), counted or added up by ``field`` (the
    price, or a number field as ``class.field``) per ``step`` by when they were
    bought or added (``by``), over the last ``steps``, the current one last.
    Without a title it is called "Things"."""

    query: CardQuery = ""
    aggregate: Literal["count", "sum"] = "count"
    field: CardField = None
    by: ChartBy = ChartBy.BOUGHT
    step: ChartStep = ChartStep.MONTH
    steps: Annotated[int, Field(ge=1, le=CHART_STEPS_MAX)] = 12
    title: CardTitle = None
    icon: CardIcon = None
    click_through: bool = True

    @model_validator(mode="after")
    def _shape(self) -> ChartContentIn:
        if (self.aggregate == "sum") != (self.field is not None):
            raise ValueError("A count takes no field; a sum takes one")
        return self


class ChartCardIn(ChartContentIn):
    """A chart at the end of the dashboard: across the wide column by default."""

    kind: Literal["chart"] = "chart"
    column: CardColumn = CardColumn.WIDE
    span: CardSpan = CardSpan.COLUMN


class TileIn(StrictRequestModel):
    """A group's tile: the Things ``query`` finds, counted, or added up or
    averaged by ``field``; ``brand`` draws its figure in the brand colour.
    ``note`` is a line under the figure; ``{n}`` in it stands for the count
    of ``note_query`` ("+{n} this week")."""

    label: TileLabel
    query: CardQuery = ""
    aggregate: Literal["count", "sum", "avg"] = "count"
    field: CardField = None
    tone: Literal["brand"] | None = None
    note: TileNote = None
    note_query: TileNoteQuery = None

    @model_validator(mode="after")
    def _shape(self) -> TileIn:
        check_shape(CardAggregate(self.aggregate), self.field, None)
        if (self.note_query is not None) != (NOTE_COUNT in (self.note or "")):
            raise ValueError(
                "A note says {n} where the count of its note_query shows: both or neither"
            )
        return self


TileList = Annotated[list[TileIn], bounded_collection(min_length=1, max_length=TILES_MAX)]


class GroupCardIn(StrictRequestModel):
    """A group of tiles, each the figure of its own search. Across the row
    by default, as Counts is."""

    kind: Literal["group"] = "group"
    title: CardTitle = None
    icon: CardIcon = None
    tiles: TileList
    column: CardColumn = CardColumn.WIDE
    span: CardSpan = CardSpan.ROW
    click_through: bool = True


class GroupContentIn(StrictRequestModel):
    """A group's title, click-through and tiles, all at once: the tiles sent,
    in their order, replace the ones it has."""

    title: CardTitle = None
    icon: CardIcon = None
    tiles: TileList
    click_through: bool = True


class DashboardCardPatch(StrictRequestModel):
    """Only the fields sent change; an aggregate is sent with the field and
    ``top_n`` it takes."""

    query: CardQuery | None = None
    aggregate: CardAggregate | None = None
    field: CardField = None
    top_n: Annotated[int | None, Field(ge=1, le=TOP_MAX)] = None
    title: CardTitle = None
    # ``null``: back to the card's usual icon.
    icon: CardIcon = None
    click_through: bool | None = None


class DuplicateCardIn(StrictRequestModel):
    """Into ``dashboard_id`` (one the member may change), else the card's own,
    right after it."""

    dashboard_id: UUID | None = None


# A card's id (a page's built-in row went by its key before 0031).
LayoutKey = Annotated[str, bounded_string(min_length=1, max_length=36, single_line=True)]


class LayoutCardIn(StrictRequestModel):
    key: LayoutKey
    column: CardColumn
    span: CardSpan = CardSpan.COLUMN
    hidden: bool = False


class DashboardLayoutIn(StrictRequestModel):
    """Every card of the dashboard, each once, in the order wanted, each with
    its column, span and whether it is hidden."""

    cards: Annotated[list[LayoutCardIn], bounded_collection(max_length=MAX_LAYOUT_KEYS)]

    @model_validator(mode="after")
    def _once(self) -> DashboardLayoutIn:
        keys = [card.key for card in self.cards]
        if len(set(keys)) != len(keys):
            raise ValueError("Each card is named once")
        return self


class CardMoneyOut(StrictResponseModel):
    currency: str
    # The sum or the average of the Things priced in ``currency``.
    amount: Decimal
    things: int


class CardRowOut(StrictResponseModel):
    thing: ThingSummaryOut
    # A top's value; rows have none.
    value: Decimal | None = None
    # With a price: its currency; a number field has none.
    currency: str | None = None
    # ``places``: a few of the Things directly inside, by name, and how many
    # Things are inside at all.
    preview: list[str] | None = None
    descendants: int | None = None


class CardDueOut(StrictResponseModel):
    """A planned maintenance entry of ``due``, with its Thing."""

    id: UUID
    title: str
    scheduled_on: date
    cost: Decimal | None = None
    currency: str | None = None
    thing: ThingSummaryOut


class CardClassOut(StrictResponseModel):
    """A class of ``classes``: how many of the search's Things are in it."""

    id: UUID
    name: str
    things: int


class CardResultOut(StrictResponseModel):
    """What a card or a tile shows, computed on the server. ``error``: its
    search does not read (``query``, with ``message`` and the span
    ``start``..``end`` it is about: a list it names is gone, say), the field
    is gone (``field``), or it took too long (``slow``)."""

    error: Literal["query", "field", "slow"] | None = None
    message: str | None = None
    start: int | None = None
    end: int | None = None
    # The Things the search finds.
    things: int | None = None
    # Of them, those with a value of the field.
    valued: int | None = None
    # A price's sum or average: one line per currency, never converted, the
    # workspace's default currency first.
    lines: list[CardMoneyOut] | None = None
    # A number field's sum or average.
    amount: Decimal | None = None
    unit: str | None = None
    # A top: the Things with the largest values, largest first (by price, in
    # the default currency only; ``others`` counts those priced in another).
    # Rows: the first Things in the search's sort.
    rows: list[CardRowOut] | None = None
    others: int | None = None
    # ``due``: the first entries, how many are due (``things`` counts the
    # Things) and how many of those are overdue.
    entries: list[CardDueOut] | None = None
    due: int | None = None
    overdue: int | None = None
    # ``missing``: whether the workspace has a class at all; ``classes``: its
    # classes, most Things first, and how many it has.
    has_classes: bool | None = None
    classes: list[CardClassOut] | None = None
    class_count: int | None = None
    # ``warranty``: from how many days ahead a warranty's end shows amber,
    # as the workspace says.
    soon_days: int | None = None
    # ``warranty`` of a search without a ``warranty:`` term: the workspace's
    # window it lists, as a search term (``warranty:-7d..+30d``).
    window: str | None = None


class ChartSeriesOut(StrictResponseModel):
    # A price's currency; a count and a number field have none.
    currency: str | None = None
    unit: str | None = None
    # One per period, as ``periods`` has them.
    values: list[Decimal]
    total: Decimal
    # The Things it adds up (with a price in ``currency``, a value of the field).
    things: int


class ChartResultOut(StrictResponseModel):
    """A chart as the server computes it; ``error`` as a card's result has it."""

    error: Literal["query", "field", "slow"] | None = None
    message: str | None = None
    start: int | None = None
    end: int | None = None
    # The first day of each period, oldest first, the current one last.
    periods: list[date] | None = None
    # A price: a series per currency, never converted, the default one first.
    series: list[ChartSeriesOut] | None = None
    # The Things the periods hold.
    things: int | None = None


class TilePreviewOut(StrictResponseModel):
    label: str
    query: str
    aggregate: Literal["count", "sum", "avg"]
    field: str | None = None
    field_label: str | None = None
    tone: Literal["brand"] | None = None
    # ``{n}`` in it stands for ``note_count``.
    note: str | None = None
    note_query: str | None = None
    note_count: int | None = None
    result: CardResultOut


class TileOut(TilePreviewOut):
    id: UUID


class QueryCardDef(QueryCardIn):
    hidden: bool = False


class GroupCardDef(GroupCardIn):
    hidden: bool = False


class ChartCardDef(ChartCardIn):
    hidden: bool = False


CardDef = Annotated[QueryCardDef | GroupCardDef | ChartCardDef, Field(discriminator="kind")]


class DashboardDefinition(StrictRequestModel):
    """A dashboard page as JSON (export, Edit JSON, import): its name and its
    cards in order, each as ``POST /dashboards/{id}/cards`` (``/groups``,
    ``/charts``) takes it, with whether it is hidden. A list, class or field is
    named in a card's search, never by id; nothing else of the workspace is in
    it. Unknown keys are refused."""

    name: DashboardName
    cards: Annotated[list[CardDef], bounded_collection(max_length=DASHBOARD_CARDS_MAX)]


# What ``GET .../definition`` answers in its ``Definition-Digest`` header: the
# definition's sha256, in hex.
DefinitionDigest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$", max_length=64)]


class DashboardDefinitionSaveIn(StrictRequestModel):
    """Edit JSON's Save: the ``definition`` to save and the digest of the one
    the editor was given (``read_digest``, the ``Definition-Digest`` header
    of ``GET /dashboards/{id}/definition``). A page that is no longer what
    was read is not overwritten: 409."""

    read_digest: DefinitionDigest
    definition: DashboardDefinition


class DashboardImportIn(StrictRequestModel):
    """A new page, last of its scope, from a definition: ``shared`` with the
    workspace (owners and editors), or the member's own (any member)."""

    scope: Literal["shared", "personal"] = "personal"
    definition: DashboardDefinition


class DashboardsPageDefinition(StrictRequestModel):
    """One page of all of them as JSON: a page's definition with its
    ``scope`` and, in Edit all
    pages, the ``id`` of the page it is (none: the page of the same name
    and scope, when only one is, or else a new page)."""

    id: UUID | None = None
    name: DashboardName
    scope: Literal["shared", "personal"]
    cards: Annotated[list[CardDef], bounded_collection(max_length=DASHBOARD_CARDS_MAX)]


class DashboardsDefinition(StrictRequestModel):
    """All of a member's pages as JSON (Export all pages, Edit all pages,
    Import): the shared ones in their order, then their own, each as a
    page's definition is. Unknown keys are refused."""

    pages: Annotated[
        list[DashboardsPageDefinition], bounded_collection(max_length=2 * DASHBOARDS_MAX)
    ]

    @model_validator(mode="after")
    def _ids_once(self) -> DashboardsDefinition:
        ids = [page.id for page in self.pages if page.id is not None]
        if len(set(ids)) != len(ids):
            raise ValueError("Each page is in the file once: two pages have the same id")
        return self


class DashboardsDefinitionSaveIn(StrictRequestModel):
    """Edit all pages' Save: the ``definition`` to save, the digest of the
    pages the editor was given (``read_digest``, the ``Definition-Digest``
    header of ``GET /dashboards/definition?editable=true``), and the ids of
    the pages it deletes (those read and left out of ``definition``), each
    once, as the member confirmed them."""

    read_digest: DefinitionDigest
    definition: DashboardsDefinition
    delete: Annotated[list[UUID], bounded_collection(max_length=2 * DASHBOARDS_MAX)] = Field(
        default_factory=list
    )


class DashboardsImportPage(StrictRequestModel):
    """What Import does with one page of the file (``index``, from 0):
    ``add`` it as a new page, last of its scope; ``replace`` the page the
    member may change of the same name in that scope (case and the spaces
    around it aside; only one), which takes its name and cards where it is;
    or ``skip`` it. ``scope``: ``shared`` (owners and editors) or
    ``personal``; none, the scope the file gives the page."""

    index: Annotated[int, Field(ge=0)]
    mode: Literal["add", "replace", "skip"]
    scope: Literal["shared", "personal"] | None = None


class DashboardsImportIn(StrictRequestModel):
    """Import of a file of pages: the file (``definition``; an ``id`` in it
    is not read) and what to do with each of its pages (``pages``: each
    page once, and not all of them skipped). All of it is done, or none."""

    definition: DashboardsDefinition
    pages: Annotated[list[DashboardsImportPage], bounded_collection(max_length=2 * DASHBOARDS_MAX)]


class DashboardCardOut(StrictResponseModel):
    """A card; a built-in row is shown as the ``query`` card it is now, and an
    edit makes it one."""

    # Its id: what a layout names it by.
    key: str
    kind: Literal["query", "group", "chart"]
    id: UUID
    query: str | None = None
    aggregate: CardAggregate | None = None
    field: str | None = None
    # "Price", or the field's name as its class has it.
    field_label: str | None = None
    unit: str | None = None
    top_n: int | None = None
    # A query card's title ("Things" without one of its own); a group's, if any.
    title: str | None = None
    # Its own icon (``CardIcon``); none, the card's usual one.
    icon: str | None = None
    column: CardColumn
    span: CardSpan
    click_through: bool
    hidden: bool = False
    result: CardResultOut | None = None
    tiles: list[TileOut] | None = None
    # A chart's: by when, per what, over how many periods, and what it shows.
    chart_by: ChartBy | None = None
    chart_step: ChartStep | None = None
    chart_steps: int | None = None
    chart: ChartResultOut | None = None


class DashboardCardsOut(StrictResponseModel):
    dashboard: DashboardPageOut
    cards: list[DashboardCardOut]
    # Whether the asking member may change its cards and layout.
    can_edit: bool


class DashboardCardPreviewOut(StrictResponseModel):
    field_label: str | None = None
    unit: str | None = None
    title: str
    result: CardResultOut


class ChartPreviewOut(StrictResponseModel):
    field_label: str | None = None
    unit: str | None = None
    title: str
    chart: ChartResultOut


class GroupPreviewOut(StrictResponseModel):
    title: str | None = None
    tiles: list[TilePreviewOut]
