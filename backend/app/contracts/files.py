"""Request and response schemas of Thing photos and documents."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Annotated
from uuid import UUID

from inator_backend_kit import (
    StrictRequestModel,
    StrictResponseModel,
    bounded_string,
)
from pydantic import Field


class DocumentKind(StrEnum):
    MANUAL = "manual"
    RECEIPT = "receipt"
    WARRANTY = "warranty"
    OTHER = "other"


class ThingCoverOut(StrictResponseModel):
    """A Thing's cover: its first photo, through the thumbnail URL."""

    id: UUID
    thumbnail_url: str
    width: int | None
    height: int | None


class PhotoOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    name: str
    content_type: str
    size_bytes: int
    width: int | None
    height: int | None
    is_cover: bool
    # Both answer only with the API's credentials (a bearer token or the
    # session); the thumbnail is a 480 px WebP without metadata.
    thumbnail_url: str
    original_url: str
    created_at: datetime


class PhotoListOut(StrictResponseModel):
    # In the Thing's order; the first is its cover.
    items: list[PhotoOut]
    limit: int


class PhotoOrderIn(StrictRequestModel):
    # Every photo of the Thing exactly once, the new cover first.
    photo_ids: Annotated[list[UUID], Field(min_length=1, max_length=200)]


class DocumentOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    name: str
    kind: DocumentKind | None
    content_type: str
    size_bytes: int
    download_url: str
    created_at: datetime


class DocumentListOut(StrictResponseModel):
    items: list[DocumentOut]
    limit: int


DocumentName = Annotated[
    str, bounded_string(min_length=1, max_length=200, strip_whitespace=True, single_line=True)
]


class DocumentPatch(StrictRequestModel):
    # Each field given is changed; ``kind: null`` clears the kind.
    name: DocumentName | None = None
    kind: DocumentKind | None = None


class FileDeletedOut(StrictResponseModel):
    ok: bool


__all__ = [
    "DocumentKind",
    "DocumentListOut",
    "DocumentOut",
    "DocumentPatch",
    "FileDeletedOut",
    "PhotoListOut",
    "PhotoOrderIn",
    "PhotoOut",
    "ThingCoverOut",
]
