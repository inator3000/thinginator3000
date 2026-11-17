"""The built-in Thing fields as top-level keys, as ``maker:`` and ``price:``
are: ``qty:``/``quantity:``, ``added:``, ``link:``, ``currency:``,
``notes:`` and ``asset:``, each one key with its section name where it has
one, and ``sort:asset``.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

import pytest
from sqlalchemy import text, update

from db.models import Thing
from tests.test_things_query_api import _invalid, _names
from tests.test_things_table import _walk
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _order(alice, q: str) -> list[str]:
    return [item["name"] for item in await _walk(alice, 1, q=q)]


async def test_qty_is_the_quantity_as_a_number(api_database) -> None:
    alice = await member(api_database, "keys-qty")
    await alice.thing("Screws", quantity=40)
    await alice.thing("Cable", quantity=3)
    await alice.thing("Lamp")

    for query in ["qty>1", "quantity>1", "qty:>1", "details.quantity>1"]:
        assert await _names(alice, query) == ["Cable", "Screws"], query
    assert await _names(alice, "qty:2..10") == ["Cable"]
    assert await _names(alice, "qty=1") == ["Lamp"]
    assert await _names(alice, "qty!=1") == ["Cable", "Screws"]
    # ``qty``, ``quantity`` and ``details.quantity`` are one key.
    assert await _names(alice, "qty>1 quantity:any") == ["Cable", "Lamp", "Screws"]
    assert await _names(alice, "details.quantity=1 qty:any") == ["Cable", "Lamp", "Screws"]
    assert await _order(alice, "sort:qty:desc") == ["Screws", "Cable", "Lamp"]
    message, at = await _invalid(alice, "qty:many")
    assert "number" in message and at == "many"
    message, _ = await _invalid(alice, "!qty")
    assert "every Thing has one" in message


async def test_added_is_the_day_it_was_added(api_database) -> None:
    alice = await member(api_database, "keys-added")
    dates = {
        "Old": datetime(2025, 12, 31, 23, 30, tzinfo=UTC),
        "October": datetime(2026, 10, 1, 0, 0, tzinfo=UTC),
        "November": datetime(2026, 11, 14, 12, 0, tzinfo=UTC),
    }
    for name, when in dates.items():
        made = await alice.thing(name)
        async with api_database.session_factory() as db:
            await db.execute(
                update(Thing).where(Thing.id == UUID(made["id"])).values(created_at=when)
            )
            await db.commit()
    if api_database.engine.dialect.name == "postgresql":
        # A day is a UTC day whatever the server's own time zone (here UTC+14).
        async with api_database.engine.connect() as connection:
            name = await connection.scalar(text("SELECT current_database()"))
            await connection.execute(
                text(f"ALTER DATABASE \"{name}\" SET timezone TO 'Pacific/Kiritimati'")
            )
            await connection.commit()
        await api_database.dispose()

    assert await _names(alice, "added:2026") == ["November", "October"]
    assert await _names(alice, "added:2026-11") == ["November"]
    assert await _names(alice, "added=2026-10-01") == ["October"]
    assert await _names(alice, "added:>2026-10-01") == ["November"]
    assert await _names(alice, "added>=2026-10-01") == ["November", "October"]
    assert await _names(alice, "added<2026") == ["Old"]
    assert await _names(alice, "added:2025-12-31..2026-10-01") == ["October", "Old"]
    assert await _names(alice, "-added:2026-10") == ["November", "Old"]
    assert await _names(alice, "added:2026 added:any") == ["November", "October", "Old"]
    message, at = await _invalid(alice, "added:yesterday")
    assert "date" in message and at == "yesterday"


async def test_link_and_notes_are_text(api_database) -> None:
    alice = await member(api_database, "keys-text")
    await alice.thing(
        "Cable", link="https://www.aliexpress.com/item/1.html", notes="Spare for the rack"
    )
    await alice.thing("Lamp", link="https://www.ikea.com/lamp", notes="Living room")
    await alice.thing("Rack")

    for query in ["link:aliexpress", "purchase.link:AliExpress", 'link:"aliexpress.com"']:
        assert await _names(alice, query) == ["Cable"], query
    assert await _names(alice, "link:*") == ["Cable", "Lamp"]
    for query in ["!link:*", "!link", "!purchase.link"]:
        assert await _names(alice, query) == ["Rack"], query
    assert await _names(alice, "purchase.link:ikea link:any") == ["Cable", "Lamp", "Rack"]

    assert await _names(alice, "notes:rack") == ["Cable"]
    assert await _names(alice, 'notes="Living room"') == ["Lamp"]
    assert await _names(alice, "notes:*") == ["Cable", "Lamp"]
    assert await _names(alice, "!notes") == ["Rack"]
    assert await _names(alice, "-notes:spare") == ["Lamp", "Rack"]


async def test_currency_is_a_whole_code(api_database) -> None:
    alice = await member(api_database, "keys-currency")
    await alice.thing("Radio", price="40", currency="EUR")
    await alice.thing("Phone", price="300", currency="USD")
    await alice.thing("Rock")

    for query in ["currency:eur", "currency=EUR", "purchase.currency:eur"]:
        assert await _names(alice, query) == ["Radio"], query
    # A code is compared whole: ``eu`` is no part of it.
    message, at = await _invalid(alice, "currency:eu")
    assert message == "Unknown currency" and at == "eu"
    assert await _names(alice, "currency!=eur") == ["Phone"]
    assert await _names(alice, "!currency") == ["Rock"]
    assert await _names(alice, "purchase.currency:usd currency:any") == ["Phone", "Radio", "Rock"]


async def test_asset_is_the_asset_id_whole(api_database) -> None:
    alice = await member(api_database, "keys-asset")
    first = await alice.thing("Drill")
    second = await alice.thing("Saw")
    await alice.thing("Hammer")
    async with api_database.session_factory() as db:
        for made, asset_id in ((first, 123), (second, 7)):
            await db.execute(
                update(Thing).where(Thing.id == UUID(made["id"])).values(asset_id=asset_id)
            )
        await db.execute(update(Thing).where(Thing.name == "Hammer").values(asset_id=None))
        await db.commit()

    for query in ["asset:000-123", "asset=000123", "asset:123", 'asset:"000-123"']:
        assert await _names(alice, query) == ["Drill"], query
    # Whole: 12 is not 123.
    assert await _names(alice, "asset:12") == []
    assert await _names(alice, "asset!=123") == ["Saw"]
    # Without one, a Thing is neither that one nor another.
    assert await _names(alice, "-asset:123") == ["Hammer", "Saw"]
    assert await _names(alice, "-asset!=123") == ["Drill", "Hammer"]
    assert await _names(alice, "asset:*") == ["Drill", "Saw"]
    assert await _names(alice, "!asset") == ["Hammer"]
    assert await _names(alice, "asset:123 asset:any") == ["Drill", "Hammer", "Saw"]
    message, at = await _invalid(alice, "asset:drill")
    assert "asset id" in message and at == "drill"
    message, _ = await _invalid(alice, "asset>5")
    assert "compared with" in message

    # Missing last both ways.
    assert await _order(alice, "sort:asset") == ["Saw", "Drill", "Hammer"]
    assert await _order(alice, "sort:asset:desc") == ["Drill", "Saw", "Hammer"]
