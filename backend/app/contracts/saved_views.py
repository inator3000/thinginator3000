"""Request and response schemas of saved views: named ways to look at the Things list."""

from __future__ import annotations

import re
from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator, Field, model_validator

from app.contracts.things import SortDirection, ThingSort, ThingStatus

MAX_COLUMNS = 40
# A built-in column (``name``, ``status``) or a class field (``server.ram``).
_COLUMN = re.compile(r"^[\w-]{1,200}(\.[\w-]{1,200})?$")


class ViewMode(StrEnum):
    ROWS = "rows"
    CARDS = "cards"
    TABLE = "table"


def _column_key(value: str) -> str:
    if not _COLUMN.match(value):
        raise ValueError("A column is a built-in one (status) or a class field (server.ram)")
    return value


def _distinct(values: list[str]) -> list[str]:
    if len(set(values)) != len(values):
        raise ValueError("Each column is shown once")
    return values


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


ViewName = Annotated[
    str, bounded_string(min_length=1, max_length=80, strip_whitespace=True, single_line=True)
]
ColumnKey = Annotated[str, AfterValidator(_column_key)]
ViewColumns = Annotated[
    list[ColumnKey], bounded_collection(max_length=MAX_COLUMNS), AfterValidator(_distinct)
]
ViewQuery = Annotated[str, bounded_string(max_length=500, single_line=True)]
OptionalTag = Annotated[
    Annotated[str, bounded_string(max_length=64, single_line=True)] | None,
    BeforeValidator(_blank_to_none),
]
OptionalSortField = Annotated[
    Annotated[str, AfterValidator(_column_key), bounded_string(max_length=401)] | None,
    BeforeValidator(_blank_to_none),
]


class _ViewState(StrictRequestModel):
    q: ViewQuery = ""
    status: ThingStatus | None = None
    place_id: UUID | None = None
    tag: OptionalTag = None
    view: ViewMode = ViewMode.ROWS
    # The table's columns in order; kept whatever ``view`` is.
    columns: ViewColumns = Field(default_factory=list)
    sort: ThingSort = ThingSort.NAME
    # With ``sort: field``, the class field (``server.ram``); no other sort has one.
    sort_field: OptionalSortField = None
    direction: SortDirection | None = None


# The older sorts with their direction built in; the list refuses the other one.
_BUILT_IN_DIRECTIONS = {
    ThingSort.CREATED_DESC: SortDirection.DESC,
    ThingSort.UPDATED_DESC: SortDirection.DESC,
}


def _check_sort(
    sort: ThingSort | None, sort_field: str | None, direction: SortDirection | None
) -> None:
    if sort is None:
        return
    if (sort == ThingSort.FIELD) != (sort_field is not None) or (
        sort_field is not None and "." not in sort_field
    ):
        raise ValueError("sort field takes sort_field, a class field as class.field; no other does")
    built_in = _BUILT_IN_DIRECTIONS.get(sort)
    if built_in is not None and direction not in (None, built_in):
        raise ValueError(f"sort {sort.value} sorts {built_in.value} only")


class SavedViewIn(_ViewState):
    name: ViewName

    @model_validator(mode="after")
    def _sort(self) -> SavedViewIn:
        _check_sort(self.sort, self.sort_field, self.direction)
        return self


class SavedViewPatch(StrictRequestModel):
    """Only the fields sent change; a sort is sent with its ``sort_field``."""

    name: ViewName | None = None
    q: ViewQuery | None = None
    status: ThingStatus | None = None
    place_id: UUID | None = None
    tag: OptionalTag = None
    view: ViewMode | None = None
    columns: ViewColumns | None = None
    sort: ThingSort | None = None
    sort_field: OptionalSortField = None
    direction: SortDirection | None = None

    @model_validator(mode="after")
    def _sort(self) -> SavedViewPatch:
        sent = self.model_fields_set
        for name in ("sort_field", "direction"):
            if name in sent and "sort" not in sent:
                raise ValueError(f"{name} is sent with its sort")
        for name in ("name", "q", "view", "columns", "sort"):
            if name in sent and getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        _check_sort(self.sort, self.sort_field, self.direction)
        return self


class SavedViewOut(StrictResponseModel):
    id: UUID
    name: str
    q: str
    status: ThingStatus | None
    place_id: UUID | None
    tag: str | None
    view: ViewMode
    columns: list[str]
    sort: ThingSort
    sort_field: str | None
    direction: SortDirection | None
    created_at: datetime
    updated_at: datetime


class SavedViewListOut(StrictResponseModel):
    # By name.
    items: list[SavedViewOut]


class SavedViewDeletedOut(StrictResponseModel):
    id: UUID
