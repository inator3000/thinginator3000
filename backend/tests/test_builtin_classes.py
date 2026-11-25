"""Details and Purchase & warranty as built-in classes, through the API.

Their values stay columns of the Thing; a Thing shows each block or not.
Removing one clears its values and hides it, adding it back shows it empty,
and a create or patch that writes a value into a hidden one shows it again.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the migration runs on PostgreSQL only.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.homebox_support import entity, homebox_zip, run_queued_import, upload_export
from tests.test_imports_api import storage  # noqa: F401 (fixture)
from tests.things_support import member

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).parents[1]

PURCHASE = {
    "purchased_at": "2024-03-02",
    "price": "1299.00",
    "currency": "USD",
    "vendor": "Rozetka",
    "warranty_until": "2027-03-02",
}
DETAILS = {"manufacturer": "Sony", "model": "ILCE-7M3", "serial_number": "S-1", "quantity": 3}


def _shown(thing: dict) -> tuple[bool, bool]:
    return thing["details_shown"], thing["purchase_shown"]


async def _history(alice, thing_id: str) -> list[dict]:
    return (await alice.ok("GET", f"/api/things/{thing_id}/events"))["items"]


async def test_new_things_show_both_and_new_places_hide_purchase(api_database) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera")
    garage = await alice.thing("Garage", is_place=True)
    # A place bought for a price shows where the price is.
    rack = await alice.thing("Rack", is_place=True, price="300", currency="EUR")
    # A currency alone records nothing.
    shelf = await alice.thing("Shelf", is_place=True, currency="EUR")

    assert _shown(camera) == (True, True)
    assert _shown(garage) == (True, False)
    assert _shown(rack) == (True, True)
    assert _shown(shelf) == (True, False)
    # The flag is stored, not derived from the response.
    assert _shown(await alice.ok("GET", f"/api/things/{garage['id']}")) == (True, False)


async def test_removing_purchase_clears_it_hides_it_and_says_so_in_history(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    room = await alice.thing("Room", is_place=True)
    camera = await alice.thing("Camera", parent_id=room["id"], **PURCHASE, **DETAILS)
    assert (await alice.ok("GET", f"/api/things/{room['id']}"))["contents_value"]["total"]

    removed = await alice.ok("DELETE", f"/api/things/{camera['id']}/builtin/purchase")

    assert removed["purchase_shown"] is False
    assert {key: removed[key] for key in PURCHASE} == dict.fromkeys(PURCHASE)
    # Details stays as it was.
    assert removed["details_shown"] is True
    assert {key: removed[key] for key in DETAILS} == DETAILS
    stored = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert stored["price"] is None and stored["purchase_shown"] is False
    # The cleared price leaves what the room holds is worth, and the camera
    # is not "without price" either: it says it has no purchase.
    room_value = (await alice.ok("GET", f"/api/things/{room['id']}"))["contents_value"]
    assert room_value["total"] == [] and room_value["unpriced"] == 0
    dashboard = await alice.ok("GET", "/api/dashboard")
    assert dashboard["paid_by_currency"] == []

    latest = (await _history(alice, camera["id"]))[0]
    assert latest["event_type"] == "builtin_removed"
    assert latest["payload"]["block"] == "purchase"
    assert latest["payload"]["name"] == "Purchase & warranty"
    # Four values, as the page shows them: the currency goes with the price.
    assert latest["payload"]["dropped_values"] == 4
    assert latest["payload"]["changes"]["price"] == {"from": "1299.00", "to": None}
    assert latest["payload"]["changes"]["warranty_until"] == {"from": "2027-03-02", "to": None}


async def test_removing_details_resets_quantity_to_one(api_database) -> None:
    alice = await member(api_database, "alice")
    cables = await alice.thing("Cables", **DETAILS)

    removed = await alice.ok("DELETE", f"/api/things/{cables['id']}/builtin/details")

    assert removed["details_shown"] is False
    assert removed["quantity"] == 1
    assert [removed[key] for key in ("manufacturer", "model", "serial_number")] == [None] * 3
    payload = (await _history(alice, cables["id"]))[0]["payload"]
    assert payload["dropped_values"] == 4
    assert payload["changes"]["quantity"] == {"from": 3, "to": 1}


async def test_removing_an_empty_block_drops_nothing(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")

    await alice.ok("DELETE", f"/api/things/{lamp['id']}/builtin/purchase")

    payload = (await _history(alice, lamp["id"]))[0]["payload"]
    assert payload["dropped_values"] == 0 and payload["changes"] == {}


async def test_a_hidden_block_cannot_be_removed_again_and_unknown_blocks_are_refused(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)

    status, body, _ = await alice.call("DELETE", f"/api/things/{garage['id']}/builtin/purchase")
    assert status == 404 and body["detail"]["code"] == "thing.builtin_not_shown"
    status, _body, _ = await alice.call("DELETE", f"/api/things/{garage['id']}/builtin/notes")
    assert status == 422


async def test_adding_a_block_back_shows_it_empty_and_twice_changes_nothing(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera", **PURCHASE)
    await alice.ok("DELETE", f"/api/things/{camera['id']}/builtin/purchase")

    back = await alice.ok("POST", f"/api/things/{camera['id']}/builtin/purchase")
    again = await alice.ok("POST", f"/api/things/{camera['id']}/builtin/purchase")

    assert back["purchase_shown"] is True and back["price"] is None
    assert again["purchase_shown"] is True
    events = [item["event_type"] for item in await _history(alice, camera["id"])]
    assert events[:2] == ["builtin_added", "builtin_removed"]
    assert events.count("builtin_added") == 1


async def test_a_patch_that_writes_into_a_hidden_block_shows_it(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage", is_place=True)

    # Nothing written into the hidden block: it stays hidden.
    untouched = await alice.ok(
        "PATCH", f"/api/things/{garage['id']}", {"notes": "cold", "price": None}
    )
    assert untouched["purchase_shown"] is False
    # A currency without a price is no purchase value either.
    currency_only = await alice.ok("PATCH", f"/api/things/{garage['id']}", {"currency": "EUR"})
    assert currency_only["purchase_shown"] is False
    assert (await _history(alice, garage["id"]))[0]["event_type"] == "updated"
    shown = await alice.ok("PATCH", f"/api/things/{garage['id']}", {"vendor": "Builder"})

    assert shown["purchase_shown"] is True and shown["vendor"] == "Builder"
    latest = (await _history(alice, garage["id"]))[0]
    assert latest["event_type"] == "builtin_added"
    assert latest["payload"]["reason"] == "values_set"

    await alice.ok("DELETE", f"/api/things/{garage['id']}/builtin/details")
    # Quantity 1 is Details' empty value; 2 is a value.
    one = await alice.ok("PATCH", f"/api/things/{garage['id']}", {"quantity": 1})
    assert one["details_shown"] is False
    two = await alice.ok("PATCH", f"/api/things/{garage['id']}", {"quantity": 2})
    assert two["details_shown"] is True


async def test_builtin_classes_list_their_fields_and_count_the_things_showing_them(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    await alice.thing("Camera")
    await alice.thing("Garage", is_place=True)
    lamp = await alice.thing("Lamp")
    await alice.ok("DELETE", f"/api/things/{lamp['id']}/builtin/details")
    await bob.thing("Bike")

    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]

    assert [(item["key"], item["name"], item["things_count"]) for item in items] == [
        ("details", "Details", 2),
        ("purchase", "Purchase & warranty", 2),
    ]
    assert [(f["key"], f["type"]) for f in items[1]["fields"]] == [
        ("purchased_at", "date"),
        ("warranty_until", "date"),
        ("vendor", "text"),
        ("link", "url"),
        ("price", "money"),
    ]
    assert [f["name"] for f in items[0]["fields"]] == [
        "Quantity",
        "Manufacturer",
        "Model",
        "Serial number",
    ]
    # The user-made class list stays as it was.
    assert (await alice.ok("GET", "/api/classes"))["items"] == []


async def test_another_workspace_cannot_remove_or_add_a_block(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    camera = await alice.thing("Camera", **PURCHASE)

    for method in ("DELETE", "POST"):
        status, body, _ = await bob.call(method, f"/api/things/{camera['id']}/builtin/purchase")
        assert status == 404 and body["detail"]["code"] == "thing.not_found"
    stored = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert stored["purchase_shown"] is True and stored["price"] == "1299.00"


async def test_an_import_hides_purchase_on_places_with_nothing_bought(
    api_database,
    storage,  # noqa: F811
) -> None:
    alice = await member(api_database, "alice")
    garage = entity("Garage", place=True, asset_id=3)
    rack = entity("Rack", place=True, parent=garage["id"], asset_id=4, purchase_price=250)
    drill = entity("Drill", parent=garage["id"], asset_id=7)
    status, preview = await upload_export(
        alice.token, alice.host, homebox_zip([garage, rack, drill])
    )
    assert status == 201, preview
    await alice.ok("POST", f"/api/imports/{preview['id']}/start", {"conflict_policy": "renumber"})
    assert await run_queued_import(api_database)

    page = (await alice.ok("GET", "/api/things", limit=50))["items"]
    shown = {}
    for item in page:
        thing = await alice.ok("GET", f"/api/things/{item['id']}")
        shown[thing["name"]] = _shown(thing)
    assert shown == {"Garage": (True, False), "Rack": (True, True), "Drill": (True, True)}


def _alembic(database_url: str, revision: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", "upgrade", revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


async def test_migration_shows_purchase_only_on_places_that_recorded_one(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0007_currency")
    workspace_id = uuid4()
    rows = {
        "Camera": {"is_place": False, "vendor": None},
        "Bare thing": {"is_place": False, "vendor": None},
        "Garage": {"is_place": True, "vendor": None},
        "Bought shelf": {"is_place": True, "vendor": "IKEA"},
    }
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace_id},
            )
            for name, row in rows.items():
                await connection.execute(
                    text(
                        "INSERT INTO things (id, workspace_id, name, name_key, is_place, vendor)"
                        " VALUES (:id, :ws, :name, :key, :is_place, :vendor)"
                    ),
                    {"id": uuid4(), "ws": workspace_id, "name": name, "key": name.lower(), **row},
                )
        _alembic(database_url, "head")
        async with engine.begin() as connection:
            result = (
                await connection.execute(
                    text(
                        "SELECT name, details_shown, purchase_shown FROM things WHERE workspace_id = :ws"
                    ),
                    {"ws": workspace_id},
                )
            ).all()
    finally:
        await engine.dispose()
    assert {name: (details, purchase) for name, details, purchase in result} == {
        "Camera": (True, True),
        "Bare thing": (True, True),
        "Garage": (True, False),
        "Bought shelf": (True, True),
    }
