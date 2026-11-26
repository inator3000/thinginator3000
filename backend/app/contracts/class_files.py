"""A file of class definitions: what Classes → Export writes and Import reads.

Schema only (classes, their fields in order, field settings, defaults and
what a field follows), never Things or their values, and never an id: a class
is named by its key (``ref_key`` of its name, as the search names it), a field
by its class's key and its own (``server.cpu``), a built-in field by its
section (``purchase.price``). The browser writes and reads it as YAML; the
server takes and returns it as JSON (the browser converts).

``kind: classes`` and ``version: 1`` come first: a later format raises the
version, and a server that does not read it says so instead of guessing.
"""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_collection,
    bounded_string,
)
from pydantic import BeforeValidator, Field, model_validator

from app.contracts.classes import (
    ClassName,
    FieldName,
    FieldType,
    OptionalDescription,
    OptionalUnit,
    SlotMax,
    SlotMin,
    ref_key,
)
from app.contracts.things import BuiltinBlock

CLASS_FILE_KIND = "classes"
CLASS_FILE_VERSION = 1
# The most classes a file holds: what Export writes and Import reads (a
# workspace with more exports them in parts).
CLASS_FILE_MAX_CLASSES = 500

Key = Annotated[str, bounded_string(min_length=1, max_length=360, single_line=True)]
# ``class.field``: a field of a class in the file, or of a built-in section
# (``details.maker``, ``purchase.price``, ``purchase.<custom field>``).
FieldRef = Annotated[str, bounded_string(min_length=3, max_length=721, single_line=True)]


def _default_text(value: object) -> object:
    # YAML written by hand has ``default: 4`` for a number field: the value as
    # the field stores it, written as text. ``true``/``false`` stay refused.
    if isinstance(value, int | float) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


FileDefault = Annotated[
    Annotated[str, bounded_string(min_length=1, max_length=2000)] | None,
    BeforeValidator(_default_text),
]


def _key_of(name: str, key: str | None, what: str) -> str:
    """The key a class or field goes by: its name's, which a file may repeat."""

    own = ref_key(name)
    if not own:
        raise ValueError(f'the {what} name "{name}" has no letters or digits to make a key of')
    if key is not None and key != own:
        raise ValueError(
            f'the {what} "{name}" has the key {own}, not {key}: a key is its name, '
            "lower case, with _ for spaces and punctuation (leave it out, or fix it)"
        )
    return own


class ClassFileFieldIn(StrictRequestModel):
    """One field of a class in the file, as the class editor has it."""

    key: Key | None = None
    name: FieldName
    type: FieldType
    unit: OptionalUnit = None
    required: bool = False
    min: SlotMin = 0
    max: SlotMax | None = None
    # ``item``: the keys of the classes the slot is meant for (in the file).
    accepts: Annotated[list[Key], bounded_collection(max_length=32)] = Field(default_factory=list)
    default: FileDefault = None
    # ``class.field`` (a field of a class in the file) or a built-in field
    # (``purchase.price``).
    follows: FieldRef | None = None

    @model_validator(mode="after")
    def _fit(self) -> ClassFileFieldIn:
        self.key = _key_of(self.name, self.key, "field")
        if self.type is FieldType.ITEM:
            if self.unit is not None or self.required:
                raise ValueError(f"{self.key}: an item field has min and max, not unit or required")
            if self.default is not None or self.follows is not None:
                raise ValueError(f"{self.key}: an item field has no default and follows nothing")
            if self.max is not None and self.max < self.min:
                raise ValueError(f"{self.key}: max must not be below min")
            if len(set(self.accepts)) != len(self.accepts):
                raise ValueError(f"{self.key}: a class may be accepted once")
        else:
            if self.min or self.max is not None or self.accepts:
                raise ValueError(f"{self.key}: only item fields have min, max and accepts")
            if self.type is not FieldType.NUMBER and self.unit is not None:
                raise ValueError(f"{self.key}: only number fields have a unit")
        return self


class ClassFileClassIn(StrictRequestModel):
    key: Key | None = None
    name: ClassName
    description: OptionalDescription = None
    fields: Annotated[list[ClassFileFieldIn], bounded_collection(max_length=64)] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def _fit(self) -> ClassFileClassIn:
        self.key = _key_of(self.name, self.key, "class")
        keys = [item.key for item in self.fields]
        twice = sorted({key for key in keys if keys.count(key) > 1})
        if twice:
            raise ValueError(
                f"{self.key}: two fields have the key {twice[0]} (their names differ in "
                "no more than case, spaces and punctuation)"
            )
        return self


class ClassFileBuiltinIn(StrictRequestModel):
    """A built-in class's fields in the workspace's order: its own by their
    search key (``maker``, ``price``), its custom fields by key."""

    block: BuiltinBlock
    order: Annotated[list[Key], bounded_collection(max_length=96)]


def _known_format(data: object) -> object:
    # Checked before anything else in the file: a later version may hold what
    # this one would only call unknown.
    if not isinstance(data, dict):
        raise ValueError("a classes file is a mapping with kind, version and classes")
    kind = data.get("kind")
    if kind != CLASS_FILE_KIND:
        raise ValueError(
            f"this is not a classes file: its kind is {kind!r}, not {CLASS_FILE_KIND!r}"
            if kind is not None
            else "this is not a classes file: it has no kind: classes"
        )
    version = data.get("version")
    if version != CLASS_FILE_VERSION or isinstance(version, bool):
        raise ValueError(
            f"the file is version {version!r} of the classes format; this Thinginator reads "
            f"version {CLASS_FILE_VERSION} only (export it again from a Thinginator of this "
            "version, or update this one)"
            if version is not None
            else f"the file has no version: version {CLASS_FILE_VERSION} is the one this "
            "Thinginator reads"
        )
    return data


class ClassFileIn(StrictRequestModel):
    """A classes file (``kind: classes``, ``version: 1``)."""

    kind: Literal["classes"]
    version: Literal[1]
    classes: Annotated[
        list[ClassFileClassIn], bounded_collection(max_length=CLASS_FILE_MAX_CLASSES)
    ] = Field(default_factory=list)
    builtin: Annotated[list[ClassFileBuiltinIn], bounded_collection(max_length=2)] = Field(
        default_factory=list
    )

    @model_validator(mode="before")
    @classmethod
    def _format(cls, data: object) -> object:
        return _known_format(data)

    @model_validator(mode="after")
    def _distinct(self) -> ClassFileIn:
        keys = [item.key for item in self.classes]
        twice = sorted({key for key in keys if keys.count(key) > 1})
        if twice:
            raise ValueError(
                f"two classes have the key {twice[0]} (their names differ in no more than "
                "case, spaces and punctuation)"
            )
        blocks = [item.block for item in self.builtin]
        if len(set(blocks)) != len(blocks):
            raise ValueError("a built-in class's order may be given once")
        return self


# -- written -------------------------------------------------------------------


class ClassFileFieldOut(StrictResponseModel):
    key: str
    name: str
    type: FieldType
    unit: str | None = None
    required: bool | None = None
    min: int | None = None
    max: int | None = None
    accepts: list[str] | None = None
    default: str | None = None
    follows: str | None = None


class ClassFileClassOut(StrictResponseModel):
    key: str
    name: str
    description: str | None = None
    fields: list[ClassFileFieldOut]


class ClassFileBuiltinOut(StrictResponseModel):
    block: BuiltinBlock
    order: list[str]


class ClassFileOut(StrictResponseModel):
    """What Export writes. Settings at their default are left out (the
    response leaves out what is ``null``), so the file reads short."""

    kind: Literal["classes"] = CLASS_FILE_KIND
    version: Literal[1] = CLASS_FILE_VERSION
    classes: list[ClassFileClassOut]
    builtin: list[ClassFileBuiltinOut] | None = None


# -- importing -----------------------------------------------------------------


class ClassConflict(StrEnum):
    # The workspace's class becomes the file's: fields matched by key keep
    # their values, fields the file leaves out are deleted with theirs.
    REPLACE = "replace"
    # The file's class is added under a free name ("Server 2").
    KEEP_BOTH = "keep_both"
    # The workspace's class stays; the file's refer to it.
    SKIP = "skip"


class ClassImportPreviewIn(StrictRequestModel):
    file: ClassFileIn


class ClassResolutionIn(StrictRequestModel):
    """What to do with a conflict, and the workspace's class as the preview
    showed it (its ``updated_at``): a class changed since is not replaced,
    skipped or kept beside the file's (409 ``class.stale``), since the person
    chose for the class they were shown."""

    choice: ClassConflict
    updated_at: datetime


class ClassImportIn(StrictRequestModel):
    """``resolutions``: what to do with each class of the file whose key a
    class of the workspace has (``ClassImportPreviewOut.conflicts``), by key;
    every such class needs one."""

    file: ClassFileIn
    resolutions: Annotated[
        dict[Key, ClassResolutionIn], bounded_collection(max_length=CLASS_FILE_MAX_CLASSES)
    ] = Field(default_factory=dict)
    # Set the built-in classes' field order the file has (``builtin``).
    builtin_order: bool = True


class ClassImportNewOut(StrictResponseModel):
    key: str
    name: str


class ClassImportConflictOut(StrictResponseModel):
    key: str
    name: str
    # The workspace's class of the same key.
    existing_id: UUID
    existing_name: str
    things_count: int
    # Keep both adds the file's class under this name.
    keep_both_name: str
    # Replace deletes these fields of the workspace's class (the file has
    # none of their key), with the values Things hold in them.
    replace_drops: list[str]
    # The class as the preview read it: the import sends it back with the choice.
    updated_at: datetime


class ClassImportBuiltinOut(StrictResponseModel):
    block: BuiltinBlock
    name: str
    # Entries of the file's order this workspace has no field for: left out.
    unknown: list[str]


class ClassImportPreviewOut(StrictResponseModel):
    create: list[ClassImportNewOut]
    conflicts: list[ClassImportConflictOut]
    builtin: list[ClassImportBuiltinOut]


class ClassImportedOut(StrictResponseModel):
    created: list[ClassImportNewOut]
    replaced: list[ClassImportNewOut]
    skipped: list[str]
    builtin: list[BuiltinBlock]
