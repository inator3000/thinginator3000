"""Exporting Things as a CSV table, as a spreadsheet opens it.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

import csv
import io
import json
from urllib.parse import unquote, urlencode
from uuid import UUID, uuid4

import pytest
from sqlalchemy import event

from db.models import Thing, WorkspaceMembership
from tests.app_http import app_request_raw
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

BOM = b"\xef\xbb\xbf"


async def _csv_get(alice: Member, **query) -> tuple[int, dict[str, str], bytes]:
    path = "/api/things.csv"
    if query:
        path += "?" + urlencode({k: v for k, v in query.items() if v is not None}, doseq=True)
    return await alice.download(path)


async def _csv_post(alice: Member, payload: dict) -> tuple[int, dict[str, str], bytes]:
    status, headers, raw = await app_request_raw(
        "POST",
        "/api/things.csv",
        body=json.dumps(payload).encode(),
        content_type="application/json",
        headers={"authorization": f"Bearer {alice.token}"},
        client_host=alice.host,
    )
    return status, {key.lower(): value for key, value in headers}, raw


def _rows(raw: bytes) -> list[dict[str, str]]:
    """The file as a spreadsheet reads it: its BOM, then RFC 4180 rows."""

    assert raw.startswith(BOM)
    text = raw[len(BOM) :].decode("utf-8")
    assert "\r\n" in text and "\n" not in text.replace("\r\n", "")
    return list(csv.DictReader(io.StringIO(text, newline="")))


async def _get_rows(alice: Member, **query) -> list[dict[str, str]]:
    status, headers, raw = await _csv_get(alice, **query)
    assert status == 200, raw[:300]
    assert headers["content-type"].startswith("text/csv")
    return _rows(raw)


async def _house(alice: Member) -> dict:
    """A house with a server rack inside, priced in two currencies."""

    server = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "Server",
            "fields": [
                {"name": "RAM", "type": "number", "unit": "GB"},
                {"name": "Board", "type": "text"},
            ],
        },
    )
    ram, board = (item["id"] for item in server["fields"])
    house = await alice.thing("Будинок")
    rack = await alice.thing("Rack", parent_id=house["id"])
    await alice.thing(
        "Hulk",
        parent_id=rack["id"],
        class_ids=[server["id"]],
        field_values=[{"field_id": ram, "value": "128"}, {"field_id": board, "value": "=cmd"}],
        quantity=2,
        price="100.50",
        currency="EUR",
        purchased_at="2026-01-02",
        warranty_until="2028-01-02",
        manufacturer="Supermicro",
    )
    await alice.thing("Кабель", parent_id=rack["id"], quantity=3, price="20", currency="UAH")
    await alice.thing("Wish", parent_id=house["id"], status="wanted", price="999", currency="EUR")
    await alice.thing("Lamp")
    return {"house": house, "rack": rack, "server": server}


async def test_a_list_exports_every_page_with_the_columns_every_row_has(api_database) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)

    rows = await _get_rows(alice)

    assert sorted(row["Name"] for row in rows) == sorted(
        ["Будинок", "Rack", "Hulk", "Кабель", "Wish", "Lamp"]
    )
    hulk = next(row for row in rows if row["Name"] == "Hulk")
    assert hulk["Label number"]
    assert hulk["Place"] == "Будинок / Rack"
    assert hulk["Status"] == "Owned"
    assert hulk["Quantity"] == "2"
    assert (hulk["Price"], hulk["Total"], hulk["Currency"]) == ("100.50", "201.00", "EUR")
    assert (hulk["Purchase date"], hulk["Warranty until"]) == ("2026-01-02", "2028-01-02")
    assert hulk["Class"] == "Server"
    # Maker is not among the default columns asked for.
    assert "Maker" not in hulk


async def test_the_list_keeps_its_search_and_sort(api_database) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)

    rows = await _get_rows(alice, q="status:owned sort:name:desc", columns=["name"])

    assert [row["Name"] for row in rows] == ["Кабель", "Будинок", "Rack", "Lamp", "Hulk"]


async def test_the_tables_columns_come_in_its_order_with_class_fields_and_units(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)

    status, _headers, raw = await _csv_get(
        alice, q="class:server", columns=["name", "server.ram", "maker", "server.board"]
    )

    assert status == 200
    header = next(csv.reader(io.StringIO(raw[len(BOM) :].decode())))
    assert header == [
        "Label number",
        "Name",
        "Server · RAM (GB)",
        "Maker",
        "Server · Board",
        "Place",
        "Status",
        "Quantity",
        "Price",
        "Total",
        "Currency",
        "Purchase date",
        "Warranty until",
    ]
    (hulk,) = _rows(raw)
    assert (hulk["Server · RAM (GB)"], hulk["Maker"]) == ("128", "Supermicro")


async def test_a_place_in_ascii_names_is_a_pure_ascii_cell_under_place(api_database) -> None:
    alice = await member(api_database, "alice")
    garage = await alice.thing("Garage")
    shelf = await alice.thing("Shelf 2", parent_id=garage["id"])
    await alice.thing("Drill", parent_id=shelf["id"])

    status, _headers, raw = await _csv_get(alice, columns=["name", "place"])

    assert status == 200
    assert raw.startswith(BOM)
    header = next(csv.reader(io.StringIO(raw[len(BOM) :].decode())))
    assert header[:3] == ["Label number", "Name", "Place"]
    drill = next(row for row in _rows(raw) if row["Name"] == "Drill")
    assert drill["Place"] == "Garage / Shelf 2"
    assert drill["Place"].isascii()


async def test_a_cell_a_spreadsheet_would_run_starts_with_an_apostrophe(api_database) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)
    for name in ("=HYPERLINK(1)", "+1+1", "-2+3", "@SUM(A1)"):
        await alice.thing(name)
    await alice.thing("-5")
    await alice.thing('Rack "big", 2 rows')

    rows = await _get_rows(alice, columns=["name", "server.board"])
    names = {row["Name"] for row in rows}

    assert {"'=HYPERLINK(1)", "'+1+1", "'-2+3", "'@SUM(A1)"} <= names
    # A plain number is no formula; quotes and commas survive.
    assert {"-5", 'Rack "big", 2 rows'} <= names
    hulk = next(row for row in rows if row["Name"] == "Hulk")
    assert hulk["Server · Board"] == "'=cmd"


async def test_a_place_exports_everything_inside_with_what_it_cost(api_database) -> None:
    alice = await member(api_database, "alice")
    made = await _house(alice)

    status, headers, raw = await _csv_get(
        alice, within=made["house"]["id"], columns=["name"], totals="true"
    )

    assert status == 200
    assert unquote(headers["content-disposition"]).startswith("attachment;")
    assert "Будинок" in unquote(headers["content-disposition"])
    rows = _rows(raw)
    things = [row for row in rows if not row["Name"].startswith("Total")]
    assert sorted(row["Name"] for row in things) == ["Hulk", "Rack", "Wish", "Кабель"]
    assert {row["Place"] for row in things} == {"Будинок", "Будинок / Rack"}
    # Per currency, the owned ones only (Wish is wanted), price times quantity.
    totals = [(row["Name"], row["Total"], row["Currency"]) for row in rows[len(things) :]]
    assert totals == [("Total owned (1)", "201.00", "EUR"), ("Total owned (1)", "60.00", "UAH")]


async def test_another_workspaces_place_answers_not_found(api_database) -> None:
    alice = await member(api_database, "alice")
    bob = await member(api_database, "bob")
    made = await _house(alice)

    status, _headers, _raw = await _csv_get(bob, within=made["house"]["id"])
    assert status == 404

    rows = await _get_rows(bob)
    assert rows == []


async def test_things_picked_export_in_the_order_picked(api_database) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)
    items = (await alice.ok("GET", "/api/things", limit=50))["items"]
    by_name = {item["name"]: item["id"] for item in items}

    status, headers, raw = await _csv_post(
        alice, {"ids": [by_name["Lamp"], by_name["Hulk"]], "columns": ["name", "maker"]}
    )

    assert status == 200
    assert "2 things" in unquote(headers["content-disposition"])
    assert [(row["Name"], row["Maker"]) for row in _rows(raw)] == [
        ("Lamp", ""),
        ("Hulk", "Supermicro"),
    ]

    status, _headers, _raw = await _csv_post(
        alice, {"ids": [by_name["Lamp"], str(uuid4())], "columns": ["name"]}
    )
    assert status == 404


async def test_the_changed_column_is_the_day_of_the_last_edit(api_database) -> None:
    alice = await member(api_database, "alice")
    lamp = await alice.thing("Lamp")
    edited = await alice.ok("PATCH", f"/api/things/{lamp['id']}", {"notes": "new bulb"})

    rows = await _get_rows(alice, columns=["name", "added", "changed"])

    assert [(row["Name"], row["Added"], row["Changed"]) for row in rows] == [
        ("Lamp", lamp["created_at"][:10], edited["updated_at"][:10])
    ]


async def test_columns_it_does_not_know_are_refused(api_database) -> None:
    alice = await member(api_database, "alice")

    for columns in (["name", "nope"], [f"c.f{i}" for i in range(41)]):
        status, _headers, raw = await _csv_get(alice, columns=columns)
        assert status == 422
        assert json.loads(raw)["detail"]["code"] == "thing.columns_invalid"


async def test_an_unreadable_query_is_an_error_not_a_broken_file(api_database) -> None:
    alice = await member(api_database, "alice")

    status, _headers, raw = await _csv_get(alice, q='name:"open')

    assert status == 422
    assert json.loads(raw)["detail"]["code"] == "thing.query_invalid"


async def test_a_hidden_built_in_field_stays_out_unless_asked_for(api_database) -> None:
    alice = await member(api_database, "alice")
    await _house(alice)
    await alice.edit_class_ok(
        "/api/classes/builtin/purchase", {"hidden_fields": ["warranty_until"], "fields": []}
    )

    assert "Warranty until" not in (await _get_rows(alice, columns=["name"]))[0]
    asked = await _get_rows(alice, columns=["name", "warranty"])
    assert "Warranty until" in asked[0]


async def _join(api_database, alice: Member, bob: Member, role: str) -> dict[str, str]:
    alice_me = await alice.ok("GET", "/api/auth/me")
    workspace = alice_me["workspaces"][0]["id"]
    bob_me = await bob.ok("GET", "/api/auth/me")
    async with api_database.session_factory() as db:
        db.add(
            WorkspaceMembership(workspace_id=UUID(workspace), user_id=UUID(bob_me["id"]), role=role)
        )
        await db.commit()
    return {"authorization": f"Bearer {bob.token}", "x-workspace-id": workspace}


async def test_owners_and_editors_export_viewers_do_not(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.thing("Mine")
    editor = await member(api_database, "bob")
    viewer = await member(api_database, "carol")
    editor_headers = await _join(api_database, alice, editor, "editor")
    viewer_headers = await _join(api_database, alice, viewer, "viewer")

    status, _headers, raw = await app_request_raw(
        "GET", "/api/things.csv", headers=editor_headers, client_host=editor.host
    )
    assert status == 200 and "Mine" in raw.decode("utf-8-sig")
    status, _headers, _raw = await app_request_raw(
        "GET", "/api/things.csv", headers=viewer_headers, client_host=viewer.host
    )
    assert status == 403


async def test_csv_exports_are_limited_per_client_apart_from_backups(api_database) -> None:
    alice = await member(api_database, "alice")

    for _ in range(6):
        assert (await _csv_get(alice))[0] == 200
    status, headers, _raw = await _csv_get(alice)
    assert status == 429
    assert int(headers["retry-after"]) > 0
    # The workspace's backup has a budget of its own.
    assert (await alice.download("/api/export"))[0] == 200


async def test_a_long_list_is_read_a_page_at_a_time_with_no_transaction_held(
    api_database, monkeypatch
) -> None:
    from app.application.exports import csv_commands
    from app.application.things import queries

    alice = await member(api_database, "alice")
    for index in range(7):
        await alice.thing(f"Box {index}")
    monkeypatch.setattr(csv_commands, "PAGE", 3)
    open_before: list[bool] = []
    list_things = queries.list_things

    async def spying(**kwargs):
        open_before.append(kwargs["db"].in_transaction())
        return await list_things(**kwargs)

    monkeypatch.setattr(queries, "list_things", spying)

    rows = await _get_rows(alice, columns=["name"])

    assert [row["Name"] for row in rows] == [f"Box {index}" for index in range(7)]
    # Three pages; each after the first is read once the one before was sent,
    # its transaction closed.
    assert len(open_before) == 3
    assert open_before[1:] == [False, False]


async def test_a_client_gone_mid_file_leaves_the_server_answering(
    api_database, monkeypatch
) -> None:
    """A download given up while its pages are read (the client says it is
    gone as soon as it asked) ends between two pages: no read is cut off
    halfway, which would cost the server the connection it ran on (on one
    connection shared by every request, as SQLite in memory has it, every
    request after it would fail)."""

    from inator_backend_kit.workspace_testing import ProbeRequest, asgi_probe_client

    from app.application.exports import csv_commands
    from app.main import app
    from tests.app_http import PUBLIC_ORIGIN

    alice = await member(api_database, "alice")
    for index in range(30):
        await alice.thing(f"Box {index}")
    monkeypatch.setattr(csv_commands, "PAGE", 2)
    host = PUBLIC_ORIGIN.split("://", 1)[1]
    gone_at_once = asgi_probe_client(
        app,
        headers={"origin": PUBLIC_ORIGIN, "authorization": f"Bearer {alice.token}"},
        host=host,
        scheme=PUBLIC_ORIGIN.split("://", 1)[0],
    )

    lost: list[str] = []
    pool = api_database.engine.sync_engine.pool

    def on_invalidate(*_args) -> None:
        lost.append("invalidated")

    event.listen(pool, "invalidate", on_invalidate)
    try:
        for _ in range(3):
            await gone_at_once(ProbeRequest("GET", "/api/things.csv", (), None))
    finally:
        event.remove(pool, "invalidate", on_invalidate)

    assert lost == []

    listed = await alice.ok("GET", "/api/things", limit=50)
    assert listed["total"] == 30
    assert len(await _get_rows(alice, columns=["name"])) == 30


async def test_the_statements_do_not_grow_with_the_rows(api_database) -> None:
    alice = await member(api_database, "alice")
    for index in range(5):
        await alice.thing(f"Box {index}")

    async def count() -> int:
        statements = 0

        def seen(*_args) -> None:
            nonlocal statements
            statements += 1

        engine = api_database.engine.sync_engine
        event.listen(engine, "before_cursor_execute", seen)
        try:
            await _get_rows(alice, columns=["name", "class"])
        finally:
            event.remove(engine, "before_cursor_execute", seen)
        return statements

    few = await count()
    for index in range(5, 25):
        await alice.thing(f"Box {index}")
    assert await count() == few


async def test_a_few_hundred_things_cost_the_queries_of_a_few_and_none_to_count_them(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    first = await alice.thing("Box 0", price="0.00", currency="EUR")
    statements: list[str] = []

    def seen(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    async def read() -> tuple[list[str], int]:
        statements.clear()
        engine = api_database.engine.sync_engine
        event.listen(engine, "before_cursor_execute", seen)
        try:
            rows = await _get_rows(alice, columns=["name"], sort="price", direction="desc")
        finally:
            event.remove(engine, "before_cursor_execute", seen)
        # The file says no total, so nothing counts what the list finds.
        assert not [one for one in statements if one.lower().startswith("select count(")]
        return [row["Name"] for row in rows], len(statements)

    _names, few = await read()
    async with api_database.session_factory() as db:
        box = await db.get(Thing, UUID(first["id"]))
        db.add_all(
            Thing(
                workspace_id=box.workspace_id,
                name=f"Box {n}",
                # Each price twice: the order of the two is the list's too.
                price=n // 2,
                currency="EUR",
            )
            for n in range(1, 450)
        )
        await db.commit()

    names, many = await read()

    assert many == few
    listed, cursor = [], None
    while len(listed) < 450:
        page = await alice.ok(
            "GET", "/api/things", sort="price", direction="desc", limit=200, cursor=cursor
        )
        listed += [item["name"] for item in page["items"]]
        cursor = page["next_cursor"]
    assert names == listed
