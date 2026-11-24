"""0037: every ntfy token stored in clear before it is a keyring envelope
after it, readable as the same token; an account without a token keeps none;
running the conversion a second time changes nothing; the downgrade gives the
release before its plaintext back, and upgrading again encrypts it once more.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

import os
import subprocess
import sys
from uuid import uuid4

import pytest
import sqlalchemy as sa
from inator_backend_kit.secret_storage import read_keyring
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.secret_storage import ENVELOPE_PREFIX, STORAGE_FORMAT, get_keyring
from tests.test_maintenance_digest_migration import BACKEND, _alembic

pytestmark = pytest.mark.asyncio

REVISION = "0037_encrypted_ntfy_tokens"
BEFORE = "0036_notifications"
PURPOSE = "notification_settings.ntfy_token"


async def _tokens(connection) -> dict:
    rows = await connection.execute(
        sa.text("SELECT user_id, ntfy_token FROM notification_settings")
    )
    return {row[0]: row[1] for row in rows}


async def test_stored_tokens_are_encrypted_in_place_and_decrypted_by_the_downgrade(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "upgrade", BEFORE)
    engine = create_async_engine(database_url)
    with_token, without_token = uuid4(), uuid4()
    # A token that looks like an envelope is still a token stored in clear.
    tricky = uuid4()
    plaintext = {
        with_token: "tk_alice_0123456789",
        without_token: None,
        tricky: f"{ENVELOPE_PREFIX}not-really",
    }
    try:
        async with engine.begin() as connection:
            for user, token in plaintext.items():
                await connection.execute(
                    sa.text(
                        "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                        " VALUES (:id, :name, 'x', 'en', false)"
                    ),
                    {"id": user, "name": f"user-{user.hex[:8]}"},
                )
                await connection.execute(
                    sa.text(
                        "INSERT INTO notification_settings (user_id, ntfy_url, ntfy_token)"
                        " VALUES (:id, 'https://ntfy.sh/things', :token)"
                    ),
                    {"id": user, "token": token},
                )

        _alembic(database_url, "upgrade", REVISION)

        keyring = get_keyring()
        async with engine.begin() as connection:
            stored = await _tokens(connection)
        assert stored[without_token] is None
        for user in (with_token, tricky):
            assert stored[user].startswith(ENVELOPE_PREFIX)
            assert stored[user] != plaintext[user]
            assert keyring.decrypt(stored[user], PURPOSE) == plaintext[user]

        # Run twice: a stamp reset after the conversion committed runs it
        # again over envelopes, which it must not encrypt a second time.
        _alembic(database_url, "stamp", BEFORE)
        _alembic(database_url, "upgrade", REVISION)
        async with engine.begin() as connection:
            assert await _tokens(connection) == stored

        _alembic(database_url, "downgrade", BEFORE)

        async with engine.begin() as connection:
            assert await _tokens(connection) == plaintext

        _alembic(database_url, "upgrade", REVISION)

        async with engine.begin() as connection:
            again = await _tokens(connection)
        assert again[without_token] is None
        for user in (with_token, tricky):
            assert keyring.decrypt(again[user], PURPOSE) == plaintext[user]
    finally:
        await engine.dispose()


def _entrypoint(database_url: str, keyring: str, *flags: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "scripts.entrypoint", *flags],
        cwd=BACKEND,
        env={
            **os.environ,
            "DATABASE_URL": database_url,
            "DATA_ENCRYPTION_KEYRING_FILE": keyring,
            "AUTO_MIGRATE": "0",
            "MIGRATION_CONNECT_ATTEMPTS": "1",
        },
        capture_output=True,
        text=True,
        check=False,
    )


async def test_a_deploy_creates_the_keyring_for_a_plaintext_database_and_then_needs_it(
    postgres_database: str, tmp_path
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "upgrade", BEFORE)
    engine = create_async_engine(database_url)
    user = uuid4()
    keyring = tmp_path / "data-secrets" / "keyring.json"
    keyring.parent.mkdir(mode=0o700)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                    " VALUES (:id, 'alice', 'x', 'en', false)"
                ),
                {"id": user},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO notification_settings (user_id, ntfy_url, ntfy_token)"
                    " VALUES (:id, 'https://ntfy.sh/things', 'tk_alice')"
                ),
                {"id": user},
            )

        # The deploy's order: read-only preflight, then the migration.
        preflight = _entrypoint(database_url, str(keyring), "--migration-preflight")
        assert preflight.returncode == 0, preflight.stderr
        assert keyring.is_file()
        migrated = _entrypoint(database_url, str(keyring), "--migrate-only")
        assert migrated.returncode == 0, migrated.stderr

        async with engine.begin() as connection:
            [stored] = (await _tokens(connection)).values()
        assert read_keyring(keyring, STORAGE_FORMAT).decrypt(stored, PURPOSE) == "tk_alice"

        # Lost keyring: the next start refuses instead of making a new key.
        lost = tmp_path / "elsewhere" / "keyring.json"
        lost.parent.mkdir(mode=0o700)
        refused = _entrypoint(database_url, str(lost), "--migration-preflight")
        assert refused.returncode != 0
        assert "restore the original keyring" in refused.stderr
        assert not lost.exists()
        assert "tk_alice" not in refused.stderr + refused.stdout
    finally:
        await engine.dispose()
