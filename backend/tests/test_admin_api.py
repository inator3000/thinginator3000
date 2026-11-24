"""Settings → Admin on Thinginator: who may use it, what it changes for the
accounts, and invites as the instance's admin sets them up.

The kit tests its routes; these hold Thinginator's wiring to them (its user
and invite tables, the THING prefix, the settings table).
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.app_http import app_request
from tests.invites_support import admins_invite

pytestmark = pytest.mark.asyncio

PASSWORD = "admin-api-test-password"


async def _register(database, label: str, invite: str | None = None) -> dict:
    if invite is None:
        async with database.session_factory() as db:
            invite = await admins_invite(db)
    username = f"{label}-{uuid4().hex[:6]}"
    status, body, _ = await app_request(
        "POST",
        "/api/auth/register",
        payload={"username": username, "password": PASSWORD, "invite_code": invite},
        client_host=username,
    )
    assert status == 200, body
    return {"username": username, "token": body["access_token"]}


async def _as(account: dict, method: str, path: str, payload: dict | None = None):
    status, body, _ = await app_request(
        method,
        path,
        payload=payload,
        headers={"Authorization": f"Bearer {account['token']}"},
        client_host=account["username"],
    )
    return status, body


async def _sign_in(username: str, password: str = PASSWORD) -> tuple[int, dict]:
    status, body, _ = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": username, "password": password},
        client_host=f"login-{username}",
    )
    return status, body


async def _admin(database) -> dict:
    """A registered account made an admin, as the oldest account is."""
    account = await _register(database, "boss")
    async with database.session_factory() as db:
        from sqlalchemy import update

        from db.models import User

        await db.execute(
            update(User).where(User.username == account["username"]).values(is_admin=True)
        )
        await db.commit()
    return account


async def test_only_an_admin_reaches_the_admin_routes(api_database) -> None:
    admin, someone = await _admin(api_database), await _register(api_database, "someone")

    status, users = await _as(admin, "GET", "/api/admin/users")
    assert status == 200, users
    assert {admin["username"], someone["username"]} <= {user["username"] for user in users}
    status, body = await _as(someone, "GET", "/api/admin/users")
    assert (status, body["detail"]["code"]) == (403, "admin_required")
    status, body = await _as(someone, "PATCH", "/api/admin/settings", {"registration_mode": "open"})
    assert status == 403, body

    status, me = await _as(admin, "GET", "/api/auth/me")
    assert me["is_admin"] is True


async def test_a_disabled_account_cannot_sign_in_until_enabled(api_database) -> None:
    admin, someone = await _admin(api_database), await _register(api_database, "someone")
    status, users = await _as(admin, "GET", "/api/admin/users")
    target = next(user for user in users if user["username"] == someone["username"])

    status, body = await _as(admin, "POST", f"/api/admin/users/{target['id']}/disable")
    assert (status, body["disabled"]) == (200, True), body
    status, body = await _sign_in(someone["username"])
    assert (status, body["detail"]["code"]) == (403, "account_disabled")
    status, body = await _as(someone, "GET", "/api/things")
    assert status == 401, body

    await _as(admin, "POST", f"/api/admin/users/{target['id']}/enable")
    status, body = await _sign_in(someone["username"])
    assert status == 200, body


async def test_a_reset_code_sets_a_new_password_once(api_database) -> None:
    admin, someone = await _admin(api_database), await _register(api_database, "forgetful")
    _, users = await _as(admin, "GET", "/api/admin/users")
    target = next(user for user in users if user["username"] == someone["username"])

    status, reset = await _as(admin, "POST", f"/api/admin/users/{target['id']}/password-reset")
    assert status == 200, reset
    new_password = "a-brand-new-password"
    for expected in (204, 400):
        status, body, _ = await app_request(
            "POST",
            "/api/auth/password-reset",
            payload={"code": reset["code"], "new_password": new_password},
        )
        assert status == expected, body
    assert (await _sign_in(someone["username"]))[0] == 401
    assert (await _sign_in(someone["username"], new_password))[0] == 200


async def test_an_admin_cannot_take_their_own_admin_role(api_database) -> None:
    admin = await _admin(api_database)
    _, users = await _as(admin, "GET", "/api/admin/users")
    me = next(user for user in users if user["username"] == admin["username"])
    others = [user for user in users if user["is_admin"] and user["id"] != me["id"]]
    assert others, "another admin is left: the refusal is not the last-admin rule"

    for user_id in (me["id"], me["id"].upper()):
        status, body = await _as(admin, "PATCH", f"/api/admin/users/{user_id}", {"is_admin": False})
        assert (status, body["detail"]["code"]) == (409, "own_account"), body
    status, body = await _as(admin, "GET", "/api/auth/me")
    assert body["is_admin"] is True

    # Another admin takes it; and the last admin keeps theirs.
    status, body = await _as(
        admin, "PATCH", f"/api/admin/users/{others[0]['id']}", {"is_admin": False}
    )
    assert (status, body["is_admin"]) == (200, False), body
    status, body = await _as(admin, "PATCH", f"/api/admin/users/{me['id']}", {"is_admin": False})
    assert status == 409, body


async def test_each_account_row_says_what_the_admin_may_do_to_it(api_database) -> None:
    admin, someone = await _admin(api_database), await _register(api_database, "someone")
    _, users = await _as(admin, "GET", "/api/admin/users")
    by_name = {user["username"]: user for user in users}
    me, them = by_name[admin["username"]], by_name[someone["username"]]
    no_deletion = "Thinginator doesn’t delete accounts: disable it instead"

    own = "That’s you: another admin can do this"
    assert (me["can_disable"], me["can_change_admin"], me["can_reset_password"]) == (
        False,
        False,
        False,
    )
    assert me["reasons"] == {
        "disable": own,
        "delete": no_deletion,
        "change_admin": own,
        "reset_password": "Your own password: change it under Account → Change password",
    }
    assert (them["can_disable"], them["can_change_admin"], them["can_reset_password"]) == (
        True,
        True,
        True,
    )
    assert (me["can_delete"], them["can_delete"]) == (False, False)

    # The rows the actions answer carry the flags too: a disabled account has no reset.
    status, disabled = await _as(admin, "POST", f"/api/admin/users/{them['id']}/disable")
    assert (status, disabled["disabled"], disabled["can_reset_password"]) == (200, True, False)
    assert disabled["reasons"]["reset_password"] == "Enable the account first"
    assert disabled["can_disable"] is True, "Enable is the same switch"
    status, body = await _as(admin, "POST", f"/api/admin/users/{them['id']}/password-reset")
    assert (status, body["detail"]["code"]) == (409, "account_disabled")
    status, enabled = await _as(admin, "POST", f"/api/admin/users/{them['id']}/enable")
    assert (status, enabled["can_reset_password"]) == (200, True)
    status, promoted = await _as(
        admin, "PATCH", f"/api/admin/users/{them['id']}", {"is_admin": True}
    )
    assert (status, promoted["is_admin"], promoted["can_change_admin"]) == (200, True, True)

    # The admin's own row is refused on the server as on the page.
    for method, path in (("POST", f"/api/admin/users/{me['id']}/disable"),):
        status, body = await _as(admin, method, path)
        assert (status, body["detail"]["code"]) == (409, "own_account")
    # No reset code for oneself (a lost one could lock the admin out); for others, one.
    status, body = await _as(admin, "POST", f"/api/admin/users/{me['id']}/password-reset")
    assert (status, body["detail"]["code"]) == (409, "own_password_reset"), body
    assert "Account → Change password" in body["detail"]["message"]
    status, body = await _as(admin, "POST", f"/api/admin/users/{them['id']}/password-reset")
    assert status == 200 and body["code"], body


async def test_an_invite_reads_thing_and_is_shown_once(api_database) -> None:
    admin = await _admin(api_database)
    status, created = await _as(admin, "POST", "/api/invites", {"note": "for a friend"})
    assert status == 200, created
    code = created["code"]
    assert code.startswith("THING-") and len(code) == len("THING-XXXX-XXXX-XXXX"), code

    _, listed = await _as(admin, "GET", "/api/invites")
    row = next(invite for invite in listed if invite["id"] == created["id"])
    assert row["code"] is None and row["hint"] == code[-4:]

    # Typed without the prefix and in lower case, it still admits one account.
    await _register(api_database, "friend", code.removeprefix("THING-").lower())
    _, listed = await _as(admin, "GET", "/api/invites")
    assert (
        next(invite for invite in listed if invite["id"] == created["id"])["status"] == "redeemed"
    )


async def test_an_invite_revoked_by_id_no_longer_admits(api_database) -> None:
    admin = await _admin(api_database)
    _, created = await _as(admin, "POST", "/api/invites", {})
    status, body = await _as(admin, "DELETE", f"/api/invites/by-id/{created['id']}")
    assert status == 200, body
    status, body, _ = await app_request(
        "POST",
        "/api/auth/register",
        payload={"username": "too-late", "password": PASSWORD, "invite_code": created["code"]},
        client_host="too-late",
    )
    assert status == 400, body


async def test_the_registration_mode_and_invite_creators_follow_the_admin(api_database) -> None:
    admin, someone = await _admin(api_database), await _register(api_database, "someone")

    status, settings = await _as(
        admin,
        "PATCH",
        "/api/admin/settings",
        {"registration_mode": "closed", "invite_creators": "admins"},
    )
    assert status == 200, settings
    status, registration, _ = await app_request("GET", "/api/auth/registration")
    assert registration == {"mode": "closed", "invite_code_prefix": "THING"}
    async with api_database.session_factory() as db:
        invite = await admins_invite(db)
    status, body, _ = await app_request(
        "POST",
        "/api/auth/register",
        payload={"username": "shut-out", "password": PASSWORD, "invite_code": invite},
        client_host="shut-out",
    )
    assert (status, body["detail"]["code"]) == (403, "registration_closed")

    status, body = await _as(someone, "POST", "/api/invites", {})
    assert status == 403, body
    _, mine = await _as(someone, "GET", "/api/invites/settings")
    assert mine["can_create"] is False

    await _as(admin, "PATCH", "/api/admin/settings", {"registration_mode": "open"})
    status, body, _ = await app_request(
        "POST",
        "/api/auth/register",
        payload={"username": "walk-in", "password": PASSWORD},
        client_host="walk-in",
    )
    assert status == 200, body


async def test_with_no_account_yet_registration_asks_for_the_setup_code(api_database) -> None:
    status, registration, _ = await app_request("GET", "/api/auth/registration")
    assert (status, registration) == (200, {"mode": "bootstrap", "invite_code_prefix": "THING"})
    # No BOOTSTRAP_CODE in this environment: nothing admits the first account.
    status, body, _ = await app_request(
        "POST",
        "/api/auth/register",
        payload={"username": "first", "password": PASSWORD, "invite_code": "anything"},
        client_host="first",
    )
    assert (status, body["detail"]["code"]) == (400, "bootstrap_code_invalid")
