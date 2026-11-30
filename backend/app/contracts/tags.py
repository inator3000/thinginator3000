"""Request and response schemas of a workspace's tags.

A tag may sit under another (``parent_id``), five levels deep at most, and
have an icon (a name of the kit's icon set or one emoji, as a dashboard card's)
and a colour (one of ``TagColor``). A tag without them looks as it always did.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_string,
    normalize_optional_string,
)
from pydantic import AfterValidator, BeforeValidator

from app.contracts.card_icon import ICON_MAX_LENGTH, is_card_icon
from app.contracts.things import TagName

# How deep tags go: a tag at the top is level 1 (as Homebox counts them).
TAG_DEPTH_MAX = 5


class TagColor(StrEnum):
    RED = "red"
    ORANGE = "orange"
    YELLOW = "yellow"
    GREEN = "green"
    TEAL = "teal"
    BLUE = "blue"
    PURPLE = "purple"
    PINK = "pink"
    GREY = "grey"


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


def _icon_shape(value: str | None) -> str | None:
    if value is not None and not is_card_icon(value):
        raise ValueError("An icon is a name from the app's icon set or one emoji")
    return value


TagIcon = Annotated[
    Annotated[
        str,
        bounded_string(
            min_length=1, max_length=ICON_MAX_LENGTH, strip_whitespace=True, single_line=True
        ),
    ]
    | None,
    BeforeValidator(_blank_to_none),
    AfterValidator(_icon_shape),
]


class TagOut(StrictResponseModel):
    id: UUID
    name: str
    # The Things that carry this tag itself (not the tags below it).
    things_count: int
    # The tag it sits under; none at the top.
    parent_id: UUID | None = None
    icon: str | None = None
    color: TagColor | None = None


class TagDeletedOut(StrictResponseModel):
    # The Things the tag was taken off.
    things_count: int
    # The tags that sat under it, now under the tag it sat under (or at the top).
    moved_up: int


class TagCreate(StrictRequestModel):
    """The workspace's tag of this name, whatever its case, made when it has
    none (as a Thing's tags are), with what else is given set on it."""

    name: TagName
    parent_id: UUID | None = None
    icon: TagIcon = None
    color: TagColor | None = None
    # Tags → New tag: make it, or refuse (409 tag.name_taken) when the
    # workspace has a tag of that name already; never change that one.
    create_only: bool = False


class TagPatch(StrictRequestModel):
    """What changes: a key left out stays as it is, ``null`` clears it
    (``parent_id: null`` takes the tag to the top)."""

    parent_id: UUID | None = None
    icon: TagIcon = None
    color: TagColor | None = None
