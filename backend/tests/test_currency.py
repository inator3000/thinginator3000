"""Currencies: a workspace's default, a Thing's own, and totals per currency.

No exchange rates exist in the app: a price keeps the currency it was
recorded in, and prices in different currencies are never added together.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the migration runs on PostgreSQL only.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import make_url, text, update
from sqlalchemy.ext.asyncio import create_async_engine

from db.models import Thing, WorkspaceMembership
from tests.app_http import app_request
from tests.test_things_query_api import _invalid, _names
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]


async def test_a_new_workspace_prices_in_euro_until_its_owner_picks_another(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "EUR"

    changed = await alice.ok("PUT", "/api/settings", {"default_currency": " uah "})
    assert changed["default_currency"] == "UAH"
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "UAH"

    for wrong in ("EURO", "E1R", "", None):
        status, body, _ = await alice.call("PUT", "/api/settings", {"default_currency": wrong})
        assert status == 422, (wrong, body)
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "UAH"


async def test_a_price_without_a_currency_takes_the_workspace_default(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})

    kettle = await alice.thing("Kettle", price="1200")
    assert kettle["currency"] == "UAH"
    # A Thing priced later, by a patch naming the price only.
    lamp = await alice.thing("Lamp")
    assert lamp["price"] is None and lamp["currency"] is None
    lamp = await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"price": "15.50"})
    assert lamp["currency"] == "UAH"


async def test_a_currency_given_is_kept_and_a_new_default_converts_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera", price="399.99", currency="usd")
    assert camera["currency"] == "USD"
    drill = await alice.thing("Drill", price="129.50")
    assert drill["currency"] == "EUR"

    await alice.ok("PUT", "/api/settings", {"default_currency": "PLN"})
    camera = await alice.ok("GET", f"/api/things/{camera['id']}")
    drill = await alice.ok("GET", f"/api/things/{drill['id']}")
    assert (camera["price"], camera["currency"]) == ("399.99", "USD")
    assert (drill["price"], drill["currency"]) == ("129.50", "EUR")
    # Changing the price of a Thing keeps the currency it has.
    drill = await alice.ok("PATCH", f"/api/things/{drill['id']}", {"price": "99"})
    assert drill["currency"] == "EUR"


def _refused_on(body: dict, field: str) -> bool:
    """Whether a 422's errors name ``field`` as the one that is wrong."""

    return any(error["loc"][-1] == field for error in body["detail"])


async def test_only_an_iso_4217_code_is_a_currency_wherever_one_is_given(api_database) -> None:
    alice = await member(api_database, "alice")
    workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    lamp = await alice.thing("Lamp", price="10", currency="EUR")
    maintenance = f"/api/things/{lamp['id']}/maintenance"
    entry = {"title": "Bulb", "cost": "3", "done_on": "2026-01-05"}
    givers = [
        ("POST", "/api/things", "currency", {"name": "Kettle", "price": "5"}),
        ("PATCH", f"/api/things/{lamp['id']}", "currency", {}),
        ("PUT", "/api/settings", "default_currency", {}),
        ("PATCH", f"/api/workspaces/{workspace}", "default_currency", {}),
        ("POST", maintenance, "currency", entry),
    ]
    for method, path, field, rest in givers:
        for code in ("ERU", "xyz", "ZZZ"):
            status, body, _ = await alice.call(method, path, {**rest, field: code})
            assert status == 422 and _refused_on(body, field), (path, code, body)
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["currency"] == "EUR"
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "EUR"
    assert (await alice.ok("GET", maintenance))["items"] == []

    # Any case in, upper case out; a withdrawn code (the kuna) is still one.
    for method, path, field, rest in givers:
        await alice.ok(method, path, {**rest, field: "hrk"})
    assert (await alice.ok("GET", f"/api/things/{lamp['id']}"))["currency"] == "HRK"
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "HRK"


async def test_a_thing_saved_in_no_iso_currency_keeps_it_until_its_price_is_edited(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    radio = await alice.thing("Radio", price="40", currency="EUR")
    # A code saved before only ISO 4217 codes were taken.
    async with api_database.session_factory() as db:
        await db.execute(update(Thing).where(Thing.id == UUID(radio["id"])).values(currency="ZZZ"))
        await db.commit()

    radio = await alice.ok("PATCH", f"/api/things/{radio['id']}", {"name": "Old radio"})
    assert (radio["name"], radio["price"], radio["currency"]) == ("Old radio", "40.00", "ZZZ")
    # Its workspace can still search by it; another one, with no such Thing, cannot.
    for q in ("price>10zzz", "price:1..50ZZZ", "purchase.currency:zzz"):
        assert await _names(alice, q) == ["Old radio"], q
    bob = await member(api_database, "bob")
    assert await _invalid(bob, "price>10zzz") == ("Unknown currency", "zzz")

    status, body, _ = await alice.call(
        "PATCH", f"/api/things/{radio['id']}", {"price": "35", "currency": "ZZZ"}
    )
    assert status == 422 and _refused_on(body, "currency"), body
    # Said as it is, for the form to show.
    assert body["detail"][0]["msg"] == "Unknown currency ZZZ: use an ISO 4217 code such as EUR"
    radio = await alice.ok(
        "PATCH", f"/api/things/{radio['id']}", {"price": "35", "currency": "uah"}
    )
    assert (radio["price"], radio["currency"]) == ("35.00", "UAH")
    # Once no Thing is priced in it, it is unknown here too.
    assert await _invalid(alice, "purchase.currency:zzz") == ("Unknown currency", "zzz")


async def test_each_workspace_has_its_own_default(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})

    assert (await bob.ok("GET", "/api/settings"))["default_currency"] == "EUR"
    assert (await bob.thing("Bike", price="500"))["currency"] == "EUR"

    # Bob cannot read or change Alice's workspace's settings.
    alice_workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    headers = {"authorization": f"Bearer {bob.token}", "x-workspace-id": alice_workspace}
    for method, payload in (("GET", None), ("PUT", {"default_currency": "USD"})):
        status, _body, _ = await app_request(
            method, "/api/settings", payload=payload, headers=headers, client_host=bob.host
        )
        assert status in (403, 404), (method, status)
    assert (await alice.ok("GET", "/api/settings"))["default_currency"] == "UAH"


async def test_members_read_the_default_and_only_owners_change_it(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    alice_workspace = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    me = await bob.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(
                workspace_id=UUID(alice_workspace), user_id=UUID(me["id"]), role="editor"
            )
        )
        await db.commit()
    headers = {"authorization": f"Bearer {bob.token}", "x-workspace-id": alice_workspace}

    status, body, _ = await app_request(
        "GET", "/api/settings", headers=headers, client_host=bob.host
    )
    assert (status, body["default_currency"]) == (200, "EUR")
    status, body, _ = await app_request(
        "PUT",
        "/api/settings",
        payload={"default_currency": "USD"},
        headers=headers,
        client_host=bob.host,
    )
    assert status == 403, body
    # An editor's new Things still take the workspace's default.
    status, body, _ = await app_request(
        "POST",
        "/api/things",
        payload={"name": "Tent", "price": "80"},
        headers=headers,
        client_host=bob.host,
    )
    assert status == 201 and body["currency"] == "EUR", body


async def test_the_dashboard_totals_each_currency_apart(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.ok("PUT", "/api/settings", {"default_currency": "UAH"})
    await alice.thing("Server", price="120000")
    await alice.thing("Phone", price="25000.50")
    await alice.thing("Monitor", price="399.99", currency="EUR")
    await alice.thing("Drill", price="1449.01", currency="EUR")
    await alice.thing("Camera", price="320", currency="USD")
    await alice.thing("Unpriced")
    # Not owned: neither a wish nor what is gone counts.
    await alice.thing("Lens", price="900", currency="USD", status="wanted")
    await alice.thing("Old phone", price="5000", status="gone")
    await bob.thing("Bike", price="777", currency="USD")

    dashboard = await alice.ok("GET", "/api/dashboard")
    assert [
        (row["currency"], row["total"], row["things"]) for row in dashboard["paid_by_currency"]
    ] == [("UAH", "145000.50", 2), ("EUR", "1849.00", 2), ("USD", "320.00", 1)]

    empty = await member(api_database, "carol")
    assert (await empty.ok("GET", "/api/dashboard"))["paid_by_currency"] == []


def _alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


async def test_migration_keeps_existing_workspaces_on_euro(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0006_imports")
    workspace_id = uuid4()
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace_id},
            )
        _alembic(database_url, "head")
        async with engine.begin() as connection:
            currency = (
                await connection.execute(
                    text("SELECT default_currency FROM workspaces WHERE id = :id"),
                    {"id": workspace_id},
                )
            ).scalar_one()
            assert currency == "EUR"
        with pytest.raises(Exception, match="ck_workspaces_default_currency"):
            async with engine.begin() as connection:
                await connection.execute(
                    text("UPDATE workspaces SET default_currency = 'eur' WHERE id = :id"),
                    {"id": workspace_id},
                )
    finally:
        await engine.dispose()


async def test_migration_gives_a_priced_thing_a_currency_and_the_database_keeps_the_money_rules(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0010_single_line_values")
    workspace_id = uuid4()
    thing_id = uuid4()
    engine = create_async_engine(database_url)
    insert_thing = text(
        "INSERT INTO things (id, workspace_id, name, name_key, is_place, status, quantity,"
        " details_shown, purchase_shown, price, currency, created_at, updated_at)"
        " VALUES (:id, :workspace, 'Drill', 'drill', false, 'owned', 1, true, true,"
        " :price, :currency, now(), now())"
    )
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace_id},
            )
            # Written around the API: a price with no currency.
            await connection.execute(
                insert_thing,
                {"id": thing_id, "workspace": workspace_id, "price": "120.00", "currency": None},
            )
        _alembic(database_url, "head")
        async with engine.begin() as connection:
            currency = (
                await connection.execute(
                    text("SELECT currency FROM things WHERE id = :id"), {"id": thing_id}
                )
            ).scalar_one()
            assert currency == "UAH"
        for price, currency, rule in (
            ("-1.00", "EUR", "ck_things_price"),
            ("5.00", "eur", "ck_things_currency"),
            ("5.00", None, "ck_things_priced_currency"),
        ):
            with pytest.raises(Exception, match=rule):
                async with engine.begin() as connection:
                    await connection.execute(
                        insert_thing,
                        {
                            "id": uuid4(),
                            "workspace": workspace_id,
                            "price": price,
                            "currency": currency,
                        },
                    )
        with pytest.raises(Exception, match="ck_thing_imports_currency"):
            async with engine.begin() as connection:
                await connection.execute(
                    text(
                        "INSERT INTO thing_imports"
                        " (id, workspace_id, file_name, size_bytes, preview, result, currency)"
                        " VALUES (:id, :workspace, 'export.zip', 1, '{}', '{}', 'eur')"
                    ),
                    {"id": uuid4(), "workspace": workspace_id},
                )
    finally:
        await engine.dispose()
