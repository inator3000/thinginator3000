"""0034: single sign-on. Only a table is added: an existing account keeps
every column and value; one provider account links to one user; the
identities go with their user; the downgrade takes the table away and keeps
the accounts.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``):
they run nowhere else (the SQLite tests build their schema from the models).
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0033_dashboard_card_icons"
ISSUER = "https://auth.example.org/application/o/thing/"
IDENTITY = (
    "INSERT INTO oidc_identities (id, user_id, provider, issuer, subject)"
    " VALUES (:id, :user, 'authentik', :issuer, :subject)"
)


USERS_COLUMNS = (
    "SELECT column_name FROM information_schema.columns"
    " WHERE table_name = 'users' ORDER BY column_name"
)


async def test_accounts_keep_their_password_and_gain_linkable_identities(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    misaka, asuka = uuid4(), uuid4()
    try:
        async with engine.begin() as connection:
            for user, name in ((misaka, "misaka"), (asuka, "asuka")):
                await connection.execute(
                    sa.text(
                        "INSERT INTO users (id, username, password_hash, locale, is_admin)"
                        " VALUES (:id, :name, 'hash', 'en', false)"
                    ),
                    {"id": user, "name": name},
                )
            columns_before = (await connection.execute(sa.text(USERS_COLUMNS))).all()

        _alembic(migrated_url, "head")
        async with engine.begin() as connection:
            assert (await connection.execute(sa.text(USERS_COLUMNS))).all() == columns_before
            kept = await connection.execute(
                sa.text("SELECT username, password_hash FROM users ORDER BY username")
            )
            assert kept.all() == [("asuka", "hash"), ("misaka", "hash")]
            await connection.execute(
                sa.text(IDENTITY),
                {"id": uuid4(), "user": misaka, "issuer": ISSUER, "subject": "m"},
            )
        # One provider account belongs to one user...
        with pytest.raises(IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text(IDENTITY),
                    {"id": uuid4(), "user": asuka, "issuer": ISSUER, "subject": "m"},
                )
        # ...and a user links one account per provider.
        with pytest.raises(IntegrityError):
            async with engine.begin() as connection:
                await connection.execute(
                    sa.text(IDENTITY),
                    {"id": uuid4(), "user": misaka, "issuer": ISSUER, "subject": "other"},
                )
        async with engine.begin() as connection:
            await connection.execute(sa.text("DELETE FROM users WHERE id = :id"), {"id": misaka})
            left = await connection.execute(sa.text("SELECT count(*) FROM oidc_identities"))
            assert left.scalar_one() == 0

        _downgrade(migrated_url, BEFORE)
        async with engine.begin() as connection:
            assert (await connection.execute(sa.text("SELECT username FROM users"))).all() == [
                ("asuka",)
            ]
            gone = await connection.execute(
                sa.text(
                    "SELECT count(*) FROM information_schema.tables"
                    " WHERE table_name = 'oidc_identities'"
                )
            )
            assert gone.scalar_one() == 0
    finally:
        await engine.dispose()
