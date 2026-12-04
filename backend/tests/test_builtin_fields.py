"""A workspace's changes to Details and Purchase & warranty, through the API.

Custom fields after the built-in columns: filled like a class's while a Thing
shows the block, cleared with it. Hidden built-in fields: left out of the
workspace's pages, their values kept. Neither shows up as a custom class.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the migration runs on PostgreSQL only.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from tests.test_builtin_classes import _alembic
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def _builtin(alice, block: str) -> dict:
    items = (await alice.ok("GET", "/api/classes/builtin"))["items"]
    return next(item for item in items if item["key"] == block)


async def _set(alice, block: str, hidden: list[str] | None = None, fields=None) -> dict:
    return await alice.edit_class_ok(
        f"/api/classes/builtin/{block}",
        {"hidden_fields": hidden or [], "fields": fields or []},
    )


def _values(thing: dict, block: str) -> dict[str, str | None]:
    return {field["name"]: field["value"] for field in thing["builtin_fields"][block]}


async def _with_field(alice, block: str, name: str, **spec) -> str:
    """Add the custom field ``name`` to ``block``; its id."""

    current = await _builtin(alice, block)
    kept = [
        {"id": f["id"], "name": f["name"], "type": f["type"], "unit": f["unit"]}
        for f in current["custom_fields"]
    ]
    hidden = [f["key"] for f in current["fields"] if f["hidden"]]
    out = await _set(alice, block, hidden, [*kept, {"name": name, "type": "text", **spec}])
    return next(f["id"] for f in out["custom_fields"] if f["name"] == name)


async def test_a_custom_field_on_details_is_filled_like_a_class_field(api_database) -> None:
    alice = await member(api_database, "alice")
    field_id = await _with_field(alice, "details", "Firmware")
    camera = await alice.thing("Camera", manufacturer="Sony")

    # Every Thing that shows Details has it, empty.
    assert _values(camera, "details") == {"Firmware": None}
    saved = await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"model": "A7 III", "field_values": [{"field_id": field_id, "value": " 2.10 "}]},
    )
    assert _values(saved, "details") == {"Firmware": "2.10"}
    assert saved["model"] == "A7 III"
    again = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert _values(again, "details") == {"Firmware": "2.10"}
    # It is not one of the Thing's classes.
    assert again["classes"] == [] and again["applied_classes"] == []
    (custom,) = (await _builtin(alice, "details"))["custom_fields"]
    assert custom["name"] == "Firmware" and custom["values_count"] == 1
    # A new Thing can be created with it filled.
    lens = await alice.thing("Lens", field_values=[{"field_id": field_id, "value": "1.0"}])
    assert _values(lens, "details") == {"Firmware": "1.0"}
    history = (await alice.ok("GET", f"/api/things/{camera['id']}/events"))["items"]
    (change,) = [e for e in history if e["event_type"] == "fields_changed"]
    assert change["payload"]["changes"][0]["class"]["name"] == "Details"


async def test_number_fields_keep_units_and_required_fields_need_attention(api_database) -> None:
    alice = await member(api_database, "alice")
    weight = await _with_field(alice, "purchase", "Weight", type="number", unit="kg")
    await _with_field(alice, "purchase", "Invoice", required=True)
    drill = await alice.thing("Drill")
    garage = await alice.thing("Garage", purchase_shown=False)

    (weight_out, invoice_out) = drill["builtin_fields"]["purchase"]
    assert (weight_out["unit"], weight_out["type"]) == ("kg", "number")
    assert invoice_out["required"] and invoice_out["missing"]
    assert drill["missing_required"] == ["Invoice"]
    # A Thing without Purchase & warranty does not have to fill it.
    assert garage["missing_required"] == []
    attention = await alice.ok("GET", "/api/dashboard")
    assert [item["name"] for item in attention["needs_attention"]] == ["Drill"]

    status, body, _ = await alice.call(
        "PATCH",
        f"/api/things/{drill['id']}",
        {"field_values": [{"field_id": weight, "value": "heavy"}]},
    )
    assert status == 422 and body["detail"]["code"] == "thing.invalid_number"
    # Named and keyed by the id the request sent, for the form to show it at the field.
    assert body["detail"]["params"] == {"field": "Weight", "field_id": weight}
    saved = await alice.ok(
        "PATCH",
        f"/api/things/{drill['id']}",
        {"field_values": [{"field_id": weight, "value": "1,50"}]},
    )
    assert _values(saved, "purchase")["Weight"] == "1.5"


async def test_removing_the_block_clears_its_custom_values(api_database) -> None:
    alice = await member(api_database, "alice")
    firmware = await _with_field(alice, "details", "Firmware")
    camera = await alice.thing(
        "Camera", serial_number="S-1", field_values=[{"field_id": firmware, "value": "2.10"}]
    )

    # The edit form's × on Details, then Save.
    removed = await alice.ok("PATCH", f"/api/things/{camera['id']}", {"details_shown": False})
    assert removed["details_shown"] is False
    assert _values(removed, "details") == {"Firmware": None}
    history = (await alice.ok("GET", f"/api/things/{camera['id']}/events"))["items"]
    (entry,) = [e for e in history if e["event_type"] == "builtin_removed"]
    # The serial number and the firmware.
    assert entry["payload"]["dropped_values"] == 2
    assert entry["payload"]["dropped_fields"] == ["Firmware"]
    # A hidden block takes no values; shown again, it is empty.
    status, body, _ = await alice.call(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"field_values": [{"field_id": firmware, "value": "3"}]},
    )
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable"
    shown = await alice.ok("PATCH", f"/api/things/{camera['id']}", {"details_shown": True})
    assert _values(shown, "details") == {"Firmware": None}
    assert (await _builtin(alice, "details"))["custom_fields"][0]["values_count"] == 0

    # The thing page's removal clears them too.
    await alice.ok(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"field_values": [{"field_id": firmware, "value": "4"}]},
    )
    await alice.ok("DELETE", f"/api/things/{camera['id']}/builtin/details")
    assert (await _builtin(alice, "details"))["custom_fields"][0]["values_count"] == 0


async def test_hiding_and_setting_one_request_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    firmware = await _with_field(alice, "details", "Firmware")
    camera = await alice.thing("Camera", field_values=[{"field_id": firmware, "value": "1"}])
    status, body, _ = await alice.call(
        "PATCH",
        f"/api/things/{camera['id']}",
        {"details_shown": False, "field_values": [{"field_id": firmware, "value": "2"}]},
    )
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable"
    # Nothing of it was saved.
    thing = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert thing["details_shown"] and _values(thing, "details") == {"Firmware": "1"}


async def test_deleting_a_custom_field_drops_its_values(api_database) -> None:
    alice = await member(api_database, "alice")
    firmware = await _with_field(alice, "details", "Firmware")
    camera = await alice.thing("Camera", field_values=[{"field_id": firmware, "value": "1"}])
    renamed = await _set(
        alice, "details", fields=[{"id": firmware, "name": "Firmware version", "type": "text"}]
    )
    assert renamed["custom_fields"][0]["values_count"] == 1
    assert _values(await alice.ok("GET", f"/api/things/{camera['id']}"), "details") == {
        "Firmware version": "1"
    }
    # A field in use takes no type its values do not read as (1 is no date).
    status, body, _ = await alice.edit_class(
        "/api/classes/builtin/details",
        {"fields": [{"id": firmware, "name": "Firmware version", "type": "date"}]},
    )
    assert status == 409 and body["detail"]["code"] == "class.field_type_in_use"

    emptied = await _set(alice, "details")
    assert emptied["custom_fields"] == []
    thing = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert thing["builtin_fields"]["details"] == []
    history = (await alice.ok("GET", f"/api/things/{camera['id']}/events"))["items"]
    (entry,) = [e for e in history if e["event_type"] == "class_fields_removed"]
    # Kept under Archived fields, not gone.
    assert entry["payload"]["dropped_values"] == []
    assert entry["payload"]["archived_values"] == ["Firmware version"]


async def test_custom_fields_are_text_or_number_and_keep_the_builtin_names(api_database) -> None:
    alice = await member(api_database, "alice")
    for spec, code in (
        ({"name": "Parts", "type": "item"}, 422),
        ({"name": "Notes", "type": "text", "unit": "kg"}, 422),
        ({"name": "A", "type": "text", "min": 1}, 422),
    ):
        status, _body, _ = await alice.edit_class(
            "/api/classes/builtin/details", {"fields": [spec]}
        )
        assert status == code, spec
    for name in ("serial NUMBER", "Currency"):
        status, body, _ = await alice.edit_class(
            f"/api/classes/builtin/{'details' if name != 'Currency' else 'purchase'}",
            {"fields": [{"name": name, "type": "text"}]},
        )
        assert status == 422 and body["detail"]["code"] == "class.builtin_field_name_taken"
    # Another block's field name is free.
    await _set(alice, "purchase", fields=[{"name": "Model", "type": "text"}])


async def test_a_hidden_field_keeps_its_value_and_comes_back(api_database) -> None:
    alice = await member(api_database, "alice")
    camera = await alice.thing("Camera", serial_number="SN-42", model="A7")

    out = await _set(alice, "details", ["serial_number"])
    assert {f["key"]: f["hidden"] for f in out["fields"]} == {
        "manufacturer": False,
        "model": False,
        "serial_number": True,
        "quantity": False,
    }
    thing = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert thing["hidden_fields"] == ["serial_number"]
    # The value stays, and the list says so too.
    assert thing["serial_number"] == "SN-42"
    listed = await alice.ok("GET", "/api/things", q="SN-42")
    assert [item["name"] for item in listed["items"]] == ["Camera"]
    assert listed["items"][0]["hidden_fields"] == ["serial_number"]
    # An edit of another field keeps it.
    await alice.ok("PATCH", f"/api/things/{camera['id']}", {"model": "A7 III"})

    shown = await _set(alice, "details", [])
    assert not any(f["hidden"] for f in shown["fields"])
    thing = await alice.ok("GET", f"/api/things/{camera['id']}")
    assert thing["hidden_fields"] == [] and thing["serial_number"] == "SN-42"


async def test_quantity_price_and_currency_cannot_be_hidden(api_database) -> None:
    alice = await member(api_database, "alice")
    for block, column in (
        ("details", "quantity"),
        ("purchase", "price"),
        ("purchase", "currency"),
    ):
        status, body, _ = await alice.edit_class(
            f"/api/classes/builtin/{block}", {"hidden_fields": [column]}
        )
        assert status == 422, column
        assert body["detail"]["code"] == "class.builtin_field_locked", column
    # Another block's field, or none at all, is not a field of this one.
    for column in ("vendor", "colour"):
        status, body, _ = await alice.edit_class(
            "/api/classes/builtin/details", {"hidden_fields": [column]}
        )
        assert status == 422 and body["detail"]["code"] == "class.field_unknown", column
    flags = {f["key"]: f["hideable"] for f in (await _builtin(alice, "purchase"))["fields"]}
    assert flags == {
        "purchased_at": True,
        "price": False,
        "vendor": True,
        "link": True,
        "warranty_until": True,
    }


async def test_a_hidden_warranty_leaves_the_dashboard(api_database) -> None:
    alice = await member(api_database, "alice")
    soon = (datetime.now(UTC).date() + timedelta(days=20)).isoformat()
    await alice.thing("Phone", warranty_until=soon)
    assert len((await alice.ok("GET", "/api/dashboard"))["warranties_ending"]) == 1

    await _set(alice, "purchase", ["warranty_until"])
    assert (await alice.ok("GET", "/api/dashboard"))["warranties_ending"] == []
    await _set(alice, "purchase", [])
    assert len((await alice.ok("GET", "/api/dashboard"))["warranties_ending"]) == 1


async def test_builtin_classes_never_show_up_as_custom_classes(api_database) -> None:
    alice = await member(api_database, "alice")
    firmware = await _with_field(alice, "details", "Firmware")
    camera = await alice.thing("Camera", field_values=[{"field_id": firmware, "value": "1"}])
    history = (await alice.ok("GET", f"/api/things/{camera['id']}/events"))["items"]
    (change,) = [e for e in history if e["event_type"] == "fields_changed"]
    row_id = change["payload"]["changes"][0]["class"]["id"]
    # The row's own updated_at: a save that is not stale still finds no class there.
    read = (await _builtin(alice, "details"))["updated_at"]

    assert (await alice.ok("GET", "/api/classes"))["items"] == []
    assert (await alice.ok("GET", "/api/dashboard"))["classes"] == []
    for method, path, payload in (
        ("GET", f"/api/classes/{row_id}", None),
        ("PUT", f"/api/classes/{row_id}", {"name": "Mine", "updated_at": read}),
        ("DELETE", f"/api/classes/{row_id}", None),
        ("POST", f"/api/things/{camera['id']}/classes", {"class_id": row_id}),
        ("PATCH", f"/api/things/{camera['id']}", {"add_class_ids": [row_id]}),
        ("POST", "/api/things", {"name": "Lens", "class_ids": [row_id]}),
    ):
        status, body, _ = await alice.call(method, path, payload)
        assert status == 404 and body["detail"]["code"] == "class.not_found", (method, path)
    # A slot cannot ask for it.
    status, body, _ = await alice.call(
        "POST",
        "/api/classes",
        {
            "name": "Bag",
            "fields": [{"name": "Body", "type": "item", "accepts_class_ids": [row_id]}],
        },
    )
    assert status == 404 and body["detail"]["code"] == "class.accepts_class_not_found"
    # Its page name, "Purchase & warranty", stays free for a custom class
    # (``details`` and ``purchase`` alone are reserved for the search).
    mine = await alice.ok("POST", "/api/classes", {"name": "Purchase & warranty"})
    assert [c["id"] for c in (await alice.ok("GET", "/api/classes"))["items"]] == [mine["id"]]


async def test_each_workspace_changes_its_own_builtin_classes(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    firmware = await _with_field(alice, "details", "Firmware")
    await _set(
        alice, "details", ["serial_number"], [{"id": firmware, "name": "Firmware", "type": "text"}]
    )
    bob_camera = await bob.thing("Camera", serial_number="B-1")

    bob_details = await _builtin(bob, "details")
    assert bob_details["custom_fields"] == []
    assert not any(f["hidden"] for f in bob_details["fields"])
    assert bob_camera["hidden_fields"] == [] and bob_camera["builtin_fields"]["details"] == []
    # Alice's field is not one Bob's Things can fill.
    status, body, _ = await bob.call(
        "PATCH",
        f"/api/things/{bob_camera['id']}",
        {"field_values": [{"field_id": firmware, "value": "x"}]},
    )
    assert status == 422 and body["detail"]["code"] == "thing.field_not_applicable"
    # Bob's own change leaves Alice's alone.
    await _set(bob, "details", ["model"])
    alice_details = await _builtin(alice, "details")
    assert [f["key"] for f in alice_details["fields"] if f["hidden"]] == ["serial_number"]
    assert [f["name"] for f in alice_details["custom_fields"]] == ["Firmware"]


async def test_a_save_naming_another_workspaces_field_answers_as_an_unknown_one(
    api_database,
) -> None:
    # A field's id in the body names a field to keep: another workspace's is
    # answered like one that never existed, and that field stays as it was.
    alice = await member(api_database, "fields-alice")
    bob = await member(api_database, "fields-bob")
    firmware = await _with_field(alice, "details", "Firmware")

    answers = {}
    for label, field_id in (("alice's", firmware), ("none", str(uuid4()))):
        status, body, _ = await bob.edit_class(
            "/api/classes/builtin/details",
            {"fields": [{"id": field_id, "name": "Taken", "type": "text"}]},
        )
        # The whole answer, the id it was sent replaced, as the probe runner compares.
        answers[label] = (status, json.dumps(body, sort_keys=True).replace(field_id, "<id>"))
    assert answers["alice's"] == answers["none"], answers
    assert 400 <= answers["none"][0] < 500
    assert '"code": "class.field_unknown"' in answers["none"][1]
    assert (await _builtin(bob, "details"))["custom_fields"] == []
    alice_fields = (await _builtin(alice, "details"))["custom_fields"]
    assert [(f["id"], f["name"]) for f in alice_fields] == [(firmware, "Firmware")]


async def test_migration_lets_a_custom_details_class_stay(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    database_url = url.render_as_string(hide_password=False)
    _alembic(database_url, "0008_builtin_classes")
    workspace_id = uuid4()
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as connection:
            await connection.execute(
                text("INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')"),
                {"id": workspace_id},
            )
            await connection.execute(
                text(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key)"
                    " VALUES (:id, :ws, 'Details', 'details')"
                ),
                {"id": uuid4(), "ws": workspace_id},
            )
        _alembic(database_url, "head")
        async with engine.begin() as connection:
            # Nothing hidden, no custom fields: the classes are as they were.
            rows = (
                await connection.execute(
                    text(
                        "SELECT name, builtin_key, hidden_columns FROM thing_classes"
                        " WHERE workspace_id = :ws"
                    ),
                    {"ws": workspace_id},
                )
            ).all()
            assert [tuple(row) for row in rows] == [("Details", None, [])]
            # The workspace's own Details row fits next to the custom class.
            await connection.execute(
                text(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key, builtin_key)"
                    " VALUES (:id, :ws, 'Details', 'details', 'details')"
                ),
                {"id": uuid4(), "ws": workspace_id},
            )
        # One row per workspace and block.
        with pytest.raises(Exception, match="uq_thing_classes_workspace_builtin_key"):
            async with engine.begin() as connection:
                await connection.execute(
                    text(
                        "INSERT INTO thing_classes (id, workspace_id, name, name_key, builtin_key)"
                        " VALUES (:id, :ws, 'Details', 'details', 'details')"
                    ),
                    {"id": uuid4(), "ws": workspace_id},
                )
    finally:
        await engine.dispose()
