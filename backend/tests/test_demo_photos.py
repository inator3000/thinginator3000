"""The demo's device pictures: ``scripts.demo_photos`` fetches each once into
a cache, politely; ``scripts.demo_reset`` only ever reads that cache.

Misaka 2026-12-03: device pictures from zigbee2mqtt.io, fetched on the demo's
host once into a persistent cache; the hourly resets never ask zigbee2mqtt.io
again, a missing picture is skipped, the pictures enter on the server's side
(uploads stay off) and are never committed."""

from __future__ import annotations

import io
import json
import socket
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import UUID

import pytest
import pytest_asyncio
from PIL import Image
from sqlalchemy import func, select

from app import config
from app.ports.files import Variant
from db.base import Base
from db.models import Thing, ThingFile
from db.session import get_engine, get_session
from scripts import demo_photos, demo_reset
from tests.app_http import app_request

NOW = datetime(2026, 12, 12, 9, 30, tzinfo=UTC)


def _png(color: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, format="PNG")
    return out.getvalue()


def _webp(color: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, format="WEBP")
    return out.getvalue()


class _Source:
    """A stand-in for zigbee2mqtt.io's pictures on 127.0.0.1: it counts every
    request, and answers each path with ``pictures`` (200), else 404, or
    with ``fail`` (status) for the paths listed there."""

    def __init__(self) -> None:
        self.pictures: dict[str, bytes] = {}
        self.fail: dict[str, int] = {}
        self.requests: list[tuple[str, str]] = []
        source = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                name = self.path.rsplit("/", 1)[-1]
                source.requests.append((name, self.headers.get("user-agent", "")))
                if name in source.fail:
                    self.send_response(source.fail[name])
                    self.end_headers()
                elif name in source.pictures:
                    body = source.pictures[name]
                    self.send_response(200)
                    self.send_header("content-type", "image/png")
                    self.send_header("content-length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self.send_response(404)
                    self.end_headers()

            def log_message(self, *_args) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/images/devices"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def source() -> Iterator[_Source]:
    server = _Source()
    try:
        yield server
    finally:
        server.close()


def _fetch(cache: Path, names: list[str], source: _Source, sleeps: list[float]) -> dict:
    return demo_photos.fetch(
        cache, names, source=source.url, sleep=sleeps.append, log=lambda _line: None
    )


def test_a_picture_has_the_file_name_zigbee2mqtt_gives_it() -> None:
    assert demo_photos.image_name("SJCGQ12LM-ES") == "SJCGQ12LM-ES.png"
    assert demo_photos.image_name("E1524/E1810") == "E1524-E1810.png"
    assert demo_photos.image_name("TS0601_cover 1:2 o'clock") == "TS0601_cover-1-2-o-clock.png"


def test_the_fetch_asks_once_per_picture_politely_and_never_again(
    tmp_path: Path, source: _Source
) -> None:
    source.pictures = {"A-1.png": _png("red"), "B-2.png": _png("blue")}
    cache = tmp_path / "cache"
    sleeps: list[float] = []

    counts = _fetch(cache, ["A/1", "B 2", "C3"], source, sleeps)

    assert counts == {"fetched": 2, "missing": 1, "refused": 0, "cached": 0}
    assert [name for name, _agent in source.requests] == ["A-1.png", "B-2.png", "C3.png"]
    assert {agent for _name, agent in source.requests} == {demo_photos.USER_AGENT}
    assert "@" not in demo_photos.USER_AGENT, "a generic User-Agent, no contact details"
    assert sleeps == [demo_photos.DELAY_SECONDS] * 2, "one request at a time, spaced"
    assert demo_photos.cached(cache, "A/1") == source.pictures["A-1.png"]
    assert demo_photos.cached(cache, "C3") is None, "no picture: skipped"

    source.requests.clear()
    again = _fetch(cache, ["A/1", "B 2", "C3"], source, sleeps)
    assert again == {"fetched": 0, "missing": 0, "refused": 0, "cached": 3}
    assert source.requests == [], "a warm cache asks for nothing, not even the missing one"


@pytest.mark.parametrize("status", [429, 403, 500, 301])
def test_the_fetch_stops_at_the_first_answer_that_is_no_picture(
    tmp_path: Path, source: _Source, status: int
) -> None:
    source.pictures = {"A.png": _png("red"), "C.png": _png("green")}
    source.fail = {"B.png": status}
    cache = tmp_path / "cache"

    with pytest.raises(demo_photos.FetchStopped, match=f"HTTP {status}"):
        _fetch(cache, ["A", "B", "C"], source, [])
    assert [name for name, _agent in source.requests] == ["A.png", "B.png"], "nothing after it"
    assert demo_photos.cached(cache, "A") is not None, "what was fetched is kept"

    source.fail.clear()
    source.requests.clear()
    assert _fetch(cache, ["A", "B", "C"], source, []) == {
        "fetched": 1,
        "missing": 1,
        "refused": 0,
        "cached": 1,
    }
    assert [name for name, _agent in source.requests] == ["B.png", "C.png"]


def test_a_body_that_is_no_png_stops_the_fetch_and_is_not_cached(
    tmp_path: Path, source: _Source
) -> None:
    source.pictures = {"A.png": b"<html>a page, not a picture</html>"}
    with pytest.raises(demo_photos.FetchStopped, match="HTTP 200"):
        _fetch(tmp_path, ["A"], source, [])
    assert not (tmp_path / "A.png").exists()


@pytest.mark.parametrize(
    ("head", "picture"),
    [
        (demo_photos.PNG_MAGIC + b"\0" * 8, True),
        (b"\xff\xd8\xff\xe0\0\x10JFIF\0", True),
        (b"RIFF\x10\0\0\0WEBPVP8 ", True),
        (b"GIF89a\x04\0\x04\0", True),
        (b"\0\0\0\x1cftypavif\0\0\0\0", True),
        (b"\0\0\0\x18ftypheic\0\0\0\0", True),
        (b"RIFF\x10\0\0\0WAVEfmt ", False),
        (b"\0\0\0\x18ftypisom\0\0\0\0", False),
        (b"<!doctype html><title>Too many requests</title>", False),
        (b"", False),
    ],
)
def test_an_answer_is_a_picture_by_its_image_signature(head: bytes, picture: bool) -> None:
    # A picture the decoder then refuses is that picture's (skipped); no
    # picture at all (a page, a sound, a video) is the source's and stops.
    assert demo_photos.is_picture(head) is picture


def test_a_webp_served_for_a_png_name_is_kept_and_the_fetch_goes_on(
    tmp_path: Path, source: _Source
) -> None:
    # zigbee2mqtt.io serves SBTR-001AEU.png as WebP with content-type image/png.
    source.pictures = {"A.png": _webp("red"), "B.png": _png("blue")}

    counts = _fetch(tmp_path, ["A", "B"], source, [])

    assert counts == {"fetched": 2, "missing": 0, "refused": 0, "cached": 0}
    assert demo_photos.cached(tmp_path, "A") == source.pictures["A.png"], "kept as served"
    assert demo_photos.cached(tmp_path, "B") == source.pictures["B.png"], "the run goes on"
    source.requests.clear()
    assert _fetch(tmp_path, ["A", "B"], source, [])["cached"] == 2
    assert source.requests == [], "a second run does not stop at it again"


@pytest.mark.parametrize("refused", ["damaged", "too large", "damaged WebP", "GIF"])
def test_a_picture_the_app_would_refuse_is_remembered_skipped_and_never_cached(
    tmp_path: Path, source: _Source, refused: str
) -> None:
    gif = io.BytesIO()
    Image.new("RGB", (4, 4), "red").save(gif, format="GIF")
    body = {
        "damaged": demo_photos.PNG_MAGIC + b"truncated",
        "too large": _png("blue") + b"\0" * demo_photos.MAX_BYTES,
        "damaged WebP": _webp("blue")[:40],
        "GIF": gif.getvalue(),
    }[refused]
    source.pictures = {"A.png": body, "B.png": _png("red")}
    lines: list[str] = []

    counts = demo_photos.fetch(
        tmp_path, ["A", "B"], source=source.url, sleep=lambda _s: None, log=lines.append
    )

    assert counts == {"fetched": 1, "missing": 0, "refused": 1, "cached": 0}
    assert demo_photos.cached(tmp_path, "A") is None, "only what an upload would take is cached"
    assert demo_photos.cached(tmp_path, "B") == source.pictures["B.png"], "the run goes on"
    assert any("A.png" in line and "won't keep" in line for line in lines)

    source.requests.clear()
    again = demo_photos.fetch(tmp_path, ["A", "B"], source=source.url, sleep=lambda _s: None)
    assert again == {"fetched": 0, "missing": 0, "refused": 0, "cached": 2}
    assert source.requests == [], "a refused picture is not asked for again"


def test_an_unreachable_source_stops_the_fetch(tmp_path: Path) -> None:
    with socket.socket() as closed:
        closed.bind(("127.0.0.1", 0))
        port = closed.getsockname()[1]
    # A connection error, or a proxy's 502 where the environment sets one.
    with pytest.raises(demo_photos.FetchStopped):
        demo_photos.fetch(tmp_path, ["A"], source=f"http://127.0.0.1:{port}", sleep=lambda _s: None)
    assert list(tmp_path.iterdir()) == []


def test_the_command_needs_a_cache_directory(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("THING_DEMO_PHOTOS_DIR", raising=False)
    assert demo_photos.main() == 2
    assert "THING_DEMO_PHOTOS_DIR" in capsys.readouterr().err


@pytest_asyncio.fixture
async def database() -> AsyncIterator[None]:
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)


def _small_seed(tmp_path: Path, devices: int) -> tuple[Path, list[dict]]:
    """The seed's house (its rooms), classes and tags with its first few devices."""
    seed = json.loads(demo_reset.SEED_PATH.read_text(encoding="utf-8"))
    places = [thing for thing in seed["things"] if not thing.get("classes")]
    chosen = [
        thing
        for thing in seed["things"]
        if thing.get("model") and not thing.get("slot") and not thing.get("moved_from")
    ][:devices]
    seed["things"] = places + chosen
    seed["lists"] = []
    path = tmp_path / "seed.json"
    path.write_text(json.dumps(seed), encoding="utf-8")
    return path, chosen


def _stored(store) -> set[Path]:
    return {path for path in Path(store.root).rglob("*") if path.is_file()}


@pytest.mark.asyncio
async def test_a_reset_with_a_warm_cache_makes_no_request_and_adds_the_pictures(
    database: None,
    storage: dict,
    tmp_path: Path,
    source: _Source,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)
    seed_path, devices = _small_seed(tmp_path, 4)
    pictured, unpictured = devices[:3], devices[3]
    colors = ["red", "green", "blue"]
    source.pictures = {
        demo_photos.image_name(device["model"]): _png(color)
        for device, color in zip(pictured, colors, strict=True)
    }
    cache = tmp_path / "cache"
    _fetch(cache, [device["model"] for device in devices], source, [])
    source.requests.clear()

    monkeypatch.setenv("THING_DEMO_PHOTOS_DIR", str(cache))
    with _names_looked_up(monkeypatch) as looked_up:
        counts = await demo_reset.reset(seed_path, now=NOW, store=storage["store"])

    assert source.requests == [], "the reset never asks the source"
    assert set(looked_up) <= {_database_host()}, looked_up
    assert counts["photos"] == 3

    status, signed_in, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": "demo", "password": "thinginator3000"}
    )
    assert status == 200, signed_in
    headers = {"authorization": f"Bearer {signed_in['access_token']}"}
    for device, color in zip(pictured, colors, strict=True):
        async with get_session()() as db:
            thing_id = await db.scalar(select(Thing.id).where(Thing.name == device["name"]))
        status, photos, _cookies = await app_request(
            "GET", f"/api/things/{thing_id}/photos", headers=headers
        )
        assert status == 200 and len(photos["items"]) == 1, photos
        status, page, _cookies = await app_request(
            "GET", f"/api/things/{thing_id}", headers=headers
        )
        assert page["cover"]["id"] == photos["items"][0]["id"], "the picture is the cover"
        async with get_session()() as db:
            workspace_id = await db.scalar(select(Thing.workspace_id).where(Thing.id == thing_id))
        stored = storage["store"].read(
            workspace_id, UUID(photos["items"][0]["id"]), Variant.ORIGINAL
        )
        assert Image.open(io.BytesIO(stored)).getpixel((0, 0))[:3] == Image.new(
            "RGB", (1, 1), color
        ).getpixel((0, 0)), "each device its own model's picture"
    async with get_session()() as db:
        bare = await db.scalar(select(Thing.id).where(Thing.name == unpictured["name"]))
    status, photos, _cookies = await app_request(
        "GET", f"/api/things/{bare}/photos", headers=headers
    )
    assert photos["items"] == [], "a model without a picture is skipped"

    first_files = _stored(storage["store"])
    assert len(first_files) == 6, "an original and a thumbnail per picture"
    assert (await demo_reset.reset(seed_path, now=NOW, store=storage["store"]))["photos"] == 3
    assert source.requests == []
    files = _stored(storage["store"])
    assert len(files) == 6 and not files & first_files, "the last reset's files are gone"
    async with get_session()() as db:
        assert await db.scalar(select(func.count()).select_from(ThingFile)) == 3


@pytest.mark.asyncio
async def test_a_cached_file_the_decoder_refuses_is_skipped_and_the_demo_opens(
    database: None,
    storage: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)
    seed_path, devices = _small_seed(tmp_path, 2)
    cache = tmp_path / "cache"
    cache.mkdir()
    bad = demo_photos.image_name(devices[0]["model"])
    (cache / bad).write_bytes(demo_photos.PNG_MAGIC + b"truncated")
    (cache / demo_photos.image_name(devices[1]["model"])).write_bytes(_png("red"))

    counts = await demo_reset.reset(seed_path, now=NOW, photos=cache, store=storage["store"])

    assert counts["photos"] == 1
    assert f"skipped the cached picture {bad}" in capsys.readouterr().err
    status, body, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": "demo", "password": "thinginator3000"}
    )
    assert status == 200, body


@pytest.mark.asyncio
async def test_a_cached_webp_is_added_as_the_webp_it_is(
    database: None,
    storage: dict,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)
    seed_path, devices = _small_seed(tmp_path, 1)
    cache = tmp_path / "cache"
    cache.mkdir()
    name = demo_photos.image_name(devices[0]["model"])
    (cache / name).write_bytes(_webp("green"))

    counts = await demo_reset.reset(seed_path, now=NOW, photos=cache, store=storage["store"])

    assert counts["photos"] == 1
    status, signed_in, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": "demo", "password": "thinginator3000"}
    )
    assert status == 200, signed_in
    async with get_session()() as db:
        thing_id = await db.scalar(select(Thing.id).where(Thing.name == devices[0]["name"]))
    status, photos, _cookies = await app_request(
        "GET",
        f"/api/things/{thing_id}/photos",
        headers={"authorization": f"Bearer {signed_in['access_token']}"},
    )
    assert status == 200 and len(photos["items"]) == 1, photos
    photo = photos["items"][0]
    assert photo["content_type"] == "image/webp"
    assert photo["name"] == name.removesuffix(".png") + ".webp", "named for what it is"


@pytest.mark.asyncio
async def test_below_the_disk_reserve_the_seed_loads_without_pictures(
    database: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from inator_backend_kit import DiskSpaceGuard

    from app.infrastructure.file_store import DiskFileStore

    class Full:
        f_bavail = 10
        f_frsize = 1

    monkeypatch.setattr(config, "THING_DEMO", True)
    seed_path, devices = _small_seed(tmp_path, 1)
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / demo_photos.image_name(devices[0]["model"])).write_bytes(_png("red"))
    store = DiskFileStore(
        tmp_path / "files", DiskSpaceGuard(tmp_path, 1024, statvfs=lambda _p: Full())
    )

    counts = await demo_reset.reset(seed_path, now=NOW, photos=cache, store=store)

    assert counts["photos"] == 0
    assert _stored(store) == set()
    status, body, _cookies = await app_request(
        "POST", "/api/auth/login", payload={"username": "demo", "password": "thinginator3000"}
    )
    assert status == 200, body


@pytest.mark.asyncio
@pytest.mark.parametrize("cache", ["unset", "empty"])
async def test_a_reset_without_cached_pictures_loads_the_seed_without_them_and_fetches_none(
    database: None, storage: dict, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cache: str
) -> None:
    monkeypatch.setattr(config, "THING_DEMO", True)
    if cache == "unset":
        monkeypatch.delenv("THING_DEMO_PHOTOS_DIR", raising=False)
    else:
        (tmp_path / "cache").mkdir()
        monkeypatch.setenv("THING_DEMO_PHOTOS_DIR", str(tmp_path / "cache"))
    seed_path, _devices = _small_seed(tmp_path, 2)
    with _names_looked_up(monkeypatch) as looked_up:
        counts = await demo_reset.reset(seed_path, now=NOW, store=storage["store"])
    assert set(looked_up) <= {_database_host()}, "a cold cache is not filled by the reset"
    assert counts["photos"] == 0
    assert _stored(storage["store"]) == set()
    if cache == "empty":
        assert list((tmp_path / "cache").iterdir()) == []


def _database_host() -> str | None:
    return urlsplit(str(get_engine().url)).hostname


@contextmanager
def _names_looked_up(monkeypatch: pytest.MonkeyPatch) -> Iterator[list[str]]:
    """Every host name resolved meanwhile: any but the database's is a request
    to somewhere."""
    looked_up: list[str] = []
    real = socket.getaddrinfo

    def getaddrinfo(host, *args, **kwargs):
        looked_up.append(host)
        return real(host, *args, **kwargs)

    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
    try:
        yield looked_up
    finally:
        monkeypatch.setattr(socket, "getaddrinfo", real)
