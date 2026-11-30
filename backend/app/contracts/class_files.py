"""A file of class definitions: what Classes → Export writes and Import reads.

Schema only (classes, their fields in order, field settings, defaults and
what a field follows), never Things or their values, and never an id: a class
is named by its key (``ref_key`` of its name, as the search names it), a field
by its class's key and its own (``server.cpu``), a built-in field by its
section (``purchase.price``). The browser writes and reads it as YAML; the
server takes and returns it as JSON (the browser converts).

``kind: classes`` and its version come first: a later format raises the
version, and a server that does not read it says so instead of guessing.
Version 2 adds the custom fields a workspace gave the built-in classes
(``builtin[].fields``); a file without them is version 1, as before, so a
Thinginator that reads version 1 only still reads it. Version 3 adds a choice
field's ``options``: a file without a choice is 1 or 2, as before. Version 4
adds ``extends``, the key of the class a class extends (a class of the file, or
one the workspace has): a file without it is 1, 2 or 3. Version 5 adds
``counted: true``, a class whose Things are counted: a file without one is 1
to 4. A server refuses keys
it does not know, so a version 1 reader would refuse a file with them: the
version says so by name instead.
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
from pydantic import BeforeValidator, Field, field_validator, model_validator

from app.contracts.classes import (
    CLASS_FIELDS_MAX,
    ChoiceOptions,
    ClassName,
    FieldName,
    FieldType,
    NameTemplate,
    OptionalDescription,
    OptionalUnit,
    SlotMax,
    SlotMin,
    distinct_options,
    options_fit,
    ref_key,
)
from app.contracts.name_templates import field_names, unknown_tokens
from app.contracts.things import BuiltinBlock

CLASS_FILE_KIND = "classes"
# Every version this server reads: Export writes the lowest that holds what
# the file has (``ClassFileOut.version``).
CLASS_FILE_VERSIONS = (1, 2, 3, 4, 5)
# The most classes a file holds: what Export writes and Import reads (a
# workspace with more exports them in parts).
CLASS_FILE_MAX_CLASSES = 500

Key = Annotated[str, bounded_string(min_length=1, max_length=360, single_line=True)]
# ``class.field``: a field of a class in the file, or of a built-in section
# (``details.maker``, ``purchase.price``, ``purchase.<custom field>``).
FieldRef = Annotated[str, bounded_string(min_length=3, max_length=721, single_line=True)]


def _default_text(value: object) -> object:
    # YAML written by hand has ``default: 4`` for a number field: the value as
    # the field stores it, written as text. ``true``/``false`` stay refused
    # here: only a yes/no field takes them (``ClassFileFieldIn._answer``).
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
    # ``choice``: the values it takes, in the order its menu shows them (version 3).
    options: ChoiceOptions = Field(default_factory=list)

    @field_validator("options")
    @classmethod
    def _options_once(cls, options: list[str]) -> list[str]:
        return distinct_options(options)

    @model_validator(mode="before")
    @classmethod
    def _answer(cls, data: object) -> object:
        # ``default: true`` for a yes/no field, as it stores one (``"true"``).
        if isinstance(data, dict) and data.get("type") == "boolean":
            default = data.get("default")
            if isinstance(default, bool):
                return {**data, "default": "true" if default else "false"}
        return data

    @model_validator(mode="after")
    def _fit(self) -> ClassFileFieldIn:
        self.key = _key_of(self.name, self.key, "field")
        try:
            options_fit(self.type.value, self.options, {})
        except ValueError as error:
            raise ValueError(f"{self.key}: {error}") from None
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
    # As ``ClassIn.name_template``: a token naming none of the file's fields
    # (nor ``{class}``, ``{maker}``, ``{model}``, ``{serial}``) answers 422.
    name_template: NameTemplate = None
    fields: Annotated[list[ClassFileFieldIn], bounded_collection(max_length=CLASS_FIELDS_MAX)] = (
        Field(default_factory=list)
    )
    # The key of the class it extends (version 4): a class of the file, or the
    # workspace's of that key. Its template may name that one's fields too.
    extends: Key | None = None
    # Its Things are counted (version 5), as ``ClassIn.counted``.
    counted: bool = False

    @model_validator(mode="after")
    def _fit(self) -> ClassFileClassIn:
        self.key = _key_of(self.name, self.key, "class")
        # A class that extends another may name its fields: checked by the file.
        if self.name_template is not None and self.extends is None:
            unknown = unknown_tokens(self.name_template, field_names(self.fields))
            if unknown:
                named = ", ".join("{" + token + "}" for token in unknown)
                raise ValueError(f"{self.key}: the name template names no field {named}")
        keys = [item.key for item in self.fields]
        twice = sorted({key for key in keys if keys.count(key) > 1})
        if twice:
            raise ValueError(
                f"{self.key}: two fields have the key {twice[0]} (their names differ in "
                "no more than case, spaces and punctuation)"
            )
        return self


class ClassFileBuiltinIn(StrictRequestModel):
    """A built-in class as the workspace has it: the custom fields it added
    (``fields``, as a class's, without slots: a built-in class has none) and
    its fields in the workspace's order, its own by their search key
    (``maker``, ``price``), its custom fields by key."""

    block: BuiltinBlock
    fields: Annotated[list[ClassFileFieldIn], bounded_collection(max_length=CLASS_FIELDS_MAX)] = (
        Field(default_factory=list)
    )
    order: Annotated[list[Key], bounded_collection(max_length=96)]

    @model_validator(mode="after")
    def _fit(self) -> ClassFileBuiltinIn:
        for item in self.fields:
            if item.type is FieldType.ITEM:
                raise ValueError(f"{self.block.value}.{item.key}: a built-in class has no slots")
        keys = [item.key for item in self.fields]
        twice = sorted({key for key in keys if keys.count(key) > 1})
        if twice:
            raise ValueError(
                f"{self.block.value}: two fields have the key {twice[0]} (their names differ "
                "in no more than case, spaces and punctuation)"
            )
        return self


def _versions() -> str:
    *head, last = CLASS_FILE_VERSIONS
    return f"versions {', '.join(map(str, head))} and {last}" if head else f"version {last}"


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
    if version not in CLASS_FILE_VERSIONS or isinstance(version, bool):
        raise ValueError(
            f"the file is version {version!r} of the classes format; this Thinginator reads "
            f"{_versions()} only (export it again from a Thinginator of this "
            "version, or update this one)"
            if version is not None
            else f"the file has no version: {_versions()} are the ones this Thinginator reads"
        )
    return data


class ClassFileIn(StrictRequestModel):
    """A classes file (``kind: classes``, ``version`` 1 to 5)."""

    kind: Literal["classes"]
    version: Literal[1, 2, 3, 4, 5]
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
        by_key = {item.key: item for item in self.classes}
        for item in self.classes:
            chain, current = [item], by_key.get(item.extends or "")
            while current is not None:
                if current in chain:
                    raise ValueError(f"{item.key}: the classes it extends lead back to it")
                chain.append(current)
                current = by_key.get(current.extends or "")
            if item.name_template is None or item.extends is None:
                continue
            if chain[-1].extends is not None and chain[-1].extends not in by_key:
                # It extends a class of the workspace: its fields are checked there.
                continue
            fields = [spec for one in chain for spec in one.fields]
            unknown = unknown_tokens(item.name_template, field_names(fields))
            if unknown:
                named = ", ".join("{" + token + "}" for token in unknown)
                raise ValueError(f"{item.key}: the name template names no field {named}")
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
    options: list[str] | None = None


class ClassFileClassOut(StrictResponseModel):
    key: str
    name: str
    description: str | None = None
    name_template: str | None = None
    fields: list[ClassFileFieldOut]
    extends: str | None = None
    # ``true`` for a counted class (version 5); left out otherwise.
    counted: bool | None = None


class ClassFileBuiltinOut(StrictResponseModel):
    block: BuiltinBlock
    # The custom fields the workspace added to it (none: left out).
    fields: list[ClassFileFieldOut] | None = None
    order: list[str]


class ClassFileOut(StrictResponseModel):
    """What Export writes. Settings at their default are left out (the
    response leaves out what is ``null``), so the file reads short."""

    kind: Literal["classes"] = CLASS_FILE_KIND
    # 5 when a class is counted (``counted``); else 4 when a class extends
    # another (``extends``); else 3 when a field is a choice (``options``);
    # else 2 when a built-in class carries fields (``builtin[].fields``); else 1.
    version: Literal[1, 2, 3, 4, 5] = 1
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


class BuiltinFieldChoice(StrEnum):
    # The file's field is added to the built-in class.
    ADD = "add"
    # It is not: the class stays as it is.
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
    # Add or Skip for each field of a built-in class in the file the
    # workspace's lacks (``ClassImportBuiltinFieldOut``, ``new``), by block and
    # key. One without a choice is added, as the preview's first choice; one
    # the workspace has (``here``) is never added, and Add for one that cannot
    # be (``clash``) is refused (409 ``class.stale``: it changed since the
    # preview, or the preview never offered it).
    builtin_fields: Annotated[
        dict[
            BuiltinBlock,
            Annotated[dict[Key, BuiltinFieldChoice], bounded_collection(max_length=64)],
        ],
        bounded_collection(max_length=2),
    ] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _chosen_in_file(self) -> ClassImportIn:
        carried = {entry.block: {item.key for item in entry.fields} for entry in self.file.builtin}
        for block, choices in self.builtin_fields.items():
            outside = sorted(set(choices) - carried.get(block, set()))
            if outside:
                raise ValueError(
                    f"builtin_fields: the file's {block.value} has no field {outside[0]}"
                )
        return self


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


class BuiltinFieldState(StrEnum):
    # The built-in class has a field of its key and type: nothing to ask.
    HERE = "here"
    # It has none: Add (first) or Skip.
    NEW = "new"
    # It cannot be added (a field of its name of another type, or a name the
    # class's own fields keep): Skip only, ``reason`` says why.
    CLASH = "clash"


class ClassImportBuiltinFieldOut(StrictResponseModel):
    key: str
    name: str
    type: FieldType
    state: BuiltinFieldState
    reason: str | None = None


class ClassImportBuiltinOut(StrictResponseModel):
    block: BuiltinBlock
    name: str
    # The file's custom fields of the class, in its order.
    fields: list[ClassImportBuiltinFieldOut]
    # Entries of the file's order neither this workspace nor the file has a
    # field for: left out.
    unknown: list[str]


class ClassImportPreviewOut(StrictResponseModel):
    create: list[ClassImportNewOut]
    conflicts: list[ClassImportConflictOut]
    builtin: list[ClassImportBuiltinOut]


class ClassImportFieldAddedOut(StrictResponseModel):
    block: BuiltinBlock
    key: str
    name: str


class ClassImportedOut(StrictResponseModel):
    created: list[ClassImportNewOut]
    replaced: list[ClassImportNewOut]
    skipped: list[str]
    # The blocks whose field order was set.
    builtin: list[BuiltinBlock]
    # The fields added to built-in classes.
    added_fields: list[ClassImportFieldAddedOut]
