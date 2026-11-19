"""A list's public link: owners and editors turn it on, copy it again, replace
it and turn it off; anyone holding it reads the list's name and its Things'
names, statuses, covers, notes, prices and where-to-buy Links without an
account, and nothing that
names the workspace, a Thing's place, tags or fields. A link that does not
open a list answers the same 404 every time."""

from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest
from sqlalchemy import update

from app.application.lists import shares
from db.models import Thing
from tests.app_http import app_request_raw
from tests.export_support import fetch_export, import_own
from tests.files_support import image_bytes
from tests.test_lists_api import _joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

# Keys a link's page may hold; anything else leaks something of the workspace.
PUBLIC_LIST_KEYS = {
    "name",
    "description",
    "kind",
    "view",
    "things",
    "truncated",
    "reservations",
    "visitor_scope",
}
PUBLIC_THING_KEYS = {
    "name",
    "status",
    "note",
    "price",
    "photo_url",
    "photo_large_url",
    "link",
    "ref",
    "reservable",
    "wanted",
    "reserved",
    "mine",
}


def _token(path: str) -> str:
    assert path.startswith("/l/"), path
    return path.removeprefix("/l/")


async def _public(token: str, *, host: str | None = None) -> tuple[int, dict, dict[str, str]]:
    status, headers, body = await app_request_raw(
        "GET", f"/api/public/lists/{token}", client_host=host or f"anon-{uuid4().hex[:8]}"
    )
    return status, json.loads(body) if body else {}, {k.lower(): v for k, v in headers}


async def _photo(url: str, *, host: str | None = None) -> tuple[int, dict[str, str], bytes]:
    status, headers, body = await app_request_raw(
        "GET", url, client_host=host or f"anon-{uuid4().hex[:8]}"
    )
    return status, {k.lower(): v for k, v in headers}, body


async def _wishlist(alice):
    """A static wishlist of two Things, one in a place with tags and a photo."""

    garage = await alice.thing("Secret garage", is_place=True)
    drill = await alice.thing(
        "Makita DHP484",
        parent_id=garage["id"],
        tags=["power-tools"],
        status="wanted",
        price="129.90",
        currency="EUR",
        link="https://shop.example/makita",
        vendor="Private shop",
        serial_number="SN-PRIVATE-1",
        notes="the drawer key is under the mat",
    )
    lamp = await alice.thing("Desk lamp", status="wanted")
    wishlist = await alice.ok(
        "POST",
        "/api/lists",
        {"name": "Birthday", "kind": "static", "view": "table", "columns": ["name", "status"]},
    )
    await alice.ok(
        "POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": drill["id"], "note": "blue one"}
    )
    await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": lamp["id"]})
    return wishlist, drill, lamp, garage


async def test_a_link_opens_the_list_without_an_account_and_shows_nothing_else(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, lamp, garage = await _wishlist(alice)
    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red", (64, 48), "JPEG"), "IMG_0001.jpg"
    )
    assert status == 201, photo

    share = await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share")
    status, page, headers = await _public(_token(share["path"]))

    assert status == 200, page
    assert set(page) == PUBLIC_LIST_KEYS
    assert (page["name"], page["kind"], page["view"]) == ("Birthday", "static", "rows")
    assert [thing["name"] for thing in page["things"]] == ["Makita DHP484", "Desk lamp"]
    first = page["things"][0]
    assert set(first) == PUBLIC_THING_KEYS
    assert (first["status"], first["note"]) == ("wanted", "blue one")
    # A list takes no reservations until someone turns them on.
    assert (page["reservations"], page["visitor_scope"]) == ("off", None)
    assert (first["ref"], first["reservable"], first["reserved"]) == (None, False, None)
    assert first["price"] == {"amount": "129.90", "currency": "EUR"}
    assert first["link"] == "https://shop.example/makita"
    assert (page["things"][1]["price"], page["things"][1]["link"]) == (None, None)
    text = json.dumps(page)
    for private in (
        drill["id"],
        lamp["id"],
        garage["id"],
        wishlist["id"],
        "IMG_0001",
        "Secret garage",
        "power-tools",
        "SN-PRIVATE-1",
        "drawer key",
        "Private shop",
    ):
        assert private not in text, private
    assert headers["cache-control"] == "no-store"
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert headers["referrer-policy"] == "no-referrer"

    status, photo_headers, body = await _photo(first["photo_url"])
    assert status == 200
    assert photo_headers["content-type"] == "image/webp", "the thumbnail, never the original"
    assert body[:4] == b"RIFF"
    assert "IMG_0001" not in photo_headers.get("content-disposition", "")
    assert "immutable" not in photo_headers["cache-control"]
    assert page["things"][1]["photo_url"] is None
    assert page["things"][1]["photo_large_url"] is None


async def test_a_link_shows_photos_only_of_covers_of_things_in_the_list(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    stranger_thing = await alice.thing("Not in the list")
    uploaded = {}
    for name, thing, color in (
        ("cover", drill, "red"),
        ("second", drill, "blue"),
        ("outside", stranger_thing, "green"),
    ):
        status, uploaded[name] = await alice.upload(
            f"/api/things/{thing['id']}/photos", image_bytes(color), f"{name}.png"
        )
        assert status == 201
    bob = await member(api_database, "bob")
    bobs_thing = await bob.thing("Bob's")
    _status, bobs_photo = await bob.upload(
        f"/api/things/{bobs_thing['id']}/photos", image_bytes("black"), "bob.png"
    )
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    base = f"/api/public/lists/{token}/photos"

    assert (await _photo(f"{base}/{uploaded['cover']['id']}"))[0] == 200
    for other in (uploaded["second"], uploaded["outside"], bobs_photo):
        status, _headers, body = await _photo(f"{base}/{other['id']}")
        assert status == 404, other["name"]
        assert json.loads(body)["detail"]["code"] == "list_share.not_found"

    assert (await _photo(f"{base}/{uploaded['cover']['id']}/large"))[0] == 200
    for other in (uploaded["second"], uploaded["outside"], bobs_photo):
        status, _headers, body = await _photo(f"{base}/{other['id']}/large")
        assert status == 404, other["name"]
        assert json.loads(body)["detail"]["code"] == "list_share.not_found"

    # Taken out of the list, its cover goes with it.
    await alice.ok("DELETE", f"/api/lists/{wishlist['id']}/items/{drill['id']}")
    assert (await _photo(f"{base}/{uploaded['cover']['id']}"))[0] == 404
    assert (await _photo(f"{base}/{uploaded['cover']['id']}/large"))[0] == 404


async def test_the_dialog_gets_the_cover_larger_upright_and_without_metadata(
    api_database, storage
) -> None:
    from io import BytesIO

    from PIL import Image

    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    # Stored 2000x1500 on its side (EXIF 6) with a GPS position.
    original = image_bytes("red", (2000, 1500), "JPEG", exif_orientation=6)
    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", original, "IMG_0002.jpg"
    )
    assert status == 201, photo
    share = await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share")
    token = _token(share["path"])
    _status, page, _ = await _public(token)
    large_url = page["things"][0]["photo_large_url"]
    assert large_url == f"/api/public/lists/{token}/photos/{photo['id']}/large"

    status, headers, body = await _photo(large_url)
    assert status == 200
    assert headers["content-type"] == "image/webp", "never the original"
    assert body != original
    image = Image.open(BytesIO(body))
    assert image.size == (960, 1280), "upright, its long edge 1280px"
    assert not image.getexif(), "no EXIF, no GPS"
    _status, _thumb_headers, thumbnail = await _photo(page["things"][0]["photo_url"])
    assert max(Image.open(BytesIO(thumbnail)).size) == 480, "the tile keeps the thumbnail"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert "immutable" not in headers["cache-control"]
    assert "IMG_0002" not in headers.get("content-disposition", "")
    assert (await _photo(large_url))[2] == body, "made once, then kept"

    # Turned off, the link's large cover is the same 404 as the list.
    await alice.call("DELETE", f"/api/lists/{wishlist['id']}/share")
    status, _headers, gone = await _photo(large_url)
    assert status == 404
    assert json.loads(gone)["detail"]["code"] == "list_share.not_found"


async def test_a_deleted_photo_takes_its_public_preview_with_it(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red", (900, 600)), "a.png"
    )
    assert status == 201
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    large = f"/api/public/lists/{token}/photos/{photo['id']}/large"
    assert (await _photo(large))[0] == 200
    previews = lambda: list(storage["store"].root.rglob(f"{UUID(photo['id']).hex}.preview"))
    assert len(previews()) == 1
    status, _body, _ = await alice.call("DELETE", f"/api/things/{drill['id']}/photos/{photo['id']}")
    assert status == 200
    assert previews() == []
    assert (await _photo(large))[0] == 404


async def test_a_photo_missing_only_its_thumbnail_keeps_its_original(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red", (900, 600)), "a.png"
    )
    assert status == 201
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    files = lambda kind: list(storage["store"].root.rglob(f"{UUID(photo['id']).hex}.{kind}"))
    # A partial restore: the row and the original are back, the thumbnail not.
    [thumbnail] = files("thumb")
    thumbnail.unlink()

    status, headers, _body = await _photo(f"/api/public/lists/{token}/photos/{photo['id']}/large")
    assert status == 200
    assert headers["content-type"] == "image/webp"
    assert len(files("orig")) == 1, "the original is the user's; a link never removes it"


async def test_a_photo_deleted_while_its_preview_is_made_leaves_no_preview(
    api_database, storage, monkeypatch
) -> None:
    from app.application.files import media

    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    status, photo = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red", (900, 600)), "a.png"
    )
    assert status == 201
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    real_decode = media.decode_preview

    async def deleted_meanwhile(data: bytes) -> bytes:
        made = await real_decode(data)
        status, _body, _ = await alice.call(
            "DELETE", f"/api/things/{drill['id']}/photos/{photo['id']}"
        )
        assert status == 200
        return made

    monkeypatch.setattr(media, "decode_preview", deleted_meanwhile)
    status, _headers, _body = await _photo(f"/api/public/lists/{token}/photos/{photo['id']}/large")
    assert status == 404
    assert list(storage["store"].root.rglob(f"{UUID(photo['id']).hex}.*")) == []


async def test_a_full_disk_shows_the_thumbnail_without_decoding_the_original(
    api_database, storage, monkeypatch
) -> None:
    from inator_backend_kit.errors import InsufficientStorageError

    from app.application.files import media

    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    status, _photo_out = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red", (2000, 1500)), "a.png"
    )
    assert status == 201
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    _status, page, _ = await _public(token)
    _status, _headers, thumbnail = await _photo(page["things"][0]["photo_url"])

    def full(_store) -> None:
        raise InsufficientStorageError("storage.insufficient", "full")

    decoded = []
    real_decode = media.decode_preview

    async def counted(data: bytes) -> bytes:
        decoded.append(len(data))
        return await real_decode(data)

    monkeypatch.setattr(media, "decode_preview", counted)
    with monkeypatch.context() as disk:
        disk.setattr(type(storage["store"]), "check_free_space", full)
        for _ in range(2):
            status, _headers, body = await _photo(page["things"][0]["photo_large_url"])
            assert status == 200
            assert body == thumbnail
    assert decoded == [], "a full disk never decodes the original"

    status, headers, body = await _photo(page["things"][0]["photo_large_url"])
    assert status == 200
    assert headers["content-type"] == "image/webp"
    assert body != thumbnail, "with room again the preview is made"
    assert len(decoded) == 1


async def test_regenerating_ends_the_old_link_and_turning_off_ends_the_link(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    url = f"/api/lists/{wishlist['id']}/share"

    first = await alice.ok("PUT", url)
    assert await alice.ok("PUT", url) == first, "turning it on again keeps the link"
    assert await alice.ok("GET", url) == first, "the link can be copied again"
    assert (await alice.ok("GET", f"/api/lists/{wishlist['id']}"))["shared"] is True

    second = await alice.ok("POST", f"{url}/regenerate")
    assert second["path"] != first["path"]
    assert (await _public(_token(first["path"])))[0] == 404
    assert (await _public(_token(second["path"])))[0] == 200

    status, _body, _ = await alice.call("DELETE", url)
    assert status == 204
    gone, body, headers = await _public(_token(second["path"]))
    assert gone == 404
    assert headers["cache-control"] == "no-store"
    assert (await alice.call("GET", url))[0] == 404
    assert (await alice.ok("GET", "/api/lists"))["items"][0]["shared"] is False

    # Every miss reads the same: unknown, malformed, replaced, turned off.
    misses = [body]
    for token in ("A" * 43, "short", _token(first["path"]), "A" * 42 + "!"):
        status, miss, _ = await _public(token)
        assert status == 404
        misses.append(miss)
    assert all(miss == misses[0] for miss in misses)


async def test_a_deleted_list_ends_its_link(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    await alice.ok("DELETE", f"/api/lists/{wishlist['id']}")
    assert (await _public(token))[0] == 404


async def test_a_new_server_secret_ends_every_link(api_database, monkeypatch) -> None:
    from types import SimpleNamespace

    from app.transport.http import public_lists

    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    assert (await _public(token))[0] == 200
    monkeypatch.setattr(public_lists, "SECURITY", SimpleNamespace(secret="another-" * 8))
    assert (await _public(token))[0] == 404


async def test_a_viewer_sees_that_a_list_is_shared_but_not_its_link(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    url = f"/api/lists/{wishlist['id']}/share"
    share = await alice.ok("PUT", url)
    viewer = await _joined(api_database, alice, "vera", "viewer")

    for method, path in (
        ("GET", url),
        ("PUT", url),
        ("POST", f"{url}/regenerate"),
        ("DELETE", url),
    ):
        status, body = await viewer(method, path)
        assert status == 403, (method, body)
    status, listed = await viewer("GET", "/api/lists")
    assert status == 200
    assert listed["items"][0]["shared"] is True
    assert _token(share["path"]) not in json.dumps(listed)
    assert (await _public(_token(share["path"])))[0] == 200, "the viewer's tries changed nothing"

    editor = await _joined(api_database, alice, "eddie", "editor")
    status, body = await editor("GET", url)
    assert (status, body["path"]) == (200, share["path"])


async def test_another_workspace_cannot_share_the_list(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    mallory = await member(api_database, "mallory")
    status, _body, _ = await mallory.call("PUT", f"/api/lists/{wishlist['id']}/share")
    assert status == 404


async def test_price_and_link_show_whatever_the_lists_columns_while_the_thing_shows_them(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, *_ = await _wishlist(alice)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])

    await alice.ok("PATCH", f"/api/lists/{wishlist['id']}", {"columns": ["name"]})
    first = (await _public(token))[1]["things"][0]
    assert first["price"] == {"amount": "129.90", "currency": "EUR"}, (
        "the list's columns are its own"
    )
    assert first["link"] == "https://shop.example/makita"

    await alice.edit_class_ok(
        "/api/classes/builtin/purchase", {"hidden_fields": ["link"], "fields": []}
    )
    first = (await _public(token))[1]["things"][0]
    assert first["link"] is None, "a workspace that hides Link hides it on the link too"
    assert first["price"] is not None

    await alice.edit_class_ok("/api/classes/builtin/purchase", {"hidden_fields": [], "fields": []})
    # Removing the block clears its values; should a hidden block still hold
    # some, the link reads none of them either.
    async with api_database.session_factory() as db:
        await db.execute(
            update(Thing).where(Thing.id == UUID(drill["id"])).values(purchase_shown=False)
        )
        await db.commit()
    first = (await _public(token))[1]["things"][0]
    assert (first["price"], first["link"]) == (None, None), "no Purchase block, neither of them"


@pytest.mark.parametrize(
    "stored",
    ["javascript:alert(1)", "data:text/html,<b>x</b>", "ftp://shop.example/a", "shop.example"],
)
async def test_a_link_reads_a_thing_link_only_as_a_web_address(api_database, stored) -> None:
    alice = await member(api_database, "alice")
    wishlist, drill, *_ = await _wishlist(alice)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    # Written past the API's own check, as a value saved before it was.
    async with api_database.session_factory() as db:
        await db.execute(update(Thing).where(Thing.id == UUID(drill["id"])).values(link=stored))
        await db.commit()

    first = (await _public(token))[1]["things"][0]
    assert first["link"] is None
    assert first["price"] is not None


async def test_a_dynamic_list_link_shows_what_its_search_finds_now(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Router", tags=["homelab"])
    await alice.thing("Toaster", tags=["kitchen"])
    servers = await alice.ok("POST", "/api/lists", {"name": "Homelab", "tag": "homelab"})
    token = _token((await alice.ok("PUT", f"/api/lists/{servers['id']}/share"))["path"])
    assert [t["name"] for t in (await _public(token))[1]["things"]] == ["Router"]

    await alice.thing("Switch", tags=["homelab"])
    page = (await _public(token))[1]
    assert (page["kind"], [t["name"] for t in page["things"]]) == ("dynamic", ["Router", "Switch"])
    assert "homelab" not in json.dumps(page), "the search itself stays private"


async def test_a_link_is_rate_limited_per_client(api_database, monkeypatch) -> None:
    from app.transport.http.public_lists import public_list_rate_limit

    monkeypatch.setattr(public_list_rate_limit, "_limit", 3, raising=True)
    host = f"busy-{uuid4().hex[:8]}"
    statuses = [(await _public("A" * 43, host=host))[0] for _ in range(4)]
    assert statuses == [404, 404, 404, 429]
    status, _body, headers = await _public("A" * 43, host=host)
    assert status == 429
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert (await _public("A" * 43))[0] == 404, "another client is not held back"


async def test_a_long_lists_covers_do_not_use_up_its_readers_budget(
    api_database, storage, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_list_rate_limit

    # A list read budget of 2 stands for 60 against a page of more covers than that.
    monkeypatch.setattr(public_list_rate_limit, "_limit", 2, raising=True)
    alice = await member(api_database, "alice")
    wishlist = await alice.ok("POST", "/api/lists", {"name": "Long", "kind": "static"})
    for index, color in enumerate(("red", "green", "blue", "orange")):
        thing = await alice.thing(f"Thing {index}")
        status, _photo_out = await alice.upload(
            f"/api/things/{thing['id']}/photos", image_bytes(color), f"{color}.png"
        )
        assert status == 201
        await alice.ok("POST", f"/api/lists/{wishlist['id']}/items", {"thing_id": thing["id"]})
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    host = f"reader-{uuid4().hex[:8]}"

    status, page, _ = await _public(token, host=host)
    assert status == 200
    covers = [thing["photo_url"] for thing in page["things"]]
    assert len(covers) == 4
    assert [(await _photo(url, host=host))[0] for url in covers] == [200] * 4
    assert (await _public(token, host=host))[0] == 200, "the covers took none of its budget"
    assert (await _public(token, host=host))[0] == 429


async def test_large_covers_count_toward_the_photos_rate(
    api_database, storage, monkeypatch
) -> None:
    from app.transport.http.public_lists import public_list_photo_rate_limit

    monkeypatch.setattr(public_list_photo_rate_limit, "_limit", 3, raising=True)
    alice = await member(api_database, "alice")
    wishlist, drill, _lamp, _garage = await _wishlist(alice)
    status, _photo_out = await alice.upload(
        f"/api/things/{drill['id']}/photos", image_bytes("red"), "red.png"
    )
    assert status == 201
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    first = (await _public(token))[1]["things"][0]
    host = f"viewer-{uuid4().hex[:8]}"
    urls = [first["photo_url"], first["photo_large_url"], first["photo_large_url"]]
    assert [(await _photo(url, host=host))[0] for url in urls] == [200, 200, 200]
    assert (await _photo(first["photo_large_url"], host=host))[0] == 429
    assert (await _photo(first["photo_url"], host=host))[0] == 429


async def test_the_owner_sees_when_the_link_was_last_opened(api_database) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    url = f"/api/lists/{wishlist['id']}/share"
    share = await alice.ok("PUT", url)
    assert share["last_viewed_at"] is None
    assert (await _public(_token(share["path"])))[0] == 200
    assert (await alice.ok("GET", url))["last_viewed_at"] is not None


async def test_the_link_page_is_not_kept_indexed_or_sent_on() -> None:
    status, headers, _body = await app_request_raw("GET", f"/l/{'A' * 43}")
    headers = {k.lower(): v for k, v in headers}
    assert headers["x-robots-tag"] == "noindex, nofollow"
    assert headers["referrer-policy"] == "no-referrer"
    assert headers["cache-control"] == "no-store"
    assert status in (200, 404)


async def test_an_export_carries_no_link_and_an_imported_list_is_not_shared(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    share = await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share")
    export = await fetch_export(alice)
    token = _token(share["path"])
    assert token not in export.document_text()
    assert shares.hash_token(token) not in export.document_text()

    bob = await member(api_database, "bob")
    await import_own(api_database, bob, export.raw)
    (imported,) = (await bob.ok("GET", "/api/lists"))["items"]
    assert (imported["name"], imported["shared"]) == ("Birthday", False)
    assert (await _public(token))[0] == 200, "alice's link still opens alice's list"


async def test_the_token_is_kept_only_as_its_hash(api_database) -> None:
    from sqlalchemy import select

    from db.models import ListShare

    alice = await member(api_database, "alice")
    wishlist, *_ = await _wishlist(alice)
    token = _token((await alice.ok("PUT", f"/api/lists/{wishlist['id']}/share"))["path"])
    async with api_database.session_factory() as db:
        row = (await db.execute(select(ListShare))).scalar_one()
    assert token not in (row.nonce, row.token_hash)
    assert row.token_hash == shares.hash_token(token)
    # Without the server's secret the stored nonce rebuilds no working link.
    assert shares.make_token("x" * 64, row.nonce) != token
