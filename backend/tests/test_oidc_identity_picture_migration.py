"""0054: the provider's picture on a single sign-on identity. A linked
identity keeps signing in and has no picture yet; one can hold the longest
picture URL taken and a digest; the downgrade drops both and keeps every
identity linked.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0053_import_choices"
USER = (
    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
    " VALUES (:id, :name, '!', 'en-US', false)"
)
IDENTITY = (
    "INSERT INTO oidc_identities (id, user_id, provider, issuer, subject)"
    " VALUES (:id, :user, 'sso', 'https://auth.example.org/application/o/thing/', :subject)"
)


async def test_a_linked_identity_stays_and_can_hold_its_picture(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    alice, bob, old, new = uuid4(), uuid4(), uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(USER), {"id": alice, "name": "alice"})
            await connection.execute(sa.text(USER), {"id": bob, "name": "bob"})
            await connection.execute(sa.text(IDENTITY), {"id": old, "user": alice, "subject": "a"})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            before = await connection.execute(
                sa.text("SELECT picture_url, picture_sha256 FROM oidc_identities WHERE id = :id"),
                {"id": old},
            )
            assert before.one() == (None, None)
            await connection.execute(sa.text(IDENTITY), {"id": new, "user": bob, "subject": "b"})
            picture = "https://auth.example.org/media/" + "p" * (2048 - 31)
            await connection.execute(
                sa.text(
                    "UPDATE oidc_identities SET picture_url = :url, picture_sha256 = :digest"
                    " WHERE id = :id"
                ),
                {"id": new, "url": picture, "digest": "f" * 64},
            )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            kept = await connection.execute(sa.text("SELECT count(*) FROM oidc_identities"))
            assert kept.scalar_one() == 2
            columns = await connection.execute(
                sa.text(
                    "SELECT column_name FROM information_schema.columns"
                    " WHERE table_name = 'oidc_identities'"
                    " AND column_name IN ('picture_url', 'picture_sha256')"
                )
            )
            assert columns.all() == []
    finally:
        await engine.dispose()
