"""The demo's device pictures: fetched once from zigbee2mqtt.io into a cache
on the demo's host, then read from there by every reset (docs/demo.md).

    python -m scripts.demo_photos

fetches, for each device model the seed (``scripts/demo/seed.json``) names,
the picture zigbee2mqtt.io shows for it, into ``THING_DEMO_PHOTOS_DIR``, a
persistent directory of the host's (a Compose mount). It runs once, by hand,
when a demo is set up; a second run asks only for what the first did not get.
Politely: one request at a time, ``DELAY_SECONDS`` apart, under a generic
User-Agent, and the first answer that is neither a picture nor "not found"
(a refusal, a rate limit, a server error, a redirect, a page that is no
picture, a broken connection) stops the run, keeping what it already has.
An answer is a picture by its bytes' image signature, never by its file
name or ``Content-Type``: zigbee2mqtt.io serves some ``.png`` pictures as
WebP, and those are kept as they are (an upload takes WebP too). Only
pictures an upload would take are cached: a picture over ``MAX_BYTES``, or
one the app's own photo decoder refuses (damaged, or a format it does not
take), is a property of that one picture, remembered like a model without a
picture (``<name>.refused``, ``<name>.missing``) and skipped from then on.

``scripts.demo_reset`` never fetches: it only reads this cache, and a device
whose picture is not in it simply has none. The pictures are not part of this
repository and are never committed; the demo shows them under
zigbee2mqtt.io's GPL-3.0, with a credit and a link (``scripts/demo/NOTICE``).
"""

from __future__ import annotations

import json
import os
import sys
import time
from collections.abc import Callable, Iterable
from pathlib import Path

SEED_PATH = Path(__file__).resolve().parent / "demo" / "seed.json"
SOURCE = "https://www.zigbee2mqtt.io/images/devices"
CREDIT_URL = "https://www.zigbee2mqtt.io/supported-devices/"
USER_AGENT = "thinginator3000-demo-seed/1"
DELAY_SECONDS = 1.0
MAX_BYTES = 2 * 1024 * 1024
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
# ISO BMFF brands of AVIF and HEIF pictures (``ftyp`` at offset 4).
_PICTURE_BRANDS = (b"avif", b"avis", b"heic", b"heix", b"mif1", b"msf1")


class FetchStopped(RuntimeError):
    """An answer that is neither a picture nor "not found": the run stops."""


def photos_dir() -> Path | None:
    """``THING_DEMO_PHOTOS_DIR``, or ``None`` when it is not set."""

    raw = os.environ.get("THING_DEMO_PHOTOS_DIR", "").strip()
    return Path(raw) if raw else None


def image_name(model: str) -> str:
    """The file name zigbee2mqtt.io gives a model's picture: ``/``, ``:``,
    ``'`` and spaces become ``-`` (its docgen ``getImageName``)."""

    for character in "/:' ":
        model = model.replace(character, "-")
    return f"{model}.png"


def is_picture(data: bytes) -> bool:
    """Whether ``data`` starts as an image file does (PNG, JPEG, WebP, GIF,
    AVIF/HEIF), damaged or not: whether the app keeps it is its decoder's."""

    return (
        data.startswith((PNG_MAGIC, b"\xff\xd8\xff", b"GIF87a", b"GIF89a"))
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
        or (data[4:8] == b"ftyp" and data[8:12] in _PICTURE_BRANDS)
    )


def upload_name(model: str, data: bytes) -> str:
    """The name a model's cached picture is added under: its image name with
    the extension of what the bytes are (a WebP served as ``.png`` is added
    as ``.webp``)."""

    from inator_backend_kit.photos import EXTENSIONS

    from app.application.files import media

    name = image_name(model)
    served = media.DECODER.photo_type(data)
    return name if served is None else name.removesuffix(".png") + EXTENSIONS[served]


def models(seed: dict) -> list[str]:
    """Each device model the seed names, once, in order."""

    return sorted({thing["model"] for thing in seed["things"] if thing.get("model")})


def cached(cache: Path, model: str) -> bytes | None:
    """The cached picture of ``model``, or ``None``: never a request. What
    the file holds is the decoder's to judge when it is added, as for an
    upload."""

    path = cache / image_name(model)
    try:
        data = path.read_bytes()
    except OSError:
        return None
    return data or None


def _write_atomic(path: Path, data: bytes) -> None:
    partial = path.with_name(f".{path.name}.part")
    partial.write_bytes(data)
    os.replace(partial, path)


def fetch(
    cache: Path,
    names: Iterable[str],
    *,
    source: str = SOURCE,
    delay: float = DELAY_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    log: Callable[[str], None] = print,
) -> dict[str, int]:
    """Fetch the picture of each model not yet in ``cache``; counts of what
    was fetched, found missing, refused by the app's decoder and already
    there. ``FetchStopped`` on the first answer that is neither a picture
    (``is_picture``) nor 404."""

    import httpx

    from app.application.errors import InvalidInputError
    from app.application.files import media

    cache.mkdir(parents=True, exist_ok=True)
    counts = {"fetched": 0, "missing": 0, "refused": 0, "cached": 0}
    asked = False
    with httpx.Client(
        headers={"user-agent": USER_AGENT}, timeout=30, follow_redirects=False
    ) as client:
        for model in names:
            name = image_name(model)
            if any((cache / f"{name}{mark}").exists() for mark in ("", ".missing", ".refused")):
                counts["cached"] += 1
                continue
            if asked:
                sleep(delay)
            asked = True
            url = f"{source.rstrip('/')}/{name}"
            try:
                response = client.get(url)
            except httpx.HTTPError as error:
                raise FetchStopped(f"{url}: {error.__class__.__name__}: {error}") from error
            if response.status_code == 404:
                (cache / f"{name}.missing").touch()
                counts["missing"] += 1
                continue
            data = response.content
            if response.status_code != 200 or not is_picture(data):
                raise FetchStopped(
                    f"{url}: HTTP {response.status_code}, "
                    f"{response.headers.get('content-type', '?')}, {len(data)} bytes"
                )
            # The source answered with a picture; one the demo won't keep is
            # that picture's, not the source's: remembered and skipped.
            refusal = f"over {MAX_BYTES} bytes" if len(data) > MAX_BYTES else None
            if refusal is None:
                try:
                    media.photo(data)
                except InvalidInputError as refused:
                    refusal = str(refused)
            if refusal is not None:
                (cache / f"{name}.refused").touch()
                counts["refused"] += 1
                log(f"demo photos: {name} is a picture the demo won't keep, skipped: {refusal}")
                continue
            _write_atomic(cache / name, data)
            counts["fetched"] += 1
            if counts["fetched"] % 50 == 0:
                log(f"demo photos: {counts['fetched']} fetched so far")
    return counts


def main() -> int:
    cache = photos_dir()
    if cache is None:
        print(
            "demo photos: set THING_DEMO_PHOTOS_DIR to a persistent directory (docs/demo.md)",
            file=sys.stderr,
        )
        return 2
    seed = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    try:
        counts = fetch(cache, models(seed))
    except FetchStopped as stopped:
        print(f"demo photos: stopped, what was fetched is kept: {stopped}", file=sys.stderr)
        return 1
    print("demo photos: " + ", ".join(f"{value} {key}" for key, value in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
