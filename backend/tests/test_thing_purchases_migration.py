"""0063: each Thing with a purchase recorded gets it as its one purchase row,
priced for all of its quantity; a Thing with none (a currency alone is none)
gets no row; the Thing keeps its own columns; down and up again makes the
same rows, the downgrade leaving the Things' latest purchase where it was.

Runs the real migrations on PostgreSQL (with ``INATOR_TEST_POSTGRES_URL``).
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_dashboard_cards_migration import _downgrade
from tests.test_maintenance_records_migration import _alembic

pytestmark = pytest.mark.asyncio

BEFORE = "0062_counted_classes"
THING = (
    "INSERT INTO things (id, workspace_id, name, name_key, quantity, purchased_at, price,"
    " currency, vendor, link, created_at, updated_at)"
    " VALUES (:id, :workspace, :name, :name, :quantity, :purchased_at, :price, :currency,"
    " :vendor, :link, now(), now())"
)
PURCHASES = (
    "SELECT thing_id, purchased_at, vendor, link, quantity, total, currency, shown"
    " FROM thing_purchases ORDER BY vendor"
)


async def test_each_recorded_purchase_becomes_the_things_one_purchase(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, BEFORE)
    engine = create_async_engine(migrated_url)
    workspace = uuid4()
    batteries, lamp, bare, currency_only, hoard = uuid4(), uuid4(), uuid4(), uuid4(), uuid4()
    empty = {
        "purchased_at": None,
        "price": None,
        "currency": None,
        "vendor": None,
        "link": None,
    }
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'EUR')"
                ),
                {"id": workspace},
            )
            for thing_id, name, quantity, fields in (
                (
                    batteries,
                    "batteries",
                    4,
                    {
                        "purchased_at": date(2026, 10, 1),
                        "price": Decimal("2.50"),
                        "currency": "EUR",
                        "vendor": "Bauhaus",
                    },
                ),
                (lamp, "lamp", 1, {"link": "https://shop.example/lamp", "vendor": "IKEA"}),
                (bare, "bare", 3, {}),
                (currency_only, "currency only", 1, {"currency": "UAH"}),
                # Its price times its quantity is past what a total holds.
                (
                    hoard,
                    "hoard",
                    2_000_000,
                    {"price": Decimal("999999999999.99"), "currency": "EUR", "vendor": "Wholesale"},
                ),
            ):
                await connection.execute(
                    sa.text(THING),
                    {
                        "id": thing_id,
                        "workspace": workspace,
                        "name": name,
                        "quantity": quantity,
                        **empty,
                        **fields,
                    },
                )

        _alembic(migrated_url, "head")
        async with engine.connect() as connection:
            rows = (await connection.execute(sa.text(PURCHASES))).all()
            assert [tuple(row) for row in rows] == [
                (batteries, date(2026, 10, 1), "Bauhaus", None, 4, Decimal("10.00"), "EUR", True),
                (lamp, None, "IKEA", "https://shop.example/lamp", 1, None, None, True),
                (hoard, None, "Wholesale", None, 2_000_000, None, "EUR", True),
            ]
            kept = await connection.execute(
                sa.text("SELECT price, vendor FROM things WHERE id = :id"), {"id": batteries}
            )
            assert tuple(kept.one()) == (Decimal("2.50"), "Bauhaus")

        # Down and up again: the Things' own columns bring the same rows back.
        _downgrade(migrated_url, BEFORE)
        async with engine.connect() as connection:
            kept = await connection.execute(
                sa.text("SELECT price, vendor FROM things WHERE id = :id"), {"id": batteries}
            )
            assert tuple(kept.one()) == (Decimal("2.50"), "Bauhaus")
        _alembic(migrated_url, "head")
        async with engine.connect() as connection:
            assert len((await connection.execute(sa.text(PURCHASES))).all()) == 3
    finally:
        await engine.dispose()
