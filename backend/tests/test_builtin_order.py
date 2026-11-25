"""The built-in classes' fields as data: one spec, one order per workspace.

Details and Purchase & warranty keep their own fields as columns of the Thing,
but where each stands is the workspace's: built-in and custom fields share one
order, Quantity first until the workspace moves it. Each built-in field
declares the other names the search reads as its key (``manufacturer`` is
``maker``, ``serial_number`` is ``serial``), and the search, ``sort:``, the
API and the generated spec the frontend and the docs read all take them from
that declaration.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_layout_tree_migration import _alembic_run
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _builtin(alice, block: str) -> dict:
    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]
    return next(item for item in items if item["key"] == block)


async def _put(alice, block: str, body: dict):
    current = await _builtin(alice, block)
    status, out, _cookies = await alice.call(
        "PUT",
        f"/api/classes/builtin/{block}",
        {"updated_at": current["updated_at"], "hidden_fields": [], "fields": [], **body},
    )
    return status, out


async def test_a_block_lists_its_fields_in_the_default_order_quantity_first(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    details = await _builtin(alice, "details")
    purchase = await _builtin(alice, "purchase")
    assert details["order"] == ["quantity", "manufacturer", "model", "serial_number"]
    assert purchase["order"] == ["purchased_at", "warranty_until", "vendor", "link", "price"]
    camera = await alice.thing("Camera")
    assert camera["builtin_order"] == {"details": details["order"], "purchase": purchase["order"]}


async def test_built_in_and_custom_fields_share_one_order_per_workspace(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    status, saved = await _put(
        alice,
        "details",
        {
            "fields": [{"name": "Firmware", "type": "text"}, {"name": "Colour", "type": "text"}],
            "order": ["manufacturer", 1, "model", "quantity", 0, "serial_number"],
        },
    )
    assert status == 200, saved
    ids = {field["name"]: field["id"] for field in saved["custom_fields"]}
    expected = [
        "manufacturer",
        ids["Colour"],
        "model",
        "quantity",
        ids["Firmware"],
        "serial_number",
    ]
    assert saved["order"] == expected
    assert (await _builtin(alice, "details"))["order"] == expected
    camera = await alice.thing("Camera")
    assert camera["builtin_order"]["details"] == expected
    # Another workspace keeps the default.
    assert (await _builtin(bob, "details"))["order"][0] == "quantity"

    # A save that names no order keeps it; a new field goes at the end.
    current = await _builtin(alice, "details")
    status, again = await _put(
        alice,
        "details",
        {
            "fields": [
                *(
                    {"id": f["id"], "name": f["name"], "type": f["type"]}
                    for f in current["custom_fields"]
                ),
                {"name": "Port", "type": "text"},
            ]
        },
    )
    assert status == 200, again
    port = next(field["id"] for field in again["custom_fields"] if field["name"] == "Port")
    assert again["order"] == [*expected, port]

    # A field deleted leaves the order; the rest keep their places.
    current = await _builtin(alice, "details")
    status, fewer = await _put(
        alice,
        "details",
        {
            "fields": [
                {"id": f["id"], "name": f["name"], "type": f["type"]}
                for f in current["custom_fields"]
                if f["name"] != "Colour"
            ]
        },
    )
    assert status == 200, fewer
    assert fewer["order"] == [entry for entry in [*expected, port] if entry != ids["Colour"]]


@pytest.mark.parametrize(
    "order",
    [
        ["quantity", "manufacturer", "model"],
        ["quantity", "manufacturer", "model", "serial_number", "serial_number", 0],
        ["quantity", "manufacturer", "model", "serial_number", 1],
        ["quantity", "manufacturer", "model", "serial_number", "price", 0],
    ],
)
async def test_an_order_must_name_every_field_once(api_database, order) -> None:
    alice = await member(api_database, "alice")
    status, body = await _put(
        alice, "details", {"fields": [{"name": "Firmware", "type": "text"}], "order": order}
    )
    assert status == 422
    assert body["detail"]["code"] == "class.builtin_order_invalid"
    assert (await _builtin(alice, "details"))["custom_fields"] == []


async def test_each_built_in_field_declares_its_key_and_aliases(api_database) -> None:
    alice = await member(api_database, "alice")
    fields = {
        field["key"]: (field["query_key"], field["aliases"])
        for block in ("details", "purchase")
        for field in (await _builtin(alice, block))["fields"]
    }
    assert fields["manufacturer"] == ("maker", ["manufacturer"])
    assert fields["serial_number"] == ("serial", ["serial_number"])
    assert fields["quantity"] == ("quantity", ["qty"])
    assert fields["vendor"] == ("shop", ["vendor"])
    assert fields["price"] == ("price", [])


async def test_the_search_reads_every_declared_alias(api_database) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing(
        "Camera", manufacturer="Sony", serial_number="SN-42", vendor="Rozetka"
    )
    await alice.thing("Lens", manufacturer="Canon", serial_number="X-1", vendor="Allo")

    async def names(q: str) -> list[str]:
        out = await alice.ok("GET", "/api/things", q=q)
        return [item["name"] for item in out["items"]]

    assert await names("serial_number:sn-42") == ["Camera"]
    assert await names("serial:sn-42") == ["Camera"]
    assert await names("vendor:rozetka") == ["Camera"]
    assert await names("manufacturer:sony") == ["Camera"]
    assert await names("details.serial:sn") == ["Camera"]
    assert await names("sort:vendor") == ["Lens", "Camera"]
    assert await names("sort:serial_number:desc") == ["Lens", "Camera"]
    # One key however it is written: the later term lets go of the earlier.
    assert await names("vendor:allo shop:any") == ["Camera", "Lens"]
    assert camera["serial_number"] == "SN-42"


async def test_the_frontend_spec_and_the_docs_table_are_written_from_the_spec() -> None:
    from scripts import export_builtin_fields

    assert export_builtin_fields.main(["--check"]) == 0


@pytest.mark.postgresql
async def test_the_order_migration_is_additive_and_runs_again_postgresql(
    postgres_database: str,
) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic_run(database_url, "upgrade", "0038_layout_tree_term")
    workspace = uuid4()
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "INSERT INTO workspaces (id, name, kind, default_currency)"
                    " VALUES (:id, 'Home', 'shared', 'UAH')"
                ),
                {"id": workspace},
            )
            await connection.execute(
                sa.text(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key, builtin_key)"
                    " VALUES (:id, :workspace, 'Details', 'details', 'details')"
                ),
                {"id": uuid4(), "workspace": workspace},
            )
        _alembic_run(database_url, "upgrade", "0039_builtin_field_order")
        async with engine.begin() as connection:
            stored = (
                await connection.execute(sa.text("SELECT field_order FROM thing_classes"))
            ).scalar_one()
        assert stored == []
        # A rerun over a database that has the column already changes nothing.
        _alembic_run(database_url, "downgrade", "0038_layout_tree_term")
        async with engine.begin() as connection:
            await connection.execute(
                sa.text(
                    "ALTER TABLE thing_classes ADD COLUMN field_order JSONB NOT NULL DEFAULT '[]'"
                )
            )
        _alembic_run(database_url, "upgrade", "0039_builtin_field_order")
        _alembic_run(database_url, "downgrade", "0038_layout_tree_term")
        async with engine.begin() as connection:
            columns = (
                await connection.execute(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns"
                        " WHERE table_name = 'thing_classes'"
                    )
                )
            ).scalars()
            assert "field_order" not in set(columns)
    finally:
        await engine.dispose()
