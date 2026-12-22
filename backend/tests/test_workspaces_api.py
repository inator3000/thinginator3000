"""Workspaces a user manages: create, rename, delete; members, their roles
and invites (``app/application/workspaces/commands.py`` states the rules).

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, update

from db.models import Thing, ThingFile, ThingImport, User, WorkspaceInvite, WorkspaceMembership
from tests.app_http import app_request, app_request_raw
from tests.files_support import image_bytes, multipart
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio


async def call_in(who: Member, workspace_id: str, method: str, path: str, payload=None):
    """A request inside one workspace (the header the app's client sends)."""

    return await app_request(
        method,
        path,
        payload=payload,
        headers={"authorization": f"Bearer {who.token}", "x-workspace-id": workspace_id},
        client_host=who.host,
    )


async def personal_id(who: Member) -> str:
    listed = await who.ok("GET", "/api/workspaces")
    (personal,) = [one for one in listed["workspaces"] if one["kind"] == "personal"]
    return personal["id"]


async def personal_name(who: Member) -> str:
    """A new account's own workspace is "<name>'s home" (backend-kit 2.28)."""
    return f"{(await who.ok('GET', '/api/auth/me'))['username']}'s home"


async def joined(owner: Member, guest: Member, workspace_id: str, role: str = "editor") -> None:
    invite = await owner.ok("POST", f"/api/workspaces/{workspace_id}/invites", {"role": role})
    await guest.ok("POST", f"/api/workspace-invites/{invite['code']}/accept")


async def test_registering_names_the_personal_workspace_after_the_user_s_home(api_database) -> None:
    # "shinji's workspace" was cut off in the workspace switcher; "shinji's home" fits.
    shinji = await member(api_database, "shinji")
    username = (await shinji.ok("GET", "/api/auth/me"))["username"]
    listed = await shinji.ok("GET", "/api/workspaces")
    assert [(one["kind"], one["name"]) for one in listed["workspaces"]] == [
        ("personal", f"{username}'s home")
    ]


async def test_a_new_workspace_is_shared_owned_by_its_creator_and_listed(api_database) -> None:
    alice = await member(api_database, "alice")
    created = await alice.ok("POST", "/api/workspaces", {"name": "  Workshop  "})
    assert created["name"] == "Workshop"
    assert (created["kind"], created["role"]) == ("shared", "owner")

    listed = await alice.ok("GET", "/api/workspaces")
    assert {one["name"] for one in listed["workspaces"]} == {await personal_name(alice), "Workshop"}
    me = await alice.ok("GET", "/api/auth/me")
    assert created["id"] in {one["id"] for one in me["workspaces"]}

    detail = await alice.ok("GET", f"/api/workspaces/{created['id']}")
    assert [(one["role"], one["you"]) for one in detail["members"]] == [("owner", True)]
    assert detail["contents"] == {
        "things": 0,
        "classes": 0,
        "photos": 0,
        "documents": 0,
        "file_bytes": 0,
    }
    assert detail["leave_blocked"] == "last_owner"
    assert detail["delete_blocked"] is None

    for wrong in ("", "   ", "a\nb", "x" * 81):
        status, body, _ = await alice.call("POST", "/api/workspaces", {"name": wrong})
        assert status == 422, (wrong, body)


async def test_a_personal_workspace_stays_with_its_owner(api_database) -> None:
    alice = await member(api_database, "alice")
    personal = await personal_id(alice)
    detail = await alice.ok("GET", f"/api/workspaces/{personal}")
    assert (detail["leave_blocked"], detail["delete_blocked"]) == ("personal", "personal")

    status, body, _ = await alice.call(
        "DELETE", f"/api/workspaces/{personal}", {"confirm_name": "Personal"}
    )
    assert (status, body["detail"]["code"]) == (409, "workspace.personal")
    me = (await alice.ok("GET", "/api/auth/me"))["id"]
    status, body, _ = await alice.call("DELETE", f"/api/workspaces/{personal}/members/{me}")
    assert (status, body["detail"]["code"]) == (409, "workspace.personal")
    # It can be renamed, and shared.
    renamed = await alice.ok("PATCH", f"/api/workspaces/{personal}", {"name": "Home"})
    assert renamed["name"] == "Home"

    # Shared with a second owner, it still stays with Alice: Bob, an owner too,
    # can neither demote nor remove her.
    bob = await member(api_database, "bob")
    await joined(alice, bob, personal, "editor")
    bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]
    await alice.ok("PATCH", f"/api/workspaces/{personal}/members/{bob_id}", {"role": "owner"})
    for method, payload in (("PATCH", {"role": "editor"}), ("DELETE", None)):
        status, body, _ = await bob.call(
            method, f"/api/workspaces/{personal}/members/{me}", payload
        )
        assert (status, body["detail"]["code"]) == (409, "workspace.personal"), method
    alice_row = [
        one
        for one in (await alice.ok("GET", f"/api/workspaces/{personal}"))["members"]
        if one["you"]
    ]
    assert [(one["role"], one["personal_owner"]) for one in alice_row] == [("owner", True)]


async def test_someone_elses_workspace_answers_as_one_that_never_existed(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    for workspace_id in (workshop["id"], str(uuid4())):
        for method, path, payload in (
            ("GET", f"/api/workspaces/{workspace_id}", None),
            ("PATCH", f"/api/workspaces/{workspace_id}", {"name": "Mine"}),
            ("DELETE", f"/api/workspaces/{workspace_id}", {"confirm_name": "Workshop"}),
            ("POST", f"/api/workspaces/{workspace_id}/invites", {"role": "editor"}),
        ):
            status, body, _ = await bob.call(method, path, payload)
            assert (status, body["detail"]["code"]) == (404, "workspace.not_found"), (method, path)
    assert (await alice.ok("GET", f"/api/workspaces/{workshop['id']}"))["name"] == "Workshop"


async def test_a_link_into_another_of_ones_workspaces_finds_it_and_an_outsider_learns_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    workshop = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    await joined(alice, carol, workshop, "viewer")

    made = {}
    for kind, path, payload in (
        ("thing", "/api/things", {"name": "Lathe"}),
        ("list", "/api/lists", {"name": "To sell", "kind": "static"}),
        ("class", "/api/classes", {"name": "Machine", "fields": []}),
    ):
        status, body, _ = await call_in(alice, workshop, "POST", path, payload)
        assert status == 201, body
        made[kind] = body["id"]

    for kind, item_id in made.items():
        path = f"/api/workspaces/holding/{kind}/{item_id}"
        # A member of any role, whichever workspace the page is in.
        for who in (alice, carol):
            status, body, _ = await call_in(who, await personal_id(who), "GET", path)
            assert (status, body) == (200, {"workspace_id": workshop}), (kind, who)
        # Someone outside: the answer of an id that never existed, to the byte.
        foreign = await bob.call("GET", path)
        missing = await bob.call("GET", f"/api/workspaces/holding/{kind}/{uuid4()}")
        assert foreign[:2] == missing[:2], kind
        assert (missing[0], missing[1]["detail"]["code"]) == (404, "workspace.not_found")
        # The kind is part of the question.
        other = "list" if kind != "list" else "thing"
        status, _body, _ = await alice.call("GET", f"/api/workspaces/holding/{other}/{item_id}")
        assert status == 404

    # A member who left is an outsider again.
    carol_id = (await carol.ok("GET", "/api/auth/me"))["id"]
    await alice.ok("DELETE", f"/api/workspaces/{workshop}/members/{carol_id}")
    status, _body, _ = await carol.call("GET", f"/api/workspaces/holding/thing/{made['thing']}")
    assert status == 404


async def test_an_invite_lets_one_account_join_once_in_its_role(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    invite = await alice.ok(
        "POST", f"/api/workspaces/{workshop['id']}/invites", {"role": "viewer", "note": "for bob"}
    )
    assert invite["role"] == "viewer" and invite["note"] == "for bob" and invite["code"]
    pending = (await alice.ok("GET", f"/api/workspaces/{workshop['id']}"))["invites"]
    assert [one["id"] for one in pending] == [invite["id"]]
    assert "code" not in pending[0], "the code is shown once"

    preview = await bob.ok("GET", f"/api/workspace-invites/{invite['code']}")
    assert preview["workspace_name"] == "Workshop"
    assert preview["role"] == "viewer"
    assert preview["already_member"] is False
    joined_as = await bob.ok("POST", f"/api/workspace-invites/{invite['code']}/accept")
    assert (joined_as["id"], joined_as["role"]) == (workshop["id"], "viewer")
    seen = await bob.ok("GET", f"/api/workspaces/{workshop['id']}")
    assert sorted(one["role"] for one in seen["members"]) == ["owner", "viewer"]
    assert seen["invites"] == [], "pending invites are an owner's view"

    status, body, _ = await carol.call("POST", f"/api/workspace-invites/{invite['code']}/accept")
    assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found"), "used up"
    assert (await alice.ok("GET", f"/api/workspaces/{workshop['id']}"))["invites"] == []

    # A member already in it keeps a second invite unused.
    second = await alice.ok("POST", f"/api/workspaces/{workshop['id']}/invites", {})
    assert second["role"] == "editor"
    status, body, _ = await bob.call("POST", f"/api/workspace-invites/{second['code']}/accept")
    assert (status, body["detail"]["code"]) == (409, "workspace.already_member")
    await carol.ok("POST", f"/api/workspace-invites/{second['code']}/accept")

    # Never an owner by invite.
    status, _body, _ = await alice.call(
        "POST", f"/api/workspaces/{workshop['id']}/invites", {"role": "owner"}
    )
    assert status == 422


async def test_a_revoked_or_expired_invite_is_no_invite(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    revoked = await alice.ok("POST", f"/api/workspaces/{workshop['id']}/invites", {})
    await alice.ok("DELETE", f"/api/workspaces/{workshop['id']}/invites/{revoked['id']}")
    expired = await alice.ok("POST", f"/api/workspaces/{workshop['id']}/invites", {})
    async with api_database.session_factory() as db:
        await db.execute(
            update(WorkspaceInvite)
            .where(WorkspaceInvite.id == UUID(expired["id"]))
            .values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
        await db.commit()
    for code in (revoked["code"], expired["code"], "not-a-code"):
        status, body, _ = await bob.call("GET", f"/api/workspace-invites/{code}")
        assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found")
        status, body, _ = await bob.call("POST", f"/api/workspace-invites/{code}/accept")
        assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found")
    assert (await alice.ok("GET", f"/api/workspaces/{workshop['id']}"))["invites"] == []
    status, body, _ = await alice.call(
        "DELETE", f"/api/workspaces/{workshop['id']}/invites/{revoked['id']}"
    )
    assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found")


async def test_owners_manage_and_the_last_owner_stays(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    space = workshop["id"]
    await joined(alice, bob, space, "editor")
    alice_id = (await alice.ok("GET", "/api/auth/me"))["id"]
    bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]

    pending = await alice.ok("POST", f"/api/workspaces/{space}/invites", {"note": "for carol"})

    # An editor neither renames, invites, revokes an invite nor changes roles,
    # and does not see the pending invites.
    assert (await bob.ok("GET", f"/api/workspaces/{space}"))["invites"] == []
    for method, path, payload in (
        ("PATCH", f"/api/workspaces/{space}", {"name": "Bob's"}),
        ("POST", f"/api/workspaces/{space}/invites", {}),
        ("DELETE", f"/api/workspaces/{space}/invites/{pending['id']}", None),
        ("PATCH", f"/api/workspaces/{space}/members/{alice_id}", {"role": "viewer"}),
        ("DELETE", f"/api/workspaces/{space}/members/{alice_id}", None),
        ("DELETE", f"/api/workspaces/{space}", {"confirm_name": "Workshop"}),
    ):
        status, body, _ = await bob.call(method, path, payload)
        assert (status, body["detail"]["code"]) == (403, "workspace.owner_required"), (method, path)
    still = (await alice.ok("GET", f"/api/workspaces/{space}"))["invites"]
    assert [one["id"] for one in still] == [pending["id"]]

    # The only owner cannot step down or leave.
    status, body, _ = await alice.call(
        "PATCH", f"/api/workspaces/{space}/members/{alice_id}", {"role": "editor"}
    )
    assert (status, body["detail"]["code"]) == (409, "workspace.last_owner")
    status, body, _ = await alice.call("DELETE", f"/api/workspaces/{space}/members/{alice_id}")
    assert (status, body["detail"]["code"]) == (409, "workspace.last_owner")

    promoted = await alice.ok(
        "PATCH", f"/api/workspaces/{space}/members/{bob_id}", {"role": "owner"}
    )
    assert promoted["role"] == "owner"
    detail = await alice.ok("GET", f"/api/workspaces/{space}")
    assert detail["leave_blocked"] is None
    # Alice leaves; Bob is the last owner now.
    await alice.ok("DELETE", f"/api/workspaces/{space}/members/{alice_id}")
    status, body, _ = await alice.call("GET", f"/api/workspaces/{space}")
    assert (status, body["detail"]["code"]) == (404, "workspace.not_found")
    assert (await bob.ok("GET", f"/api/workspaces/{space}"))["leave_blocked"] == "last_owner"


async def test_a_removed_member_loses_the_workspace_and_its_tokens(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    space = workshop["id"]
    await joined(alice, bob, space, "editor")
    bob_id = (await bob.ok("GET", "/api/auth/me"))["id"]
    status, token, _ = await call_in(bob, space, "POST", "/api/tokens", {"name": "script"})
    assert status in (200, 201), token
    status, _body, _ = await app_request(
        "GET", "/api/things", headers={"x-api-token": token["plaintext"]}, client_host=bob.host
    )
    assert status == 200

    await alice.ok("DELETE", f"/api/workspaces/{space}/members/{bob_id}")
    status, _body, _ = await bob.call("GET", f"/api/workspaces/{space}")
    assert status == 404
    status, _body, _ = await call_in(bob, space, "GET", "/api/things")
    assert status in (403, 404)
    status, _body, _ = await app_request(
        "GET", "/api/things", headers={"x-api-token": token["plaintext"]}, client_host=bob.host
    )
    assert status == 401, "the token acted in the workspace: it went with the membership"


async def _open_invite(owner: Member, space: str, note: str) -> dict:
    return await owner.ok("POST", f"/api/workspaces/{space}/invites", {"note": note})


async def _co_owner(owner: Member, guest: Member, space: str) -> str:
    """``guest`` joins and is made an owner; their user id."""

    await joined(owner, guest, space)
    guest_id = (await guest.ok("GET", "/api/auth/me"))["id"]
    await owner.ok("PATCH", f"/api/workspaces/{space}/members/{guest_id}", {"role": "owner"})
    return guest_id


@pytest.mark.parametrize("how", ["removed", "left", "demoted", "stepped_down"])
async def test_an_owner_s_open_invites_end_with_their_ownership(api_database, how: str) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    bob_id = await _co_owner(alice, bob, space)
    kept = [await _open_invite(bob, space, "for later") for _ in range(2)]
    alices = await _open_invite(alice, space, "alice's own")
    # Bob's invite to another workspace of his is none of this one's business.
    garage = (await bob.ok("POST", "/api/workspaces", {"name": "Garage"}))["id"]
    elsewhere = await _open_invite(bob, garage, "to the garage")

    row = f"/api/workspaces/{space}/members/{bob_id}"
    if how in ("removed", "left"):
        await (alice if how == "removed" else bob).ok("DELETE", row)
    else:
        await (alice if how == "demoted" else bob).ok("PATCH", row, {"role": "viewer"})

    seen = (await alice.ok("GET", f"/api/workspaces/{space}"))["invites"]
    assert [one["note"] for one in seen] == ["alice's own"]
    for who, invite in ((bob, kept[0]), (carol, kept[1])):
        status, body, _ = await who.call("POST", f"/api/workspace-invites/{invite['code']}/accept")
        assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found")
    await carol.ok("POST", f"/api/workspace-invites/{alices['code']}/accept")
    await carol.ok("POST", f"/api/workspace-invites/{elsewhere['code']}/accept")


async def test_a_member_who_becomes_an_owner_or_stays_one_keeps_their_invites(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    bob_id = await _co_owner(alice, bob, space)
    await _open_invite(bob, space, "still good")
    await alice.ok("PATCH", f"/api/workspaces/{space}/members/{bob_id}", {"role": "owner"})
    seen = (await alice.ok("GET", f"/api/workspaces/{space}"))["invites"]
    assert [one["note"] for one in seen] == ["still good"]


async def test_an_invite_of_a_disabled_account_lets_no_one_in(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    carol = await member(api_database, "carol")
    alice_id = (await alice.ok("GET", "/api/auth/me"))["id"]
    async with api_database.session_factory() as db:
        await db.execute(update(User).where(User.id == UUID(alice_id)).values(is_admin=True))
        await db.commit()
    space = (await alice.ok("POST", "/api/workspaces", {"name": "Workshop"}))["id"]
    bob_id = await _co_owner(alice, bob, space)
    code = (await _open_invite(bob, space, "bob's"))["code"]
    await carol.ok("GET", f"/api/workspace-invites/{code}")

    await alice.ok("POST", f"/api/admin/users/{bob_id}/disable")

    for method, path in (("GET", ""), ("POST", "/accept")):
        status, body, _ = await carol.call(method, f"/api/workspace-invites/{code}{path}")
        assert (status, body["detail"]["code"]) == (404, "workspace.invite_not_found"), method
    assert (await alice.ok("GET", f"/api/workspaces/{space}"))["invites"] == []
    await alice.ok("POST", f"/api/admin/users/{bob_id}/enable")
    status, _body, _ = await carol.call("POST", f"/api/workspace-invites/{code}/accept")
    assert status == 404, "enabled again, the old link stays dead"


async def test_rename_and_default_currency_are_the_workspaces_own(api_database) -> None:
    alice = await member(api_database, "alice")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    changed = await alice.ok(
        "PATCH", f"/api/workspaces/{workshop['id']}", {"name": "Garage", "default_currency": "uah"}
    )
    assert changed["name"] == "Garage"
    detail = await alice.ok("GET", f"/api/workspaces/{workshop['id']}")
    assert detail["default_currency"] == "UAH"
    status, settings, _ = await call_in(alice, workshop["id"], "GET", "/api/settings")
    assert (status, settings["default_currency"]) == (200, "UAH")
    status, settings, _ = await call_in(alice, await personal_id(alice), "GET", "/api/settings")
    assert settings["default_currency"] == "EUR", "the other workspace keeps its own"


async def test_deleting_a_workspace_takes_everything_in_it_and_needs_its_name(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    space = workshop["id"]
    await joined(alice, bob, space, "editor")
    status, shelf, _ = await call_in(alice, space, "POST", "/api/things", {"name": "Shelf"})
    assert status in (200, 201), shelf
    status, drill, _ = await call_in(
        alice, space, "POST", "/api/things", {"name": "Drill", "parent_id": shelf["id"]}
    )
    assert status in (200, 201), drill
    body, content_type = multipart(image_bytes(), "drill.png", "image/png", {})
    status, _headers, _photo = await app_request_raw(
        "POST",
        f"/api/things/{drill['id']}/photos",
        body=body,
        content_type=content_type,
        headers={"authorization": f"Bearer {alice.token}", "x-workspace-id": space},
        client_host=alice.host,
    )
    assert status in (200, 201)
    detail = await alice.ok("GET", f"/api/workspaces/{space}")
    assert detail["contents"]["things"] == 2
    assert detail["contents"]["photos"] == 1 and detail["contents"]["file_bytes"] > 0
    files_dir = storage["store"].root if hasattr(storage["store"], "root") else None

    status, body, _ = await alice.call(
        "DELETE", f"/api/workspaces/{space}", {"confirm_name": "workshop"}
    )
    assert (status, body["detail"]["code"]) == (422, "workspace.confirm_mismatch")

    # An import on its way into it keeps it; one whose last lease ran out
    # (failed, as the imports API says) does not.
    async with api_database.session_factory() as db:
        job = ThingImport(
            workspace_id=UUID(space),
            file_name="x.zip",
            size_bytes=1,
            status="queued",
            available_at=datetime.now(UTC),
        )
        dead = ThingImport(
            workspace_id=UUID(space),
            file_name="y.zip",
            size_bytes=1,
            status="running",
            available_at=None,
        )
        db.add_all([job, dead])
        await db.commit()
        job_id = job.id
    status, body, _ = await alice.call(
        "DELETE", f"/api/workspaces/{space}", {"confirm_name": "Workshop"}
    )
    assert (status, body["detail"]["code"]) == (409, "workspace.import_running")
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingImport).where(ThingImport.id == job_id).values(status="failed")
        )
        await db.commit()

    async with api_database.session_factory() as db:
        file_ids = (
            (await db.execute(select(ThingFile.id).where(ThingFile.workspace_id == UUID(space))))
            .scalars()
            .all()
        )
    assert len(file_ids) == 1
    stored = storage["store"].open(UUID(space), file_ids[0], next(iter(_variants())))
    assert stored is not None, "the photo is on disk before the delete"

    assert await alice.ok("DELETE", f"/api/workspaces/{space}", {"confirm_name": "Workshop"}) == {
        "ok": True
    }
    for who in (alice, bob):
        status, body, _ = await who.call("GET", f"/api/workspaces/{space}")
        assert (status, body["detail"]["code"]) == (404, "workspace.not_found")
    async with api_database.session_factory() as db:
        for model in (Thing, ThingFile, ThingImport, WorkspaceMembership, WorkspaceInvite):
            left = (
                await db.execute(
                    select(func.count()).select_from(model).where(model.workspace_id == UUID(space))
                )
            ).scalar_one()
            assert left == 0, model.__tablename__
    assert storage["store"].open(UUID(space), file_ids[0], next(iter(_variants()))) is None
    assert files_dir is None or not any(files_dir.glob(f"**/{file_ids[0]}*"))
    assert {one["name"] for one in (await bob.ok("GET", "/api/workspaces"))["workspaces"]} == {
        await personal_name(bob)
    }


def _variants():
    from app.ports.files import Variant

    return list(Variant)


async def test_an_api_token_cannot_manage_workspaces(api_database) -> None:
    alice = await member(api_database, "alice")
    status, token, _ = await alice.call("POST", "/api/tokens", {"name": "script"})
    assert status in (200, 201), token
    headers = {"x-api-token": token["plaintext"]}
    status, _body, _ = await app_request(
        "POST",
        "/api/workspaces",
        payload={"name": "Sneaky"},
        headers=headers,
        client_host=alice.host,
    )
    assert status == 401
    status, _body, _ = await app_request(
        "GET",
        f"/api/workspaces/{await personal_id(alice)}",
        headers=headers,
        client_host=alice.host,
    )
    assert status == 401
    # Nor may it look past its own workspace for where something lives.
    status, _body, _ = await app_request(
        "GET",
        f"/api/workspaces/holding/thing/{uuid4()}",
        headers=headers,
        client_host=alice.host,
    )
    assert status == 401
