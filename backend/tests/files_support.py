"""Test images and multipart uploads for the photo and document routes."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from PIL import Image

from tests.app_http import app_request_raw

# Photos Pillow opens and then raises on while decoding them, with something
# other than an image error: a JPEG or WebP turned by EXIF orientation 6 whose
# EXIF holds a tag of another type than the TIFF spec gives it, an AVIF whose
# frame fails to decode. Found by mutating valid 64x48 photos; each still
# opens as an image.
DAMAGED_PHOTOS = Path(__file__).parent / "fixtures" / "damaged-photos"
DAMAGED_EXIF = [
    "exif-tag-of-another-type.jpg",
    "exif-string-tag-of-another-type.jpg",
    "exif-rational-as-text.webp",
]
UNDECODABLE_FRAME = "frame-that-fails-to-decode.avif"


def damaged_photo(name: str) -> bytes:
    return (DAMAGED_PHOTOS / name).read_bytes()


def image_bytes(
    color: str = "orange",
    size: tuple[int, int] = (64, 48),
    fmt: str = "PNG",
    *,
    exif_orientation: int | None = None,
) -> bytes:
    image = Image.new("RGB", size, color)
    out = BytesIO()
    if exif_orientation is not None:
        exif = Image.Exif()
        exif[0x0112] = exif_orientation
        exif[0x8825] = {2: (50.0, 27.0, 0.0)}  # GPS latitude, to prove it is stripped
        image.save(out, fmt, exif=exif)
    else:
        image.save(out, fmt)
    return out.getvalue()


def multiscan_jpeg(width: int, height: int) -> bytes:
    """A valid baseline (SOF0) grey JPEG with one scan per component, which
    Pillow cannot write: three components at 1x1 sampling, all-ones
    quantisation, one-symbol Huffman tables. Every 8x8 block of value 128 is
    DC difference 0 then end-of-block: the bits ``00``."""

    def segment(marker: int, payload: bytes) -> bytes:
        return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload

    one_symbol = bytes([1] + [0] * 15) + b"\x00"
    frame = bytes([8]) + height.to_bytes(2, "big") + width.to_bytes(2, "big") + bytes([3])
    frame += b"".join(bytes([component, 0x11, 0]) for component in (1, 2, 3))
    blocks = ((width + 7) // 8) * ((height + 7) // 8)
    bits = 2 * blocks
    scan_data = b"\x00" * (bits // 8) + (bytes([0xFF >> (bits % 8)]) if bits % 8 else b"")
    scans = b"".join(
        segment(0xDA, bytes([1, component, 0x00, 0, 63, 0])) + scan_data for component in (1, 2, 3)
    )
    return (
        b"\xff\xd8"
        + segment(0xDB, b"\x00" + bytes([1] * 64))
        + segment(0xC0, frame)
        + segment(0xC4, b"\x00" + one_symbol)
        + segment(0xC4, b"\x10" + one_symbol)
        + scans
        + b"\xff\xd9"
    )


def lossless_jpeg(width: int, height: int) -> bytes:
    """A grey lossless (SOF3) JPEG: one component, predictor 1, every sample
    128 coded as difference 0 with a one-symbol table (one bit each)."""

    def segment(marker: int, payload: bytes) -> bytes:
        return bytes([0xFF, marker]) + (len(payload) + 2).to_bytes(2, "big") + payload

    frame = bytes([8]) + height.to_bytes(2, "big") + width.to_bytes(2, "big") + b"\x01\x01\x11\x00"
    bits = width * height
    scan_data = b"\x00" * (bits // 8) + (bytes([0xFF >> (bits % 8)]) if bits % 8 else b"")
    return (
        b"\xff\xd8"
        + segment(0xC3, frame)
        + segment(0xC4, b"\x00" + bytes([1] + [0] * 15) + b"\x00")
        + segment(0xDA, bytes([1, 1, 0x00, 1, 0, 0]))
        + scan_data
        + b"\xff\xd9"
    )


def mpo_bytes() -> bytes:
    """A JPEG carrying a second (preview) frame in an MP index, as cameras write."""

    out = BytesIO()
    Image.new("RGB", (1200, 900), "navy").save(
        out, "MPO", save_all=True, append_images=[Image.new("RGB", (640, 480), "gold")]
    )
    return out.getvalue()


PDF = b"%PDF-1.4\n1 0 obj << /Type /Catalog >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n"


def multipart(
    data: bytes,
    file_name: str,
    content_type: str = "application/octet-stream",
    fields: dict[str, str] | None = None,
) -> tuple[bytes, str]:
    boundary = f"thing-{uuid4().hex}"
    parts = []
    for name, value in (fields or {}).items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    parts.append(
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{file_name}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        ).encode()
        + data
        + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


async def upload(
    token: str,
    host: str,
    path: str,
    data: bytes,
    file_name: str = "file.bin",
    content_type: str = "application/octet-stream",
    **fields: str,
):
    """POST one file; the status and the JSON answer (or the raw bytes)."""

    import json

    body, multipart_type = multipart(data, file_name, content_type, fields)
    status, _headers, response = await app_request_raw(
        "POST",
        path,
        body=body,
        content_type=multipart_type,
        headers={"authorization": f"Bearer {token}"},
        client_host=host,
    )
    return status, (json.loads(response) if response else {})


async def download(
    token: str, host: str, path: str, headers: dict[str, str] | None = None
) -> tuple[int, dict[str, str], bytes]:
    status, headers, body = await app_request_raw(
        "GET",
        path,
        headers={"authorization": f"Bearer {token}", **(headers or {})},
        client_host=host,
    )
    return status, {name.lower(): value for name, value in headers}, body
