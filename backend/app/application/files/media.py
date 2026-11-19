"""What an uploaded file really is, judged by its bytes, and photo thumbnails.

The client's ``Content-Type`` and file name are never trusted: a photo is
whatever backend-kit's ``PhotoDecoder`` decodes (JPEG, PNG, WebP, AVIF), a
document is a PDF by its signature, one of those images, or UTF-8 text
without NUL bytes that is not markup. Everything else (HTML, SVG, archives,
executables) is refused, so nothing the server hands back can run in a
browser. The decoding itself (one at a time, a per-format pixel budget
against the container's 1 GiB, thumbnail-scale decoding, the refused JPEG
frames) is the kit's.

The kit's one-at-a-time slot is a thread lock: a photo queued behind it
would hold one of the worker threads every ``anyio.to_thread`` call shares
(downloads, file writes, the import). ``decode_photo`` waits for the decode
slot of the process on the event loop instead and only then takes a thread,
so the kit's lock is never contended.

A photo the decoder raises on with something other than its refusal is
refused all the same (``_decode``): one damaged upload answers 422, and an
import skips it instead of stopping at that Thing on every attempt.
"""

from __future__ import annotations

import asyncio
import logging
import struct
import weakref
from collections.abc import Callable
from dataclasses import dataclass

import anyio
from inator_backend_kit import photos
from inator_backend_kit.errors import ApplicationError
from inator_backend_kit.photos import PDF_TYPE, TEXT_TYPE, sha256

from app.application.errors import unsupported_file
from app.application.text import one_line

THUMBNAIL_EDGE = 480
DECODER = photos.PhotoDecoder(refuse=unsupported_file, thumbnail_edge=THUMBNAIL_EDGE)
# The most pixels a photo is decoded at, per format (the kit's budget, read
# at every decode).
MAX_DECODED_PIXELS = DECODER.max_decoded_pixels
THUMBNAIL_TYPE = photos.VARIANT_TYPE
# A list's public link shows a Thing's cover larger in its dialog: a WebP of
# at most this edge, upright and without metadata (never the original).
PREVIEW_EDGE = 1280
PREVIEW_DECODER = photos.PhotoDecoder(
    refuse=unsupported_file, thumbnail_edge=THUMBNAIL_EDGE, preview_edge=PREVIEW_EDGE
)
LOGGER = logging.getLogger(__name__)
_DECODE_SLOTS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, anyio.CapacityLimiter] = (
    weakref.WeakKeyDictionary()
)
# What Pillow raises on a damaged photo: the kit's decoder refuses the first
# three itself; the others escape it from turning a photo upright whose EXIF
# holds a tag of an unexpected type (``struct.error``, ``TypeError``,
# ``AttributeError``) and from an AVIF frame that fails to decode
# (``RuntimeError``). Those four are also what a fault of the app or the kit
# raises, so a refusal here is logged with its cause: a decoder broken for
# every photo shows in the log, not only as uploads refused.
_UNDECODABLE = (
    OSError,
    ValueError,
    SyntaxError,
    struct.error,
    TypeError,
    AttributeError,
    RuntimeError,
)


@dataclass(frozen=True)
class Photo:
    content_type: str
    width: int
    height: int
    thumbnail: bytes


def photo(data: bytes) -> Photo:
    """Decode a photo at thumbnail scale, apply its EXIF orientation and make
    the list thumbnail (no metadata; the original is kept byte for byte)."""

    made = _decode(DECODER.decode, data)
    return Photo(made.content_type, made.width, made.height, made.thumbnail)


def _decode[T](decode: Callable[[bytes], T], data: bytes) -> T:
    try:
        return decode(data)
    except ApplicationError:
        raise
    except _UNDECODABLE as error:
        LOGGER.warning(
            "A photo failed to decode and is refused error=%s", type(error).__name__, exc_info=error
        )
        raise unsupported_file() from error


def _decode_slot() -> anyio.CapacityLimiter:
    loop = asyncio.get_running_loop()
    slot = _DECODE_SLOTS.get(loop)
    if slot is None:
        slot = _DECODE_SLOTS[loop] = anyio.CapacityLimiter(1)
    return slot


async def decode_photo(data: bytes) -> Photo:
    """``photo`` on a worker thread, one at a time in the process; waiting
    for the slot holds no thread."""

    return await anyio.to_thread.run_sync(photo, data, limiter=_decode_slot())


async def decode_preview(data: bytes) -> bytes:
    """The preview of a stored photo (``PREVIEW_EDGE``, no metadata), made on
    a worker thread one decode at a time, as ``decode_photo``."""

    made = await anyio.to_thread.run_sync(
        _decode, PREVIEW_DECODER.decode, data, limiter=_decode_slot()
    )
    if made.preview is None:  # the decoder always makes one with a preview edge
        raise unsupported_file()
    return made.preview


def document_type(data: bytes) -> str:
    """The media type a document is stored and served with, from its bytes."""

    if photos.is_pdf(data):
        return PDF_TYPE
    image_type = DECODER.verified_type(data)
    if image_type is not None:
        return image_type
    if photos.is_plain_text(data):
        return TEXT_TYPE
    raise unsupported_file()


def clean_name(raw: str | None, fallback: str) -> str:
    """The uploaded file's name as display metadata: its last path segment,
    made one line (a document's name is one line: ``contracts.files``), at
    most 200 characters."""

    return photos.clean_name(raw, fallback, tidy=one_line)


download_name = photos.download_name

__all__ = [
    "DECODER",
    "MAX_DECODED_PIXELS",
    "PDF_TYPE",
    "PREVIEW_EDGE",
    "TEXT_TYPE",
    "THUMBNAIL_TYPE",
    "Photo",
    "clean_name",
    "decode_photo",
    "decode_preview",
    "document_type",
    "download_name",
    "photo",
    "sha256",
]
