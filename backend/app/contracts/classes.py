"""Request and response schemas of classes: templates of fields and slots for Things."""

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
from pydantic import BeforeValidator, Field, field_validator, model_validator

from app.contracts.name_templates import TEMPLATE_MAX_LENGTH


class FieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    # A web address (``http``/``https``): the page links to it.
    URL = "url"
    # A day (``2026-11-29``), no time.
    DATE = "date"
    # One of the field's ``options``.
    CHOICE = "choice"
    # Yes or no (``true``/``false``); left empty, it is not answered.
    BOOLEAN = "boolean"
    # A slot: other Things (children of the Thing) fill it.
    ITEM = "item"


# A choice field's list: at most this many options, each this long at most.
CHOICE_OPTIONS_MAX = 100
CHOICE_OPTION_LENGTH = 64


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


# The names and units of a class are one line (the editor shows each in a
# one-line input): Enter, Tab or a control character answers 422 naming the
# field. The description keeps its lines, like a Thing's notes.
ClassName = Annotated[
    str, bounded_string(min_length=1, max_length=120, strip_whitespace=True, single_line=True)
]
FieldName = Annotated[
    str, bounded_string(min_length=1, max_length=80, strip_whitespace=True, single_line=True)
]
OptionalUnit = Annotated[
    Annotated[str, bounded_string(max_length=16, single_line=True)] | None,
    BeforeValidator(_blank_to_none),
]
OptionalDescription = Annotated[
    Annotated[str, bounded_string(max_length=2000)] | None,
    BeforeValidator(_blank_to_none),
]
# A default value, written as a value of the field is (``FieldValueIn``).
OptionalDefault = Annotated[
    Annotated[str, bounded_string(min_length=1, max_length=2000, strip_whitespace=True)] | None,
    BeforeValidator(_blank_to_none),
]
SlotMin = Annotated[int, Field(ge=0, le=100)]
ChoiceOption = Annotated[
    str,
    bounded_string(
        min_length=1, max_length=CHOICE_OPTION_LENGTH, strip_whitespace=True, single_line=True
    ),
]
ChoiceOptions = Annotated[list[ChoiceOption], bounded_collection(max_length=CHOICE_OPTIONS_MAX)]
OptionRenames = Annotated[
    dict[ChoiceOption, ChoiceOption], bounded_collection(max_length=CHOICE_OPTIONS_MAX)
]


def options_fit(field_type: str, options: list[str], renames: dict[str, str]) -> None:
    if field_type == "choice":
        if not options:
            raise ValueError("a choice field needs at least one option")
        kept = {option.casefold() for option in options}
        if any(new.casefold() not in kept for new in renames.values()):
            raise ValueError("an option is renamed to one of the options")
    elif options or renames:
        raise ValueError("only choice fields have options")


def distinct_options(options: list[str]) -> list[str]:
    keys = [option.casefold() for option in options]
    if len(set(keys)) != len(keys):
        raise ValueError("each option may appear once (in any case)")
    return options


class FieldSourceIn(StrictRequestModel):
    """What a field follows or copies its values from: another field of the
    workspace (``field_id``) or a built-in column (``column``: ``price``,
    ``manufacturer``…), one of the two."""

    field_id: UUID | None = None
    column: Annotated[str, bounded_string(min_length=1, max_length=32)] | None = None

    @model_validator(mode="after")
    def _one_source(self) -> FieldSourceIn:
        if (self.field_id is None) == (self.column is None):
            raise ValueError("name either field_id or column")
        return self


SlotMax = Annotated[int, Field(ge=1, le=1000)]


class ClassFieldIn(StrictRequestModel):
    """One field of a class. ``id`` keeps an existing field (its values and the
    Things in its slot stay through a rename or a move); a field without one is
    new, and an existing field the request leaves out is deleted."""

    id: UUID | None = None
    name: FieldName
    type: FieldType
    # ``number`` only: GB, Hz, ″, W.
    unit: OptionalUnit = None
    # Every type but ``item``: an empty value makes the Thing need attention
    # (saving is never refused).
    required: bool = False
    # ``item`` only: how many Things the slot needs, and at most holds (``null`` = no limit).
    min: SlotMin = 0
    max: SlotMax | None = None
    # ``item`` only: the classes the slot is meant for (none = any thing). A
    # soft rule: a Thing of none of them still goes in, flagged.
    accepts_class_ids: Annotated[list[UUID], bounded_collection(max_length=32)] = Field(
        default_factory=list
    )
    # Every type but ``item``: the value a Thing gets when the class is
    # applied to it (or a new Thing is made with it). Not written into Things
    # that have the class already, unless ``fill_empty``: then each of them with
    # the field empty gets it too, in its history.
    default: OptionalDefault = None
    fill_empty: bool = False
    # Every type but ``item``: the field follows this source. A change
    # of the source on a Thing is written into the field there, in its history,
    # until the field is changed by hand on that Thing. ``null``: it follows
    # nothing (one that followed lives on its own from now on).
    follows: FieldSourceIn | None = None
    # Once, on this save: each Thing the field applies to and leaves empty gets
    # the value it has in this source now, in its history (a duplicate's copy,
    # or the class editor's Copy or follow). A field of the workspace, of this
    # class or another (only Things that have that class have a value there),
    # or a built-in field.
    copy_values_from: FieldSourceIn | None = None
    # ``choice`` only: the values the field takes, in the order its menu and
    # a sort show them (at least one).
    options: ChoiceOptions = Field(default_factory=list)
    # ``choice`` only, on a save of an existing field: options renamed, old
    # name to new (one of ``options``). The Things holding the old one get
    # the new one; an option in use otherwise stays (409 ``class.option_in_use``).
    option_renames: OptionRenames = Field(default_factory=dict)

    @field_validator("options")
    @classmethod
    def _options_once(cls, options: list[str]) -> list[str]:
        return distinct_options(options)

    @model_validator(mode="after")
    def _settings_fit_the_type(self) -> ClassFieldIn:
        options_fit(self.type.value, self.options, self.option_renames)
        if self.type is FieldType.ITEM:
            if self.unit is not None or self.required:
                raise ValueError("an item field has min and max, not unit or required")
            if self.default is not None or self.follows or self.copy_values_from:
                raise ValueError("an item field has no default and follows nothing")
            if self.max is not None and self.max < self.min:
                raise ValueError("max must not be below min")
            if len(set(self.accepts_class_ids)) != len(self.accepts_class_ids):
                raise ValueError("a class may be accepted once")
        else:
            if self.min or self.max is not None or self.accepts_class_ids:
                raise ValueError("only item fields have min, max and accepts_class_ids")
            if self.type is not FieldType.NUMBER and self.unit is not None:
                raise ValueError("only number fields have a unit")
        return self


# The most fields a class takes, a built-in class's added ones too.
CLASS_FIELDS_MAX = 64

ClassFields = Annotated[list[ClassFieldIn], bounded_collection(max_length=CLASS_FIELDS_MAX)]


# What a key name in the search cannot hold: anything but letters, digits, ``_`` and ``-``.
_NOT_NAME = re.compile(r"[^\w-]+", re.UNICODE)


def ref_key(name: str) -> str:
    """How the search names a class or field: any case, every run of spaces or
    punctuation written as one ``_`` (``memory_module`` for "Memory module",
    ``size_in`` for "Size (in)", ``node_js_box`` for "Node.js box")."""

    return "_".join(part for part in _NOT_NAME.split(name.casefold()) if part)


def _distinct_fields(fields: list[ClassFieldIn]) -> list[ClassFieldIn]:
    # Two that the search reads as one would leave the second unreachable.
    names = [ref_key(field.name) for field in fields]
    if len(set(names)) != len(names):
        raise ValueError(
            "field names must differ in more than case, spaces and punctuation: "
            "the search reads them as one"
        )
    ids = [field.id for field in fields if field.id is not None]
    if len(set(ids)) != len(ids):
        raise ValueError("a field id may appear once")
    return fields


# A class's name template, one line (``app.contracts.name_templates``).
NameTemplate = Annotated[
    Annotated[
        str,
        bounded_string(
            min_length=1, max_length=TEMPLATE_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
]


class ClassIn(StrictRequestModel):
    """A whole class (fields in order, see ``ClassFieldIn.id``)."""

    name: ClassName
    description: OptionalDescription = None
    # How the class names its Things nobody named (docs/reference/name-templates.md):
    # ``{class} {maker} {model} {Capacity}``. ``null`` or blank: the default,
    # ``{class} {maker} {model}``; left out of a ``PUT``: kept as it is. A
    # token naming nothing the class has answers 422 ``class.name_template_unknown``.
    name_template: NameTemplate = None
    # Its Things are counted, as consumables are: − and + beside their
    # quantity on their page and in lists; a class extending it counts its
    # Things too. Left out of a ``PUT``: kept as it is.
    counted: bool = False
    fields: ClassFields = Field(default_factory=list)
    # The class it extends (SSD extends Storage): its Things carry that one's
    # fields too, and count as it wherever a class is matched. ``null``: none;
    # left out of a ``PUT``: kept as it is. 404 ``class.parent_not_found``,
    # 409 ``class.parent_loop``, ``class.parent_too_deep``,
    # ``class.field_inherited`` (a field of the name there).
    parent_id: UUID | None = None

    @field_validator("fields")
    @classmethod
    def _distinct(cls, fields: list[ClassFieldIn]) -> list[ClassFieldIn]:
        return _distinct_fields(fields)


class ClassUpdateIn(ClassIn):
    """``PUT`` replaces the class with this one. ``updated_at`` is the class's
    as the editor read it (``ClassOut.updated_at``): a class saved meanwhile
    is not overwritten (409 ``class.stale``), since a field that save added
    would be deleted here with every Thing's value in it."""

    updated_at: datetime
    # A value a field's new type (or a choice's shorter list) cannot hold is
    # kept as an archived value of its Thing; without it such a save answers
    # 409 ``class.field_type_in_use`` / ``class.option_in_use`` (``archivable``).
    archive_unconverted: bool = False
    # A deleted field's values are dropped, with the archived values of fields
    # of its name, instead of being archived.
    discard_values: bool = False
    # A new ``parent_id`` changes every Thing of the class (or of a class
    # extending it); without it such a save answers 409
    # ``class.parent_change_unconfirmed`` with their count (``things``).
    confirm_parent_change: bool = False


BuiltinColumn = Annotated[str, bounded_string(min_length=1, max_length=32, single_line=True)]


class BuiltinFieldType(StrEnum):
    TEXT = "text"
    NUMBER = "number"
    URL = "url"
    DATE = "date"
    CHOICE = "choice"
    BOOLEAN = "boolean"


class BuiltinFieldIn(StrictRequestModel):
    """A custom field of a built-in class: ``ClassFieldIn`` without slots."""

    id: UUID | None = None
    name: FieldName
    type: BuiltinFieldType
    unit: OptionalUnit = None
    required: bool = False
    default: OptionalDefault = None
    fill_empty: bool = False
    follows: FieldSourceIn | None = None
    copy_values_from: FieldSourceIn | None = None
    options: ChoiceOptions = Field(default_factory=list)
    option_renames: OptionRenames = Field(default_factory=dict)

    @field_validator("options")
    @classmethod
    def _options_once(cls, options: list[str]) -> list[str]:
        return distinct_options(options)

    @model_validator(mode="after")
    def _unit_of_numbers(self) -> BuiltinFieldIn:
        if self.type is not BuiltinFieldType.NUMBER and self.unit is not None:
            raise ValueError("only number fields have a unit")
        options_fit(self.type.value, self.options, self.option_renames)
        return self

    def as_class_field(self) -> ClassFieldIn:
        return ClassFieldIn(
            options=self.options,
            option_renames=self.option_renames,
            id=self.id,
            name=self.name,
            type=FieldType(self.type.value),
            unit=self.unit,
            required=self.required,
            default=self.default,
            fill_empty=self.fill_empty,
            follows=self.follows,
            copy_values_from=self.copy_values_from,
        )


class BuiltinClassIn(StrictRequestModel):
    """A built-in class as the workspace has it; ``PUT`` replaces both lists.

    ``hidden_fields``: its own fields (``serial_number``…) the workspace's
    pages leave out; their values stay, and come back with the field.
    Quantity and price (with its currency) cannot be hidden. ``fields``: the
    custom fields Things showing the block fill, like a class's (any type
    but ``item``: a built-in class has no slots).
    ``order``: built-in and custom fields in one order (see the field).
    ``updated_at``: the block's as the editor read it (``BuiltinClassOut``;
    ``null`` while the workspace never changed it). A block saved meanwhile is
    not overwritten: 409 ``class.stale``."""

    updated_at: datetime | None
    hidden_fields: Annotated[list[BuiltinColumn], bounded_collection(max_length=16)] = Field(
        default_factory=list
    )
    fields: Annotated[list[BuiltinFieldIn], bounded_collection(max_length=CLASS_FIELDS_MAX)] = (
        Field(default_factory=list)
    )
    # The block's fields in the order its pages and form show them, built-in
    # and custom mixed: each column by its name (``quantity``) and each custom
    # field by its index in ``fields`` (``0``), every one once. Left out, the
    # fields kept keep their places and new ones go at the end.
    order: Annotated[list[BuiltinColumn | int], bounded_collection(max_length=96)] | None = None

    @field_validator("fields")
    @classmethod
    def _distinct(cls, fields: list[BuiltinFieldIn]) -> list[BuiltinFieldIn]:
        _distinct_fields([field.as_class_field() for field in fields])
        return fields


class ClassRefOut(StrictResponseModel):
    id: UUID
    name: str


class FieldSourceOut(StrictResponseModel):
    """The source a field follows: a field (``field_id``) or a built-in column
    (``column``), and how the class editor names it ("Purchase & warranty →
    Price")."""

    field_id: UUID | None
    column: str | None
    name: str


class ClassFieldOut(StrictResponseModel):
    id: UUID
    name: str
    type: FieldType
    unit: str | None
    required: bool
    min: int
    max: int | None
    accepts_classes: list[ClassRefOut]
    # ``choice``: the values it takes, in order (empty for the other types).
    options: list[str]
    # What a Thing gets in it when the class is applied (``null``: nothing).
    default: str | None
    # The source it follows (``null``: none).
    follows: FieldSourceOut | None
    # What deleting the field (or changing its type) would touch: Things with
    # a value in it, and Things sitting in it as a slot.
    values_count: int
    slotted_count: int


class InheritedFieldOut(ClassFieldOut):
    """A field a class has from a class it extends, read-only there."""

    from_class: ClassRefOut


class ClassOut(StrictResponseModel):
    id: UUID
    name: str
    description: str | None
    # The class it extends, and the fields it has from it (and from what that
    # one extends), root first: before its own on every Thing.
    parent: ClassRefOut | None
    inherited_fields: list[InheritedFieldOut]
    # ``null``: the default, ``{class} {maker} {model}``.
    name_template: str | None
    # Its tokens that name nothing the class has (a field deleted since, as
    # written): they name nothing, and the class editor asks to fix them.
    name_template_unknown: list[str]
    # Its own setting; ``counted_inherited``: a class it extends is counted.
    counted: bool
    counted_inherited: bool
    fields: list[ClassFieldOut]
    # Things the class is applied to.
    things_count: int
    created_at: datetime
    updated_at: datetime


class ClassListOut(StrictResponseModel):
    items: list[ClassOut]


class ClassDeletedOut(StrictResponseModel):
    ok: bool
    # Things the class was removed from (``detach=true``).
    detached_things: int
