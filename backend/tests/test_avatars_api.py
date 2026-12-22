"""Account avatars in Thinginator: the picture an account sets is on its
``/auth/me`` and on every Members list it is in, served to the people who
share a workspace with it and to the instance admin, to nobody else.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import json
from io import BytesIO

import pytest
from inator_backend_kit.oidc import ProviderSettings
from PIL import Image
from sqlalchemy import select, update

from app import main
from db.models import OidcIdentity, User, UserAvatar
from tests.app_http import app_request_raw
from tests.files_support import download, image_bytes, multipart
from tests.test_workspaces_api import joined
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ISSUER = "https://auth.example.test/application/o/thinginator/"
WHOLE = {"crop_x": "0", "crop_y": "0", "crop_w": "1", "crop_h": "1"}


async def set_avatar(who, data: bytes, **crop: str):
    body, multipart_type = multipart(data, "me.jpg", "image/jpeg", {**WHOLE, **crop})
    status, _headers, response = await app_request_raw(
        "PUT",
        "/api/auth/avatar",
        body=body,
        content_type=multipart_type,
        headers={"authorization": f"Bearer {who.token}"},
        client_host=who.host,
    )
    return status, (json.loads(response) if response else {})


async def me(who) -> dict:
    return await who.ok("GET", "/api/auth/me")


async def test_a_picture_is_on_me_and_on_the_members_list_until_removed(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "editor")
    assert (await me(alice))["avatar"] is None

    status, body = await set_avatar(
        alice, image_bytes(size=(400, 300), fmt="JPEG", exif_orientation=1)
    )
    assert status == 200, body
    url = body["avatar"]
    assert (await me(alice))["avatar"] == url
    # The workspaces are still on /auth/me beside it.
    assert any(one["id"] == space for one in (await me(alice))["workspaces"])
    members = {
        one["username"]: one["avatar"]
        for one in (await bob.ok("GET", f"/api/workspaces/{space}"))["members"]
    }
    assert sorted(members.values(), key=str) == sorted([url, None], key=str)

    status, headers, picture = await download(bob.token, bob.host, url)
    assert status == 200
    assert headers["content-type"] == "image/webp"
    decoded = Image.open(BytesIO(picture))
    assert decoded.size == (256, 256)
    assert not decoded.getexif()

    await alice.ok("DELETE", "/api/auth/avatar")
    assert (await me(alice))["avatar"] is None
    assert (await download(bob.token, bob.host, url))[0] == 404


async def test_only_people_who_share_a_workspace_and_the_admin_see_a_picture(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, bob, space, "viewer")
    url = (await set_avatar(alice, image_bytes(fmt="JPEG", size=(120, 120))))[1]["avatar"]

    assert (await download(alice.token, alice.host, url))[0] == 200
    assert (await download(bob.token, bob.host, url))[0] == 200
    status, _headers, body = await download(carol.token, carol.host, url)
    assert status == 404
    assert json.loads(body)["detail"]["code"] == "avatar.not_found"

    carol_name = (await me(carol))["username"]
    async with api_database.session_factory() as db:
        await db.execute(update(User).where(User.username == carol_name).values(is_admin=True))
        await db.commit()
    assert (await download(carol.token, carol.host, url))[0] == 200


async def test_what_is_not_a_photo_sets_no_picture(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body = await set_avatar(alice, b"<svg xmlns='http://www.w3.org/2000/svg'/>")
    assert (status, body["detail"]["code"]) == (422, "avatar.unsupported_type")
    assert (await me(alice))["avatar"] is None


async def test_the_admin_users_list_shows_each_account_s_picture(api_database) -> None:
    alice = await member(api_database, "alice")
    boss = await member(api_database, "boss")
    url = (await set_avatar(alice, image_bytes(fmt="JPEG", size=(120, 120))))[1]["avatar"]
    async with api_database.session_factory() as db:
        boss_name = (await me(boss))["username"]
        await db.execute(update(User).where(User.username == boss_name).values(is_admin=True))
        await db.commit()

    rows = {row["username"]: row["avatar"] for row in await boss.ok("GET", "/api/admin/users")}
    assert rows[(await me(alice))["username"]] == url
    assert rows[boss_name] is None
    # The admin shares no workspace with alice and still sees the picture.
    assert (await download(boss.token, boss.host, url))[0] == 200


async def test_me_says_whether_the_picture_came_from_single_sign_on(
    api_database, monkeypatch
) -> None:
    # Settings → Account marks a picture single sign-on brought (and would
    # bring back) and keeps Remove off for it; an uploaded one is the
    # account's own.
    monkeypatch.setattr(
        main.sso,
        "provider",
        ProviderSettings(
            slug="authentik",
            label="Authentik",
            issuer=ISSUER,
            client_id="thinginator",
        ),
    )
    alice = await member(api_database, "alice")
    assert ((await me(alice))["avatar_source"], (await me(alice))["avatar_sso_label"]) == (
        None,
        None,
    )

    status, _ = await set_avatar(alice, image_bytes(fmt="JPEG", size=(120, 120)))
    assert status == 200
    assert ((await me(alice))["avatar_source"], (await me(alice))["avatar_sso_label"]) == (
        "upload",
        None,
    )

    # The provider's picture: the identity recorded the digest of the avatar
    # it became (backend-kit oidc pictures), as a sign-in would.
    username = (await me(alice))["username"]
    async with api_database.session_factory() as db:
        user_id = (await db.execute(select(User.id).where(User.username == username))).scalar_one()
        digest = (
            await db.execute(select(UserAvatar.sha256).where(UserAvatar.user_id == user_id))
        ).scalar_one()
        db.add(
            OidcIdentity(
                user_id=user_id,
                provider="authentik",
                issuer=ISSUER,
                subject="alice-sub",
                picture_url="https://auth.example.test/alice.png",
                picture_sha256=digest,
            )
        )
        await db.commit()
    assert ((await me(alice))["avatar_source"], (await me(alice))["avatar_sso_label"]) == (
        "sso",
        "Authentik",
    )

    await alice.ok("DELETE", "/api/auth/avatar")
    assert ((await me(alice))["avatar_source"], (await me(alice))["avatar_sso_label"]) == (
        None,
        None,
    )


async def test_the_account_takes_no_picture_by_address(api_database) -> None:
    # A picture is uploaded; an address of another site would tell it who looks.
    alice = await member(api_database, "alice")
    sent = {"avatar_url": "https://pictures.example/me.png", "locale": "uk"}
    await alice.ok("PATCH", "/api/auth/me", sent)
    me = await alice.ok("GET", "/api/auth/me")
    assert me["locale"] == "uk", "the rest of the profile is saved"
    assert "pictures.example" not in str(me)
