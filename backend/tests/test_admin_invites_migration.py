"""0019: an install that already has accounts and invites moves to the admin
panel and hashed invites without anyone noticing, except that its oldest
account is now the admin.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``),
then the app's routes on the migrated database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import pytest
import sqlalchemy as sa
from inator_backend_kit import create_async_session_bundle, hash_password
from sqlalchemy import make_url

from tests.app_http import app_request

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]
PASSWORD = "migration-test-password"


def _alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
        text=True,
    )


@asynccontextmanager
async def _app_on(database_url: str) -> AsyncIterator[None]:
    from app.main import app
    from app.transport.dependencies import get_db

    bundle = create_async_session_bundle(database_url)

    async def _db():
        async with bundle.session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = _db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
        await bundle.dispose()


async def _install_before_admin(
    postgres_database: str, *, admin: str | None = None
) -> tuple[str, dict]:
    """Two accounts made a year apart (none an admin unless ``admin`` names
    one), an unused invite of the old 6-character shape and a redeemed one."""

    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0018_warranty_windows")
    ids = {"first": uuid4(), "later": uuid4()}
    bundle = create_async_session_bundle(database_url)
    password_hash = hash_password(PASSWORD)
    async with bundle.engine.begin() as connection:
        for name, created in (
            ("first", datetime(2025, 1, 1, tzinfo=UTC)),
            ("later", datetime(2026, 1, 1, tzinfo=UTC)),
        ):
            await connection.execute(
                sa.text(
                    "INSERT INTO users (id, username, password_hash, locale, is_admin, created_at)"
                    " VALUES (:id, :name, :hash, 'en-US', :admin, :created)"
                ),
                {
                    "id": ids[name],
                    "name": name,
                    "hash": password_hash,
                    "admin": name == admin,
                    "created": created,
                },
            )
        await connection.execute(
            sa.text(
                "INSERT INTO invite_codes (id, code, created_by_user_id)"
                " VALUES (:id, 'WI-ABCD-EF', :by)"
            ),
            {"id": uuid4(), "by": ids["first"]},
        )
        await connection.execute(
            sa.text(
                "INSERT INTO invite_codes (id, code, created_by_user_id, used_by_user_id, used_at)"
                " VALUES (:id, 'WI-GHJK-LM', :by, :used_by, now())"
            ),
            {"id": uuid4(), "by": ids["first"], "used_by": ids["later"]},
        )
    await bundle.dispose()
    _alembic(database_url, "head")
    return database_url, ids


async def _sign_in(username: str) -> str:
    status, body, _ = await app_request(
        "POST",
        "/api/auth/login",
        payload={"username": username, "password": PASSWORD},
        client_host=username,
    )
    assert status == 200, body
    return body["access_token"]


async def test_the_oldest_account_becomes_the_admin_and_everyone_keeps_signing_in(
    postgres_database: str,
) -> None:
    database_url, _ids = await _install_before_admin(postgres_database)
    async with _app_on(database_url):
        first, later = await _sign_in("first"), await _sign_in("later")
        status, users, _ = await app_request(
            "GET", "/api/admin/users", headers={"Authorization": f"Bearer {first}"}
        )
        assert status == 200, users
        assert {user["username"]: user["is_admin"] for user in users} == {
            "first": True,
            "later": False,
        }
        assert not any(user["disabled"] for user in users)
        status, refused, _ = await app_request(
            "GET", "/api/admin/users", headers={"Authorization": f"Bearer {later}"}
        )
        assert status == 403, refused

        # Accounts exist: registration is by invite, no bootstrap code asked.
        status, registration, _ = await app_request("GET", "/api/auth/registration")
        assert (status, registration) == (200, {"mode": "invite", "invite_code_prefix": "THING"})


async def test_an_instance_with_an_admin_keeps_its_roles(postgres_database: str) -> None:
    database_url, _ids = await _install_before_admin(postgres_database, admin="later")
    async with _app_on(database_url):
        later = await _sign_in("later")
        status, users, _ = await app_request(
            "GET", "/api/admin/users", headers={"Authorization": f"Bearer {later}"}
        )
        assert status == 200, users
        assert {user["username"]: user["is_admin"] for user in users} == {
            "first": False,
            "later": True,
        }


async def test_an_invite_handed_out_before_still_redeems_and_no_code_is_left_readable(
    postgres_database: str,
) -> None:
    database_url, _ids = await _install_before_admin(postgres_database)
    bundle = create_async_session_bundle(database_url)
    async with bundle.engine.connect() as connection:
        stored = (
            await connection.execute(sa.text("SELECT code, code_hint FROM invite_codes"))
        ).all()
    await bundle.dispose()
    assert all(len(code) == 64 and "WI-" not in code for code, _hint in stored), stored
    assert len(stored) == 2 and all(hint for _code, hint in stored), stored

    async with _app_on(database_url):
        status, body, _ = await app_request(
            "POST",
            "/api/auth/register",
            # Typed in lower case, as people do.
            payload={"username": "newcomer", "password": PASSWORD, "invite_code": "wi-abcd-ef"},
            client_host="newcomer",
        )
        assert status == 200, body
        status, body, _ = await app_request(
            "POST",
            "/api/auth/register",
            payload={"username": "second-try", "password": PASSWORD, "invite_code": "WI-GHJK-LM"},
            client_host="second-try",
        )
        assert status == 400, body
