"""Workspace avatars in Thinginator: a workspace's owners and editors set and
remove its picture, every member sees it on /auth/me, on GET /workspaces and
behind its URL; a viewer cannot change it, and to anyone else the workspace
does not exist. The picture goes with the workspace.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import json
from io import BytesIO

import pytest
from PIL import Image
from sqlalchemy import func, select

from db.models import WorkspaceAvatar
from tests.app_http import app_request_raw
from tests.files_support import download, image_bytes, multipart
from tests.test_workspaces_api import joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

WHOLE = {"crop_x": "0", "crop_y": "0", "crop_w": "1", "crop_h": "1"}


async def set_picture(who, space: str, data: bytes, mime: str = "image/jpeg"):
    body, multipart_type = multipart(data, "logo.jpg", mime, WHOLE)
    status, _headers, response = await app_request_raw(
        "PUT",
        f"/api/workspaces/{space}/avatar",
        body=body,
        content_type=multipart_type,
        headers={"authorization": f"Bearer {who.token}"},
        client_host=who.host,
    )
    return status, (json.loads(response) if response else {})


async def listed(who, space: str) -> tuple[str | None, str | None]:
    """The workspace's ``avatar`` on /auth/me and on GET /workspaces."""

    me = await who.ok("GET", "/api/auth/me")
    workspaces = await who.ok("GET", "/api/workspaces")
    pick = lambda rows: next(one["avatar"] for one in rows if one["id"] == space)
    return pick(me["workspaces"]), pick(workspaces["workspaces"])


async def test_an_editors_picture_is_every_members_until_removed(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    await joined(alice, carol, space, "viewer")
    assert await listed(alice, space) == (None, None)

    status, body = await set_picture(
        bob, space, image_bytes(size=(400, 300), fmt="JPEG", exif_orientation=1)
    )
    assert status == 200, body
    url = body["avatar"]
    assert url.startswith(f"/api/workspaces/{space}/avatar/")
    for who in (alice, bob, carol):
        assert await listed(who, space) == (url, url)

    status, headers, picture = await download(carol.token, carol.host, url)
    assert status == 200
    assert headers["content-type"] == "image/webp"
    decoded = Image.open(BytesIO(picture))
    assert decoded.size == (256, 256)
    assert not decoded.getexif()

    await alice.ok("DELETE", f"/api/workspaces/{space}/avatar")
    assert await listed(carol, space) == (None, None)
    assert (await download(carol.token, carol.host, url))[0] == 404


async def test_a_viewer_cannot_change_or_remove_it_and_a_stranger_learns_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    dave = await member(api_database, "dave")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "viewer")
    url = (await set_picture(alice, space, image_bytes(fmt="JPEG", size=(120, 120))))[1]["avatar"]

    status, body = await set_picture(bob, space, image_bytes(fmt="JPEG", size=(90, 90)))
    assert (status, body["detail"]["code"]) == (403, "workspace_read_only")
    status, body, _ = await bob.call("DELETE", f"/api/workspaces/{space}/avatar")
    assert (status, body["detail"]["code"]) == (403, "workspace_read_only")
    assert await listed(bob, space) == (url, url)

    status, body = await set_picture(dave, space, image_bytes(fmt="JPEG", size=(90, 90)))
    assert (status, body["detail"]["code"]) == (404, "workspace_not_found")
    status, _headers, served = await download(dave.token, dave.host, url)
    assert (status, json.loads(served)["detail"]["code"]) == (404, "avatar.not_found")


async def test_what_is_not_a_photo_sets_no_picture(api_database) -> None:
    alice = await member(api_database, "alice")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    status, body = await set_picture(
        alice, space, b"<svg xmlns='http://www.w3.org/2000/svg'/>", "image/svg+xml"
    )
    assert (status, body["detail"]["code"]) == (422, "avatar.unsupported_type")
    assert await listed(alice, space) == (None, None)


async def test_the_picture_goes_with_the_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    url = (await set_picture(alice, space, image_bytes(fmt="JPEG", size=(120, 120))))[1]["avatar"]
    await alice.ok("DELETE", f"/api/workspaces/{space}", {"confirm_name": "Workshop"})
    assert (await download(alice.token, alice.host, url))[0] == 404
    async with api_database.session_factory() as db:
        assert await db.scalar(select(func.count()).select_from(WorkspaceAvatar)) == 0
