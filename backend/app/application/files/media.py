"""What an uploaded file really is, judged by its bytes, and photo thumbnails.

The client's ``Content-Type`` and file name are never trusted: a photo is
whatever Pillow decodes among the formats below, a document is a PDF by its
signature, one of those images, or UTF-8 text without NUL bytes that is
not markup. Everything
else (HTML, SVG, archives, executables) is refused, so nothing the server
hands back can run in a browser.
"""

from __future__ import annotations

import hashlib
import re
import threading
import unicodedata
import warnings
from dataclasses import dataclass
from io import BytesIO

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from app.application.errors import unsupported_file

# Pillow format name -> the media type the file is served with. HEIC is not
# here: Pillow 12 has no HEIF decoder (phones convert to JPEG on upload).
PHOTO_FORMATS = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
    "AVIF": "image/avif",
}
THUMBNAIL_EDGE = 480
# The most pixels a photo is decoded at, per format, against the container's
# 1 GiB with one decode at a time (``_DECODE_SLOT``): a 40 MP RGBA PNG peaks
# at ~400 MiB; Pillow's WebP and AVIF decoders hold several RGBA copies, so
# they get 16 MP (~330 MiB). A baseline JPEG decodes at 1/2 to 1/8 scale for
# the thumbnail (``draft``), so the limit applies to that reduced size and a
# camera's 50-89 MP JPEG fits (a 63 MP panorama peaks at ~40 MiB). A
# progressive JPEG buffers every coefficient at full size before it scales,
# so it is held to the limit on its declared size (40 MP: at most ~320 MiB,
# even CMYK 4:4:4). Pillow's own bomb threshold (89 MP declared) refuses
# larger files before decoding.
MAX_DECODED_PIXELS = {"JPEG": 40_000_000, "PNG": 40_000_000, "WEBP": 16_000_000, "AVIF": 16_000_000}
_DECODE_SLOT = threading.BoundedSemaphore(1)
THUMBNAIL_TYPE = "image/webp"
PDF_TYPE = "application/pdf"
TEXT_TYPE = "text/plain; charset=utf-8"

EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/avif": ".avif",
    PDF_TYPE: ".pdf",
    TEXT_TYPE: ".txt",
}


@dataclass(frozen=True)
class Photo:
    content_type: str
    width: int
    height: int
    thumbnail: bytes


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


_STANDALONE_MARKERS = {0x01, *range(0xD0, 0xD9)}  # TEM, RSTn, SOI: no length


def _jpeg_buffers_whole_image(data: bytes, components: int) -> bool:
    """Whether libjpeg keeps every coefficient at full size for this JPEG: its
    first scan (SOS) names fewer components than the frame (libjpeg's
    ``has_multiple_scans``). Segments are skipped by their lengths, so the SOS
    of an EXIF thumbnail inside APP1 is never mistaken for the image's; an
    unreadable marker stream counts as buffering."""

    position = 2  # after SOI
    while position + 4 <= len(data):
        if data[position] != 0xFF:
            return True
        marker = data[position + 1]
        if marker == 0xFF:  # fill byte
            position += 1
            continue
        if marker in _STANDALONE_MARKERS:
            position += 2
            continue
        if marker == 0xDA:
            return data[position + 4] < components if position + 4 < len(data) else True
        position += 2 + int.from_bytes(data[position + 2 : position + 4], "big")
    return True


def _open_image(data: bytes) -> Image.Image:
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            image = Image.open(BytesIO(data), formats=list(PHOTO_FORMATS))
        except (
            UnidentifiedImageError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
            OSError,
            ValueError,
            SyntaxError,
        ) as error:
            raise unsupported_file() from error
    return image


def photo(data: bytes) -> Photo:
    """Decode a photo at thumbnail scale, apply its EXIF orientation and make
    the list thumbnail.

    No full-size copy is ever made: the image is reduced in place and turned
    upright at 480 px. The thumbnail is written without any metadata (no EXIF,
    no GPS); the original is kept byte for byte as uploaded.
    """

    with _DECODE_SLOT:
        image = _open_image(data)
        try:
            image_format = image.format or ""
            content_type = PHOTO_FORMATS[image_format]
            width, height = image.size
            limit = MAX_DECODED_PIXELS[image_format]
            # Before anything that decodes (a PNG's EXIF may sit after its pixels).
            whole = image_format == "JPEG" and (
                image.info.get("progressive") or _jpeg_buffers_whole_image(data, image.layers)
            )
            if whole and width * height > limit:
                raise unsupported_file()
            image.draft("RGB", (THUMBNAIL_EDGE * 2, THUMBNAIL_EDGE * 2))
            if image.width * image.height > limit:
                raise unsupported_file()
            if image.getexif().get(ExifTags.Base.Orientation, 1) in {5, 6, 7, 8}:
                width, height = height, width
            image.thumbnail((THUMBNAIL_EDGE, THUMBNAIL_EDGE), Image.Resampling.LANCZOS)
            thumbnail = ImageOps.exif_transpose(image)
            has_alpha = thumbnail.mode in {"RGBA", "LA", "PA"} or (
                thumbnail.mode == "P" and "transparency" in thumbnail.info
            )
            thumbnail = thumbnail.convert("RGBA" if has_alpha else "RGB")
            out = BytesIO()
            thumbnail.save(out, "WEBP", quality=80, method=4)
        except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as error:
            raise unsupported_file() from error
        finally:
            image.close()
    return Photo(content_type=content_type, width=width, height=height, thumbnail=out.getvalue())


def document_type(data: bytes) -> str:
    """The media type a document is stored and served with, from its bytes."""

    if data.startswith(b"%PDF-"):
        return PDF_TYPE
    try:
        image = _open_image(data)
    except Exception:
        image = None
    if image is not None:
        try:
            image.verify()
        except Exception as error:
            raise unsupported_file() from error
        finally:
            image.close()
        return PHOTO_FORMATS[image.format or ""]
    if data and b"\x00" not in data:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            text = None
        # Markup (HTML, SVG, XML) is not a plain-text document.
        if text is not None and not text.lstrip("\ufeff \t\r\n").startswith("<"):
            return TEXT_TYPE
    raise unsupported_file()


_UNSAFE_NAME = re.compile(r"[\x00-\x1f\x7f/\\]")


def clean_name(raw: str | None, fallback: str) -> str:
    """The uploaded file's name as display metadata: its last path segment,
    no control characters or separators, at most 200 characters."""

    name = (raw or "").replace("\\", "/").rsplit("/", 1)[-1]
    name = unicodedata.normalize("NFC", _UNSAFE_NAME.sub("", name)).strip()
    return name[:200] or fallback


def download_name(name: str, content_type: str) -> str:
    """``name`` with the extension its content type has, unless it has it already."""

    extension = EXTENSIONS.get(content_type, "")
    lower = name.lower()
    if not extension or lower.endswith(extension):
        return name
    if extension == ".jpg" and lower.endswith(".jpeg"):
        return name
    return f"{name}{extension}"
