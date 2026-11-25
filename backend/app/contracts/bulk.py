"""Request and response schemas of the bulk routes: one action over many Things,
answered Thing by Thing."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel, bounded_collection
from pydantic import AfterValidator, Field

from app.contracts.lists import ItemNote
from app.contracts.things import ChildrenPolicy, ThingStatus

# As many as the Things page loads at a time, four times over.
BULK_MAX = 200


def _once(ids: list[UUID]) -> list[UUID]:
    if len(set(ids)) != len(ids):
        raise ValueError("Each Thing is named once")
    return ids


BulkIds = Annotated[
    list[UUID], bounded_collection(min_length=1, max_length=BULK_MAX), AfterValidator(_once)
]


class ThingBulkMoveIn(StrictRequestModel):
    """Every Thing into one parent (``null``: the top level), out of any slot it
    fills, as ``POST /things/{id}/move`` moves one."""

    action: Literal["move"]
    ids: BulkIds
    parent_id: UUID | None


class ThingBulkStatusIn(StrictRequestModel):
    """Every Thing to one status, as ``PATCH /things/{id}`` sets it. ``inside``:
    what each holds, at any depth, takes it too, in that Thing's transaction
    (``PATCH``'s ``status_inside``); ``POST /things:inside`` counts them."""

    action: Literal["status"]
    ids: BulkIds
    status: ThingStatus
    inside: bool = False


class ThingsInsideIn(StrictRequestModel):
    """The Things a status change names (``POST /things:inside``)."""

    ids: BulkIds
    status: ThingStatus


class ThingsInsideOut(StrictResponseModel):
    """How many Things inside those named, at any depth, are not ``status`` yet:
    what marking them with ``status_inside`` / ``inside`` changes besides them.
    One named is not counted as inside another named one; an id the workspace
    does not have holds nothing."""

    count: int


class ThingBulkDeleteIn(StrictRequestModel):
    """Every Thing deleted, as ``DELETE /things/{id}`` deletes one. ``children``
    applies to each that holds others; without it such a Thing fails with
    thing.has_children and stays."""

    action: Literal["delete"]
    ids: BulkIds
    children: ChildrenPolicy | None = None


class ThingBulkClassIn(StrictRequestModel):
    """Every Thing given one more class, after its others, as ``POST
    /things/{id}/classes`` applies it. One that carries it already
    stays as it is (``unchanged``)."""

    action: Literal["class"]
    ids: BulkIds
    class_id: UUID


ThingBulkIn = Annotated[
    ThingBulkMoveIn | ThingBulkStatusIn | ThingBulkDeleteIn | ThingBulkClassIn,
    Field(discriminator="action"),
]


class ThingsExportIn(StrictRequestModel):
    """The Things picked, in one export (``POST /things:export``)."""

    ids: BulkIds
    # With everything inside each of them.
    contents: bool = True
    # History names a Thing that is not in the export as "another thing" or
    # "another place", never by its name nor by its label number.
    hide_outside_names: bool = False


# A column as the Things table names it: ``price``, or a class field, ``server.ram``.
TableColumn = Annotated[str, Field(min_length=1, max_length=401)]


class ThingsCsvIn(StrictRequestModel):
    """The Things picked, as a CSV table (``POST /things.csv``)."""

    ids: BulkIds
    # The table's columns in its order; left out, the table's default ones.
    columns: Annotated[list[TableColumn], bounded_collection(max_length=40)] | None = None
    # A last row per currency with what the owned ones cost together.
    totals: bool = False


class BulkOutcome(StrEnum):
    DONE = "done"
    # Nothing to do: already in the list.
    UNCHANGED = "unchanged"
    FAILED = "failed"


class BulkResultOut(StrictResponseModel):
    id: UUID
    outcome: BulkOutcome
    # A failure's code and message, as the single route would answer them.
    code: str | None = None
    message: str | None = None


class BulkOut(StrictResponseModel):
    """One result per Thing named, in the order named."""

    done: int
    unchanged: int
    failed: int
    results: list[BulkResultOut]


class ListItemsBulkIn(StrictRequestModel):
    """Things put in a static list, last, in the order named, each with the same
    optional note. One already in the list stays as it is (``unchanged``)."""

    thing_ids: BulkIds
    note: ItemNote = None
