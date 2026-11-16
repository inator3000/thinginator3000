"""Request and response schemas of the dashboard's layout: its cards in order,
the built-in ones and cards from lists, each shown or hidden, shared by the
workspace's members."""

from __future__ import annotations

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
from pydantic import BeforeValidator, Field, model_validator

from app.contracts.lists import ListKind
from app.contracts.things import ThingSummaryOut
from db.models import DASHBOARD_BUILTINS

TITLE_MAX_LENGTH = 80
TOP_MAX = 20
# What ``field`` names besides a number field (``class.field``).
PRICE = "price"
# The built-in cards and the list cards a layout names at most.
MAX_LAYOUT_KEYS = 64


class CardAggregate(StrEnum):
    COUNT = "count"
    SUM = "sum"
    AVG = "avg"
    TOP = "top"


BuiltinKey = Literal[DASHBOARD_BUILTINS]  # type: ignore[valid-type]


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
CardField = Annotated[
    Annotated[str, bounded_string(min_length=1, max_length=401, single_line=True)] | None,
    BeforeValidator(_blank_to_none),
]


def check_shape(aggregate: CardAggregate, field: str | None, top_n: int | None) -> None:
    if (aggregate == CardAggregate.COUNT) != (field is None):
        raise ValueError("A count takes no field; a sum, an average and a top take one")
    if (aggregate == CardAggregate.TOP) != (top_n is not None):
        raise ValueError("A top takes top_n, how many Things it shows; no other card does")


class DashboardCardIn(StrictRequestModel):
    """A card from a list: its Things counted, added up or averaged by
    ``field``, or the ``top_n`` of them by it (``price``, or a number field
    as ``class.field``). Without a title it is called as its list is."""

    list_id: UUID
    aggregate: CardAggregate
    field: CardField = None
    top_n: Annotated[int | None, Field(ge=1, le=TOP_MAX)] = None
    title: CardTitle = None

    @model_validator(mode="after")
    def _shape(self) -> DashboardCardIn:
        check_shape(self.aggregate, self.field, self.top_n)
        return self


class DashboardCardPatch(StrictRequestModel):
    """Only the fields sent change; an aggregate is sent with the field and
    ``top_n`` it takes. A card keeps its list."""

    aggregate: CardAggregate | None = None
    field: CardField = None
    top_n: Annotated[int | None, Field(ge=1, le=TOP_MAX)] = None
    title: CardTitle = None


# A built-in card's key or a list card's id.
LayoutKey = Annotated[str, bounded_string(min_length=1, max_length=36, single_line=True)]


class DashboardLayoutIn(StrictRequestModel):
    """Every card of the dashboard, each once, in the order wanted (a
    built-in one by its key, a list card by its id), and those to hide."""

    order: Annotated[list[LayoutKey], bounded_collection(max_length=MAX_LAYOUT_KEYS)]
    hidden: Annotated[list[LayoutKey], bounded_collection(max_length=MAX_LAYOUT_KEYS)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def _once(self) -> DashboardLayoutIn:
        if len(set(self.order)) != len(self.order):
            raise ValueError("Each card is named once")
        if not set(self.hidden) <= set(self.order):
            raise ValueError("A hidden card is one of the order's")
        return self


class CardListOut(StrictResponseModel):
    id: UUID
    name: str
    kind: ListKind


class CardMoneyOut(StrictResponseModel):
    currency: str
    # The sum or the average of the Things priced in ``currency``.
    amount: Decimal
    things: int


class CardRowOut(StrictResponseModel):
    thing: ThingSummaryOut
    value: Decimal
    # With a price: its currency; a number field has none.
    currency: str | None = None


class CardResultOut(StrictResponseModel):
    """What a list card shows, computed on the server. ``error``: the list's
    search no longer reads (``query``) or the field is gone (``field``)."""

    error: Literal["query", "field"] | None = None
    # The Things of the list.
    things: int | None = None
    # Of them, those with a value of the field.
    valued: int | None = None
    # A price's sum or average: one line per currency, never converted, the
    # workspace's default currency first.
    lines: list[CardMoneyOut] | None = None
    # A number field's sum or average.
    amount: Decimal | None = None
    unit: str | None = None
    # A top: the Things with the largest values, largest first. By price, in
    # the default currency only; ``others`` counts those priced in another.
    rows: list[CardRowOut] | None = None
    others: int | None = None


class DashboardCardOut(StrictResponseModel):
    # A built-in card's ``builtin_key``, a list card's id: what a layout names it by.
    key: str
    kind: Literal["builtin", "list"]
    builtin_key: BuiltinKey | None = None
    id: UUID | None = None
    list: CardListOut | None = None
    aggregate: CardAggregate | None = None
    field: str | None = None
    # "Price", or the field's name as its class has it.
    field_label: str | None = None
    unit: str | None = None
    top_n: int | None = None
    # A list card's own title, else its list's name; ``None`` for a built-in one.
    title: str | None = None
    hidden: bool = False
    result: CardResultOut | None = None


class DashboardCardsOut(StrictResponseModel):
    cards: list[DashboardCardOut]
    # Whether the asking member may change the layout (owners and editors).
    can_edit: bool


class DashboardCardPreviewOut(StrictResponseModel):
    field_label: str | None = None
    unit: str | None = None
    title: str
    result: CardResultOut
