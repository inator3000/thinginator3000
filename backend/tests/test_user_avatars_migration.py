"""0035: account avatars. Existing accounts keep everything and have no
picture; an account holds at most one, of at most 256 KiB, that goes with the
account; the downgrade takes the pictures away and keeps the accounts.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0034_oidc_identities"
USER = (
    "INSERT INTO users (id, username, password_hash, locale, is_admin)"
    " VALUES (:id, :name, '!', 'en-US', false)"
)
AVATAR = "INSERT INTO user_avatars (user_id, image, sha256) VALUES (:id, :image, :digest)"


async def test_an_account_holds_one_bounded_picture_that_goes_with_it(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    alice, bob = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            await connection.execute(sa.text(USER), {"id": alice, "name": "alice"})
            await connection.execute(sa.text(USER), {"id": bob, "name": "bob"})

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert (
                await connection.execute(sa.text("SELECT count(*) FROM user_avatars"))
            ).scalar_one() == 0
            await connection.execute(
                sa.text(AVATAR), {"id": alice, "image": b"w" * 262144, "digest": "a" * 64}
            )
            stored = await connection.execute(
                sa.text("SELECT updated_at IS NOT NULL FROM user_avatars WHERE user_id = :id"),
                {"id": alice},
            )
            assert stored.scalar_one() is True
        for refused in (
            {"id": alice, "image": b"w", "digest": "b" * 64},  # a second picture
            {"id": bob, "image": b"w" * 262145, "digest": "c" * 64},  # over 256 KiB
            {"id": bob, "image": b"", "digest": "d" * 64},  # empty
            {"id": uuid4(), "image": b"w", "digest": "e" * 64},  # no such account
        ):
            with pytest.raises(DBAPIError):
                async with engine.begin() as connection:
                    await connection.execute(sa.text(AVATAR), refused)

        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM users WHERE id = :id"), {"id": alice})
            assert (
                await connection.execute(sa.text("SELECT count(*) FROM user_avatars"))
            ).scalar_one() == 0
            await connection.execute(
                sa.text(AVATAR), {"id": bob, "image": b"w", "digest": "f" * 64}
            )

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            names = await connection.execute(sa.text("SELECT username FROM users"))
            assert names.scalars().all() == ["bob"]
            tables = await connection.execute(sa.text("SELECT to_regclass('user_avatars') IS NULL"))
            assert tables.scalar_one() is True
    finally:
        await engine.dispose()
