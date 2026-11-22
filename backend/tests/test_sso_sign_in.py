"""Single sign-on on Thinginator: the kit tests the protocol and the lockout
guard; these hold Thinginator's wiring to it (off without the environment,
its identity table, the personal workspace an account made by sign-on gets).

The provider is the kit's FakeOidcProvider (a local JWKS, no network).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from inator_backend_kit.oidc import ProviderSettings
from inator_backend_kit.oidc.provider import OidcProviderClient
from inator_backend_kit.oidc.testing import FakeOidcProvider
from sqlalchemy import select, update

from app import main
from app.main import app
from db.models import OidcIdentity, User, Workspace
from tests.app_http import PUBLIC_ORIGIN
from tests.invites_support import admins_invite

pytestmark = pytest.mark.asyncio

PASSWORD = "sso-test-password"


@pytest.fixture
def idp(monkeypatch) -> FakeOidcProvider:
    provider = FakeOidcProvider()
    real = OidcProviderClient._http

    def through_fake(self):
        self.transport = provider.transport
        return real(self)

    monkeypatch.setattr(OidcProviderClient, "_http", through_fake)
    return provider


@pytest.fixture
def configured(monkeypatch, idp) -> FakeOidcProvider:
    """As if OIDC_ISSUER, OIDC_CLIENT_ID and OIDC_AUTO_REGISTER=on were set at startup."""

    provider = ProviderSettings(
        slug="sso", label="Authentik", issuer=idp.issuer, client_id=idp.client_id
    )
    monkeypatch.setattr(main.sso, "provider", provider)
    monkeypatch.setattr(main.sso, "registration", True)
    return idp


def browser(host: str) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=app, client=(host, 40000)),
        base_url=PUBLIC_ORIGIN,
        headers={"Origin": PUBLIC_ORIGIN},
    )


async def _admin(database, http: AsyncClient) -> dict[str, str]:
    async with database.session_factory() as db:
        invite = await admins_invite(db)
    username = f"boss-{uuid4().hex[:6]}"
    registered = await http.post(
        "/api/auth/register",
        json={"username": username, "password": PASSWORD, "invite_code": invite},
    )
    assert registered.status_code == 200, registered.text
    async with database.session_factory() as db:
        await db.execute(update(User).where(User.username == username).values(is_admin=True))
        await db.commit()
    return {"Authorization": f"Bearer {registered.json()['access_token']}"}


async def test_without_the_environment_sso_is_off_and_passwords_work(api_database) -> None:
    async with browser("admin") as http:
        admin = await _admin(api_database, http)
        options = (await http.get("/api/auth/sign-in-options")).json()
        assert options == {"password_login": True, "providers": []}
        status = (await http.get("/api/admin/sso", headers=admin)).json()
        assert (status["configured"], status["enabled"], status["client_secret_set"]) == (
            False,
            False,
            False,
        )
        assert status["redirect_uri"] == f"{PUBLIC_ORIGIN}/api/auth/oidc/sso/callback"


async def test_an_account_made_by_sign_on_gets_its_personal_workspace(
    api_database, configured
) -> None:
    idp = configured
    async with browser("admin") as http:
        admin = await _admin(api_database, http)
        status = (await http.get("/api/admin/sso", headers=admin)).json()
        assert (status["enabled"], status["label"], status["registration"]) == (
            True,
            "Authentik",
            True,
        )
    async with browser("newcomer") as http:
        started = await http.get("/api/auth/oidc/sso/start")
        assert started.status_code == 302, started.text
        done = await http.get(
            idp.authorize(started.headers["location"], subject="kaji", preferred_username="Каджі")
        )
        assert done.status_code == 303
        assert done.headers["location"] == f"{PUBLIC_ORIGIN}/"
        refreshed = await http.post("/api/auth/refresh")
        assert refreshed.status_code == 200, refreshed.text
        me = await http.get(
            "/api/auth/me", headers={"Authorization": f"Bearer {refreshed.json()['access_token']}"}
        )
        assert me.json()["username"] == "kadzhi"
    async with api_database.session_factory() as db:
        user = (await db.execute(select(User).where(User.username == "kadzhi"))).scalar_one()
        assert user.password_hash == ""
        assert (
            await db.execute(select(OidcIdentity.subject).where(OidcIdentity.user_id == user.id))
        ).scalar_one() == "kaji"
        personal = (
            (await db.execute(select(Workspace).where(Workspace.personal_owner_user_id == user.id)))
            .scalars()
            .all()
        )
        assert len(personal) == 1
