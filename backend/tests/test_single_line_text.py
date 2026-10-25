"""One-line texts and the upload body limit (thinginator #46).

Names, tags, the short details of a Thing, everything of a class, a text
field's value and a document's name are one line: Enter, Tab or a control
character answers 422 naming the field, a NUL in any text too. Notes keep
their lines. An upload over the route's body limit answers backend-kit's 413,
not "missing file". A Homebox import makes such values one line, and
migration 0010 does it once for the values saved before. Every test runs on a
SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL
database.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
from inator_backend_kit.request_body_limits import _ENDPOINT_LIMIT_ATTRIBUTE
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.transport.http import file_uploads
from tests.files_support import PDF, image_bytes
from tests.homebox_support import entity, homebox_zip, new_id
from tests.test_builtin_classes import _alembic
from tests.test_files_api import file_limits, file_store  # noqa: F401 (fixtures)
from tests.test_imports_api import _by_name, _import, storage  # noqa: F401 (fixtures)
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

BREAKS = {"enter": "a\nb", "return": "a\rb", "tab": "a\tb", "bell": "a\x07b", "del": "a\x7fb"}


def _refused(status: int, body: dict, *loc: str | int) -> None:
    assert status == 422, (status, body)
    errors = body["detail"]["errors"] if isinstance(body["detail"], dict) else body["detail"]
    assert any(tuple(error["loc"][-len(loc) :]) == loc for error in errors), errors


async def _class(alice: Member, **fields) -> dict:
    body = {"name": "Server", "fields": [{"name": "RAM", "type": "number", "unit": "GB"}]}
    return await alice.ok("POST", "/api/classes", {**body, **fields})


@pytest.mark.parametrize("value", BREAKS.values(), ids=BREAKS.keys())
async def test_one_line_fields_of_a_thing_refuse_breaks(api_database, value: str) -> None:
    alice = await member(api_database, "alice")
    for field in ("name", "manufacturer", "model", "serial_number", "vendor"):
        payload = {"name": "Lamp", field: value}
        status, body, _ = await alice.call("POST", "/api/things", payload)
        _refused(status, body, "body", field)
    status, body, _ = await alice.call("POST", "/api/things", {"name": "Lamp", "tags": [value]})
    _refused(status, body, "body", "tags", 0)
    thing = await alice.thing("Lamp")
    status, body, _ = await alice.call("PATCH", f"/api/things/{thing['id']}", {"name": value})
    _refused(status, body, "body", "name")


@pytest.mark.parametrize("value", BREAKS.values(), ids=BREAKS.keys())
async def test_one_line_fields_of_a_class_refuse_breaks(api_database, value: str) -> None:
    alice = await member(api_database, "alice")
    for payload, loc in (
        ({"name": value}, ("name",)),
        ({"description": value}, ("description",)),
        ({"fields": [{"name": value, "type": "text"}]}, ("fields", 0, "name")),
        ({"fields": [{"name": "RAM", "type": "number", "unit": value}]}, ("fields", 0, "unit")),
    ):
        status, body, _ = await alice.call("POST", "/api/classes", {"name": "Server", **payload})
        _refused(status, body, "body", *loc)
    server = await _class(alice, fields=[{"name": "Hostname", "type": "text"}])
    field_id = server["fields"][0]["id"]
    payload = {
        "name": "Box",
        "class_ids": [server["id"]],
        "field_values": [{"field_id": field_id, "value": value}],
    }
    status, body, _ = await alice.call("POST", "/api/things", payload)
    _refused(status, body, "body", "field_values", 0, "value")


async def test_a_nul_is_refused_in_notes_too(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call("POST", "/api/things", {"name": "Lamp", "notes": "a\x00b"})
    _refused(status, body, "body", "notes")
    status, body, _ = await alice.call("POST", "/api/things", {"name": "La\x00mp"})
    _refused(status, body, "body", "name")


async def test_notes_keep_their_lines_and_tabs(api_database) -> None:
    alice = await member(api_database, "alice")
    notes = "Bought in Kyiv\n\tsecond line\r\nthird"
    thing = await alice.thing("Lamp", notes=notes)
    assert (await alice.ok("GET", f"/api/things/{thing['id']}"))["notes"] == notes
    # A space inside a one-line value is fine.
    assert (await alice.thing("Desk lamp 2", manufacturer="IKEA  Tertial"))["name"] == "Desk lamp 2"


async def test_a_document_name_is_one_line(api_database, file_store) -> None:  # noqa: F811
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    path = f"/api/things/{thing['id']}/documents"
    status, body = await alice.upload(path, PDF, "manual.pdf", name="Man\nual")
    _refused(status, body, "name")
    status, document = await alice.upload(path, PDF, "manual.pdf", name="Manual")
    assert status == 201, document
    status, body, _ = await alice.call("PATCH", f"{path}/{document['id']}", {"name": "a\tb"})
    _refused(status, body, "body", "name")


@pytest.mark.parametrize("kind", ["photos", "documents"])
async def test_an_upload_over_the_body_limit_answers_413(
    api_database,
    file_store,  # noqa: F811
    file_limits,  # noqa: F811
    monkeypatch,
    kind: str,
) -> None:
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    photo = image_bytes(size=(256, 256))
    # The route's body limit below the file (what a photo over
    # THING_FILE_MAX_BYTES plus the multipart framing meets), above the file
    # size limit's check, so the body is refused while the form is read.
    endpoint = file_uploads.upload_photo if kind == "photos" else file_uploads.upload_document
    monkeypatch.setattr(endpoint, _ENDPOINT_LIMIT_ATTRIBUTE, len(photo) // 2)
    status, body = await alice.upload(f"/api/things/{thing['id']}/{kind}", photo, "big.png")
    assert status == 413, body
    assert body["detail"]["code"] == "request_body_too_large"
    assert body["detail"]["params"]["max_bytes"] == len(photo) // 2


async def test_a_homebox_import_makes_names_tags_and_details_one_line(
    api_database,
    storage,  # noqa: F811
) -> None:
    alice = await member(api_database, "alice")
    lamp = entity("Desk\nlamp", manufacturer="IK\tEA", notes="first\nsecond")
    tag = {"id": new_id(), "name": "office\r\nstuff"}
    data = homebox_zip(
        [lamp], tags=[tag], tag_entities=[{"entity_id": lamp["id"], "tag_id": tag["id"]}]
    )
    done = await _import(api_database, alice, data)
    assert done["status"] == "done"
    thing = await _by_name(alice, "Desk lamp")
    assert thing["manufacturer"] == "IK EA" and thing["notes"] == "first\nsecond"
    assert [t["name"] if isinstance(t, dict) else t for t in thing["tags"]] == ["office stuff"]
    joined = [w for w in done["preview"]["warnings"] if w["code"] == "text_joined"]
    assert [w["count"] for w in joined] == [3]
    # It saves back as it is.
    await alice.ok("PATCH", f"/api/things/{thing['id']}", {"name": thing["name"]})


# Migration 0010 ---------------------------------------------------------------


async def _seed_before(database_url: str) -> dict:
    """Rows as 0009 could hold them: one-line fields with breaks, clashes."""

    ids = {name: uuid4() for name in ("ws", "thing", "plain", "tag", "tag2", "cls", "cls2")}
    ids |= {name: uuid4() for name in ("field", "field2", "file")}
    engine = create_async_engine(database_url)
    try:
        async with engine.begin() as db:

            async def run(sql: str, **params) -> None:
                await db.execute(text(sql), params)

            await run(
                "INSERT INTO workspaces (id, name, kind) VALUES (:id, 'Home', 'shared')",
                id=ids["ws"],
            )
            await run(
                "INSERT INTO things (id, workspace_id, name, name_key, notes, manufacturer,"
                " model, serial_number, vendor) VALUES (:id, :ws, :name, :key, :notes, :m,"
                " :model, :serial, :vendor)",
                id=ids["thing"],
                ws=ids["ws"],
                name=" Desk\nlamp ",
                key="desk\nlamp",
                notes="one\ntwo",
                m="IK\tEA",
                model="\x07",
                serial="SN 1 ",
                vendor=None,
            )
            await run(
                "INSERT INTO things (id, workspace_id, name, name_key) VALUES (:id, :ws, :n, :k)",
                id=ids["plain"],
                ws=ids["ws"],
                n="Chair ",
                k="chair",
            )
            for key, name in (("tag", "office stuff"), ("tag2", "Office\nstuff")):
                await run(
                    "INSERT INTO tags (id, workspace_id, name, name_key) VALUES (:id, :ws, :n, :k)",
                    id=ids[key],
                    ws=ids["ws"],
                    n=name,
                    k=name.casefold(),
                )
            for key, name, desc in (("cls", "Server", None), ("cls2", "Ser\nver", "a\nb")):
                await run(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key, description)"
                    " VALUES (:id, :ws, :n, :k, :d)",
                    id=ids[key],
                    ws=ids["ws"],
                    n=name,
                    k=name.casefold(),
                    d=desc,
                )
            for key, name, unit in (("field", "RAM", "GB"), ("field2", "R\tAM", "G\nB")):
                await run(
                    "INSERT INTO class_fields (id, workspace_id, class_id, name, field_type,"
                    " unit, position) VALUES (:id, :ws, :cls, :n, 'text', :u, :p)",
                    id=ids[key],
                    ws=ids["ws"],
                    cls=ids["cls"],
                    n=name,
                    u=unit,
                    p=0 if key == "field" else 1,
                )
            await run(
                "INSERT INTO thing_field_values (workspace_id, thing_id, field_id, text_value)"
                " VALUES (:ws, :thing, :field, :v)",
                ws=ids["ws"],
                thing=ids["thing"],
                field=ids["field"],
                v="16\n GB",
            )
    finally:
        await engine.dispose()
    return ids


async def test_migration_makes_stored_one_line_values_one_line_on_postgresql(
    postgres_database: str,
) -> None:
    # The migrations run on PostgreSQL only (0009 alters constraints).
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    api_database_url = url.render_as_string(hide_password=False)
    _alembic(api_database_url, "0009_builtin_fields")
    ids = await _seed_before(api_database_url)
    _alembic(api_database_url, "head")
    engine = create_async_engine(api_database_url)
    try:
        async with engine.connect() as db:

            async def row(sql: str, **params):
                return (await db.execute(text(sql), params)).one()

            thing = await row(
                "SELECT name, name_key, notes, manufacturer, model, serial_number FROM things"
                " WHERE id = :id",
                id=ids["thing"],
            )
            assert tuple(thing) == ("Desk lamp", "desk lamp", "one\ntwo", "IK EA", None, "SN 1 ")
            # Already one line: left exactly as it was (a trailing space too).
            assert tuple(await row("SELECT name FROM things WHERE id = :id", id=ids["plain"])) == (
                "Chair ",
            )
            tags = (await db.execute(text("SELECT name, name_key FROM tags"))).all()
            assert sorted(tuple(t) for t in tags) == [
                ("Office stuff (2)", "office stuff (2)"),
                ("office stuff", "office stuff"),
            ]
            cls2 = await row(
                "SELECT name, name_key, description FROM thing_classes WHERE id = :id",
                id=ids["cls2"],
            )
            assert tuple(cls2) == ("Ser ver", "ser ver", "a b")
            field2 = await row(
                "SELECT name, unit FROM class_fields WHERE id = :id", id=ids["field2"]
            )
            assert tuple(field2) == ("R AM", "G B")
            value = await row("SELECT text_value FROM thing_field_values")
            assert tuple(value) == ("16 GB",)
    finally:
        await engine.dispose()
    # A second run changes nothing.
    _alembic(api_database_url, "0009_builtin_fields")  # the downgrade is a no-op…
    _alembic(api_database_url, "head")
    engine = create_async_engine(api_database_url)
    try:
        async with engine.connect() as db:
            names = (await db.execute(text("SELECT name FROM tags"))).scalars()
            assert sorted(names) == ["Office stuff (2)", "office stuff"]
    finally:
        await engine.dispose()
