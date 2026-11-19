"""One-line texts and the upload body limit (thinginator #46).

Names, tags, the short details of a Thing, the names and units of a class, a
text field's value and a document's name are one line: Enter, Tab or a
control character answers 422 naming the field, a NUL in any text too. Notes
and a class's description keep their lines (thinginator #57). An upload over
the route's body limit answers backend-kit's 413, not "missing file". A
Homebox import makes such values one line, and migration 0010 does it once
for the values saved before. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from inator_backend_kit.request_body_limits import _ENDPOINT_LIMIT_ATTRIBUTE
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.transport.http import file_uploads
from tests.files_support import PDF, image_bytes
from tests.homebox_support import attachment, entity, homebox_zip, new_id
from tests.test_files_api import file_limits, file_store  # noqa: F401 (fixtures)
from tests.test_imports_api import _by_name, _import, storage  # noqa: F401 (fixtures)
from tests.things_support import Member, member

pytestmark = pytest.mark.asyncio

BACKEND = Path(__file__).resolve().parents[1]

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


async def test_a_class_description_keeps_its_lines(api_database) -> None:
    alice = await member(api_database, "alice")
    description = "Rack or tower machines\n\tin the server room\r\nnot the desk ones"
    server = await _class(alice, description=description)
    assert (await alice.ok("GET", f"/api/classes/{server['id']}"))["description"] == description
    edited = description + "\n\nPSU: redundant"
    fields = [{"id": f["id"], "name": f["name"], "type": f["type"]} for f in server["fields"]]
    payload = {"name": "Server", "description": edited, "fields": fields}
    await alice.edit_class_ok(f"/api/classes/{server['id']}", payload)
    assert (await alice.ok("GET", f"/api/classes/{server['id']}"))["description"] == edited


@pytest.mark.parametrize("value", ["a\x00b", "a\ud800b"], ids=["nul", "surrogate"])
async def test_a_class_description_refuses_an_unstorable_text(api_database, value: str) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST", "/api/classes", {"name": "Server", "description": value}
    )
    _refused(status, body, "body", "description")
    server = await _class(alice)
    status, body, _ = await alice.edit_class(
        f"/api/classes/{server['id']}", {"name": "Server", "description": value}
    )
    _refused(status, body, "body", "description")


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


@pytest.mark.parametrize("stem", ["Man\u2028ual", "Man\x85ual", "Man\x9bual", "Man\tual"])
async def test_a_file_name_becomes_a_one_line_name(api_database, file_store, stem: str) -> None:  # noqa: F811
    alice = await member(api_database, "alice")
    thing = await alice.thing("Lamp")
    path = f"/api/things/{thing['id']}/documents"
    status, document = await alice.upload(path, PDF, f"{stem}.pdf")
    assert status == 201, document
    assert document["name"] in ("Man ual.pdf", "Manual.pdf"), document["name"]
    # It saves back as it is.
    await alice.ok("PATCH", f"{path}/{document['id']}", {"name": document["name"]})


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


# The import's one-line fields: Homebox's key → the Thing's field.
IMPORTED = {
    "manufacturer": "manufacturer",
    "model_number": "model",
    "serial_number": "serial_number",
    "purchase_from": "vendor",
}


async def test_a_homebox_import_makes_names_tags_details_and_file_names_one_line(
    api_database,
    storage,  # noqa: F811
) -> None:
    alice = await member(api_database, "alice")
    lamp = entity(
        "Desk\nlamp",
        notes="first\nsecond",
        **{key: f"A\t{n}\r\nB" for n, key in enumerate(IMPORTED)},
    )
    tag = {"id": new_id(), "name": "office\r\nstuff"}
    manual = attachment(lamp, "manual", title="Man\u2028ual.pdf")
    data = homebox_zip(
        [lamp],
        tags=[tag],
        tag_entities=[{"entity_id": lamp["id"], "tag_id": tag["id"]}],
        attachments=[manual],
        files={manual["id"]: PDF},
    )
    done = await _import(api_database, alice, data)
    assert done["status"] == "done"
    thing = await _by_name(alice, "Desk lamp")
    for n, field in enumerate(IMPORTED.values()):
        assert thing[field] == f"A {n} B", field
    assert thing["notes"].startswith("first\nsecond")
    assert [t["name"] if isinstance(t, dict) else t for t in thing["tags"]] == ["office stuff"]
    documents = await alice.ok("GET", f"/api/things/{thing['id']}/documents")
    assert [d["name"] for d in documents["items"]] == ["Man ual.pdf"]
    joined = [w for w in done["preview"]["warnings"] if w["code"] == "text_joined"]
    # The name, the four details and the tag.
    assert [w["count"] for w in joined] == [6]
    # It saves back as it is.
    fields = {"name": thing["name"], **{f: thing[f] for f in IMPORTED.values()}}
    await alice.ok("PATCH", f"/api/things/{thing['id']}", fields)


# Migration 0010 ---------------------------------------------------------------


def _alembic(database_url: str, revision: str, command: str = "upgrade") -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", "-c", "alembic.ini", command, revision],
        cwd=BACKEND,
        env={**os.environ, "DATABASE_URL": database_url},
        check=True,
        capture_output=True,
    )


# The stored columns of the one-line fields (the API's, ``contracts``), by
# table, with the key of the row the seed makes dirty.
ONE_LINE_COLUMNS = {
    "things": (("id",), ("name", "manufacturer", "model", "serial_number", "vendor")),
    "tags": (("id",), ("name",)),
    "thing_classes": (("id",), ("name", "description")),
    "class_fields": (("id",), ("name", "unit")),
    "thing_field_values": (("thing_id", "field_id"), ("text_value",)),
    "thing_files": (("id",), ("name",)),
}


def _dirty(column: str) -> str:
    # Each kind of break the one-line rule refuses, between letters: LF,
    # U+2028, NEL, Tab, then BEL (dropped). 16 characters, a unit's length.
    return f"{column[:3]}:a\nb\u2028c\x85d\te\x07x"


def _single(column: str) -> str:
    return f"{column[:3]}:a b c d ex"


# Names seeded to clash with another once one line.
CLASHES = {("tags", "name"), ("thing_classes", "name"), ("class_fields", "name")}


async def _seed_before(database_url: str) -> dict:
    """Rows as 0009 could hold them: every one-line column with a break, and
    the edge cases (a name clash, a blank field value, a one-line value)."""

    ids = {
        name: uuid4()
        for name in (
            "ws", "thing", "plain", "tag", "tag2", "cls", "cls2", "field", "field2", "blank",
            "file",
        )
    }  # fmt: skip
    dirty = {
        column: _dirty(column) for _key, columns in ONE_LINE_COLUMNS.values() for column in columns
    }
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
                id=ids["thing"], ws=ids["ws"], name=dirty["name"], key="x", notes="one\ntwo",
                m=dirty["manufacturer"], model=dirty["model"], serial=dirty["serial_number"],
                vendor=dirty["vendor"],
            )  # fmt: skip
            await run(
                "INSERT INTO things (id, workspace_id, name, name_key) VALUES (:id, :ws, :n, :k)",
                id=ids["plain"], ws=ids["ws"], n="Chair ", k="chair",
            )  # fmt: skip
            for key, name in (("tag", "office stuff"), ("tag2", "Office\nstuff")):
                await run(
                    "INSERT INTO tags (id, workspace_id, name, name_key) VALUES (:id, :ws, :n, :k)",
                    id=ids[key], ws=ids["ws"], n=name, k=name.casefold(),
                )  # fmt: skip
            for key, name, desc in (
                ("cls", "Server", None),
                ("cls2", "Ser\nver", dirty["description"]),
            ):
                await run(
                    "INSERT INTO thing_classes (id, workspace_id, name, name_key, description)"
                    " VALUES (:id, :ws, :n, :k, :d)",
                    id=ids[key], ws=ids["ws"], n=name, k=name.casefold(), d=desc,
                )  # fmt: skip
            fields = (("field", "R AM", "GB"), ("field2", "r\tam", dirty["unit"]))
            for position, (key, name, unit) in enumerate(fields):
                await run(
                    "INSERT INTO class_fields (id, workspace_id, class_id, name, field_type,"
                    " unit, position) VALUES (:id, :ws, :cls, :n, 'text', :u, :p)",
                    id=ids[key], ws=ids["ws"], cls=ids["cls"], n=name, u=unit, p=position,
                )  # fmt: skip
            for thing, value in (("thing", dirty["text_value"]), ("plain", "\x07")):
                await run(
                    "INSERT INTO thing_field_values (workspace_id, thing_id, field_id, text_value)"
                    " VALUES (:ws, :thing, :field, :v)",
                    ws=ids["ws"], thing=ids[thing], field=ids["field"], v=value,
                )  # fmt: skip
            await run(
                "INSERT INTO thing_files (id, workspace_id, thing_id, role, name, content_type,"
                " size_bytes, sha256) VALUES (:id, :ws, :thing, 'document', :n,"
                " 'application/pdf', 1, :sha)",
                id=ids["file"], ws=ids["ws"], thing=ids["thing"], n=dirty["name"], sha="0" * 64,
            )  # fmt: skip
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
    _alembic(api_database_url, "0010_single_line_values")
    engine = create_async_engine(api_database_url)
    try:
        async with engine.connect() as db:

            async def row(sql: str, **params):
                return tuple((await db.execute(text(sql), params)).one())

            # Every one-line column.
            dirty_row = {"things": "thing", "tags": "tag2", "thing_classes": "cls2"}
            dirty_row |= {"class_fields": "field2", "thing_files": "file"}
            for table, (key, columns) in ONE_LINE_COLUMNS.items():
                where = " AND ".join(f"{c} = :{c}" for c in key)
                params = {"id": ids[dirty_row.get(table, "thing")], "thing_id": ids["thing"]}
                values = await row(
                    f"SELECT {', '.join(columns)} FROM {table} WHERE {where}",
                    **params,
                    field_id=ids["field"],
                )
                for column, value in zip(columns, values, strict=True):
                    if (table, column) in CLASHES:
                        continue  # below
                    assert value == _single(column), (table, column, value)

            assert await row(
                "SELECT name_key, notes FROM things WHERE id = :id", id=ids["thing"]
            ) == (
                _single("name").casefold(),
                "one\ntwo",
            )
            # Already one line: left exactly as it was (a trailing space too).
            assert await row("SELECT name FROM things WHERE id = :id", id=ids["plain"]) == (
                "Chair ",
            )
            tags = (await db.execute(text("SELECT name, name_key FROM tags"))).all()
            assert sorted(tuple(t) for t in tags) == [
                ("Office stuff (2)", "office stuff (2)"),
                ("office stuff", "office stuff"),
            ]
            assert await row(
                "SELECT name, name_key FROM thing_classes WHERE id = :id", id=ids["cls2"]
            ) == ("Ser ver", "ser ver")
            # A field of the same class called the same whatever the case is numbered.
            assert await row("SELECT name FROM class_fields WHERE id = :id", id=ids["field2"]) == (
                "r am (2)",
            )
            # A value left blank: the row goes, as an empty value has none.
            blank = await db.execute(
                text("SELECT count(*) FROM thing_field_values WHERE thing_id = :id"),
                {"id": ids["plain"]},
            )
            assert blank.scalar_one() == 0
    finally:
        await engine.dispose()
    # A second run (down to 0009, a no-op, then 0010 again) changes nothing.
    _alembic(api_database_url, "0009_builtin_fields", "downgrade")
    _alembic(api_database_url, "0010_single_line_values")
    engine = create_async_engine(api_database_url)
    try:
        async with engine.connect() as db:
            names = (await db.execute(text("SELECT name FROM tags"))).scalars()
            assert sorted(names) == ["Office stuff (2)", "office stuff"]
            version = await db.execute(text("SELECT version_num FROM alembic_version"))
            assert version.scalar_one() == "0010_single_line_values"
    finally:
        await engine.dispose()
