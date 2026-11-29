"""Edit N things (``POST /things:bulk-edit``): one form over many Things, all
together, with a dry run and an undo."""

from __future__ import annotations

import string
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
)
from pydantic import AfterValidator, Field, model_validator

from app.contracts.bulk import BULK_SEARCH_MAX, ExcludeIds, ThingSearchIn
from app.contracts.things import (
    TAGS_MAX,
    FieldValues,
    Quantity,
    TagName,
    ThingStatus,
    _distinct_tags,
    _ThingFields,
)

# The placeholders a name template may hold: the Thing's place in the
# selection (1, 2, …), its name now, its label (``000-012``; none: nothing).
TEMPLATE_FIELDS = ("n", "name", "asset")


def _template(text: str) -> str:
    try:
        parts = list(string.Formatter().parse(text))
    except ValueError:
        raise ValueError("a { or } on its own: write {{ or }} for a brace") from None
    for _literal, field, spec, conversion in parts:
        if field is None:
            continue
        if field not in TEMPLATE_FIELDS:
            raise ValueError(f"{{{field}}} is not a placeholder: use {{n}}, {{name}} or {{asset}}")
        if spec or conversion:
            raise ValueError(f"{{{field}}} takes no format")
    return text


# ``{name} (spare)``, ``Cable {n}``: what each Thing is named, its placeholders
# filled for it. Longer than a name may be, since ``{name}`` may stand for less.
NameTemplate = Annotated[
    str,
    bounded_string(min_length=1, max_length=400, strip_whitespace=True, single_line=True),
    AfterValidator(_template),
]


class EditColumn(StrEnum):
    """A Thing's own field the form may set or clear. The currency goes with
    the price: clearing the price clears it too."""

    NOTES = "notes"
    QUANTITY = "quantity"
    MANUFACTURER = "manufacturer"
    MODEL = "model"
    SERIAL_NUMBER = "serial_number"
    PURCHASED_AT = "purchased_at"
    PRICE = "price"
    VENDOR = "vendor"
    LINK = "link"
    WARRANTY_UNTIL = "warranty_until"


class BulkEditSetIn(_ThingFields):
    """The Thing's own fields every one of them takes, as ``PATCH`` writes them
    (a price without a currency: the Thing's, else the workspace's). Only the
    fields named; a value, never ``null`` (``clear`` empties a field)."""

    quantity: Quantity | None = None

    @model_validator(mode="after")
    def _no_nulls(self) -> BulkEditSetIn:
        for name in self.model_fields_set:
            if getattr(self, name) is None:
                raise ValueError(f"{name}: a value to set, or name the field in clear")
        return self


EditTags = Annotated[
    list[TagName], bounded_collection(max_length=TAGS_MAX), AfterValidator(_distinct_tags)
]


class BulkEditIn(StrictRequestModel):
    """What changes on every Thing; whatever is not named is kept as each has it.

    ``name``: a template (``{n}``, ``{name}``, ``{asset}``; ``{{`` for a brace).
    ``set`` / ``clear``: the Thing's own fields (``clear`` empties one,
    quantity back to 1). ``add_tags`` / ``remove_tags``: whatever their case;
    a Thing keeps its other tags. ``field_values``: text, number and url fields
    of classes every one of them carries (``null`` empties one); a Thing
    without the field fails the edit whole (thing.field_not_applicable)."""

    name: NameTemplate | None = None
    status: ThingStatus | None = None
    set: BulkEditSetIn = Field(default_factory=BulkEditSetIn)
    clear: Annotated[list[EditColumn], bounded_collection(max_length=len(EditColumn))] = Field(
        default_factory=list
    )
    add_tags: EditTags = Field(default_factory=list)
    remove_tags: EditTags = Field(default_factory=list)
    field_values: FieldValues = Field(default_factory=list)

    @model_validator(mode="after")
    def _each_field_once(self) -> BulkEditIn:
        named = set(self.set.model_fields_set)
        both = named & {column.value for column in self.clear}
        if both:
            raise ValueError(f"{min(both)} is both set and cleared")
        if "currency" in named and "price" in {column.value for column in self.clear}:
            raise ValueError("a currency for a price cleared")
        if {tag.casefold() for tag in self.add_tags} & {tag.casefold() for tag in self.remove_tags}:
            raise ValueError("a tag is both added and removed")
        return self

    def is_empty(self) -> bool:
        return not (
            self.name
            or self.status
            or self.set.model_fields_set
            or self.clear
            or self.add_tags
            or self.remove_tags
            or self.field_values
        )


def _once(ids: list[UUID]) -> list[UUID]:
    if len(set(ids)) != len(ids):
        raise ValueError("Each Thing is named once")
    return ids


EditIds = Annotated[
    list[UUID], bounded_collection(min_length=1, max_length=BULK_SEARCH_MAX), AfterValidator(_once)
]


class ThingBulkEditIn(StrictRequestModel):
    """The Things picked (``ids``, in the page's order: ``{n}`` counts them so),
    or every Thing a search finds (``search`` less ``exclude_ids``, by name,
    as ``POST /things:bulk-search`` takes them; ``count`` as the page said it,
    needed to apply). ``dry_run``: what the selection holds and what the edit
    would do; nothing is written."""

    ids: EditIds | None = None
    search: ThingSearchIn | None = None
    exclude_ids: ExcludeIds = Field(default_factory=list)
    count: Annotated[int, Field(ge=1, le=BULK_SEARCH_MAX)] | None = None
    edit: BulkEditIn = Field(default_factory=BulkEditIn)
    dry_run: bool = False

    @model_validator(mode="after")
    def _one_selection(self) -> ThingBulkEditIn:
        if (self.ids is None) == (self.search is None):
            raise ValueError("name either ids or search")
        if self.ids is not None and (self.exclude_ids or self.count is not None):
            raise ValueError("exclude_ids and count go with search")
        if not self.dry_run:
            if self.edit.is_empty():
                raise ValueError("say what to change, or ask a dry run")
            if self.search is not None and self.count is None:
                raise ValueError("count: how many the page said the edit changes")
        return self


# The preview's rows answered at most; the rest are counted (``more_rows``).
PREVIEW_MAX = 100
# The conflicts answered at most; the rest are counted (``more_conflicts``).
CONFLICTS_MAX = 100


class BulkEditChangeOut(StrictResponseModel):
    # ``name``, ``status``, ``tags``, a column (``price``), ``details_shown`` /
    # ``purchase_shown`` (a block shown again), or a class field's id.
    key: str
    # As the page names it: ``Price``, ``Server · RAM``.
    label: str
    was: str | None
    will_be: str | None


class BulkEditRowOut(StrictResponseModel):
    """A Thing the edit changes: was → will be."""

    id: UUID
    name: str
    asset_label: str | None
    changes: list[BulkEditChangeOut]


class BulkEditConflictOut(StrictResponseModel):
    """A Thing the edit cannot be applied to: the code and message its single
    edit would answer. Applying with one fails the edit whole."""

    id: UUID
    name: str
    code: str
    message: str


class BulkEditFieldOut(StrictResponseModel):
    """One of the Things' own fields across the selection: the value all of
    them share (``null``: all empty), or ``mixed``."""

    key: str
    label: str
    value: str | None
    mixed: bool


class BulkEditTagOut(StrictResponseModel):
    name: str
    # How many of the selection carry it.
    count: int


class BulkEditClassFieldOut(StrictResponseModel):
    id: UUID
    name: str
    type: str
    unit: str | None
    # ``choice``: the values it takes, in order (empty for the other types).
    options: list[str]
    value: str | None
    mixed: bool


class BulkEditClassOut(StrictResponseModel):
    """A class every Thing of the selection carries, with its fields (not its
    slots)."""

    id: UUID
    name: str
    fields: list[BulkEditClassFieldOut]


class BulkEditSummaryOut(StrictResponseModel):
    fields: list[BulkEditFieldOut]
    tags: list[BulkEditTagOut]
    classes: list[BulkEditClassOut]


class BulkEditOut(StrictResponseModel):
    """How many the selection holds (``count``), change (``changing``) and
    need nothing (``unchanged``); the first rows of the change and the
    conflicts. A dry run answers ``summary``; an edit applied its
    ``edit_id``, for ``POST /things:bulk-edit/{edit_id}/undo``."""

    count: int
    changing: int
    unchanged: int
    rows: list[BulkEditRowOut]
    more_rows: int
    conflicts: list[BulkEditConflictOut]
    more_conflicts: int
    summary: BulkEditSummaryOut | None
    edit_id: UUID | None


class BulkEditUndoOut(StrictResponseModel):
    """Things put back as they were before the edit (``restored``); deleted
    since (``gone``), they stay deleted."""

    restored: int
    gone: int
