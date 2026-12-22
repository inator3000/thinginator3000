"""A class carried by more Things than one statement can name.

PostgreSQL's driver takes at most 32,767 parameters a statement, so an edit
of a class on that many Things must never send one that names each of them.
Here a smaller crowd, and every statement looked at: none names them all.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import pytest
from inator_backend_kit import uuid7
from sqlalchemy import event, func, insert, select
from sqlalchemy.engine import Engine

from db.models import ClassField, Thing, ThingClassLink, ThingFieldValue
from tests.things_support import member

pytestmark = pytest.mark.asyncio

THINGS = 1500


async def crowd(database, seed: dict, count: int, value: tuple[str, str] | None = None) -> None:
    """``count`` copies of the Thing ``seed`` with its classes, each with a
    ``value`` (field, text) of its own."""

    async with database.session_factory() as db:
        table = Thing.__table__
        row = (await db.execute(select(table).where(table.c.id == UUID(seed["id"])))).one()
        links = (
            await db.execute(
                select(ThingClassLink.__table__).where(ThingClassLink.thing_id == row.id)
            )
        ).all()
        ids = [uuid7() for _ in range(count)]
        await db.execute(
            insert(table),
            [
                {**row._mapping, "id": thing_id, "asset_id": row.asset_id + n}
                for n, thing_id in enumerate(ids, start=1)
            ],
        )
        await db.execute(
            insert(ThingClassLink.__table__),
            [{**link._mapping, "thing_id": thing_id} for thing_id in ids for link in links],
        )
        if value is not None:
            await db.execute(
                insert(ThingFieldValue),
                [
                    {
                        "workspace_id": row.workspace_id,
                        "thing_id": thing_id,
                        "field_id": UUID(value[0]),
                        "text_value": value[1],
                    }
                    for thing_id in ids
                ],
            )
        await db.commit()


@contextmanager
def longest_statement() -> Iterator[list[int]]:
    """The most parameters one statement bound while the block runs; rows
    inserted aside, which the driver's limit splits by itself."""

    most = [0]

    def note(_conn, _cursor, statement, parameters, _context, executemany) -> None:
        if not executemany and not statement.lstrip().upper().startswith("INSERT"):
            most[0] = max(most[0], len(parameters or ()))

    event.listen(Engine, "before_cursor_execute", note)
    try:
        yield most
    finally:
        event.remove(Engine, "before_cursor_execute", note)


async def _holding(database, field: str, text: str) -> int:
    """How many Things hold ``text`` in a field of this name."""

    async with database.session_factory() as db:
        return await db.scalar(
            select(func.count())
            .select_from(ThingFieldValue)
            .join(ClassField, ClassField.id == ThingFieldValue.field_id)
            .where(ClassField.name == field, ThingFieldValue.text_value == text)
        )


async def test_a_class_on_many_things_is_filled_extended_and_deleted(api_database) -> None:
    alice = await member(api_database, "alice")
    parent = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Parent", "fields": [{"name": "Up", "type": "text", "default": "u"}]},
    )
    many = await alice.ok(
        "POST",
        "/api/classes",
        {"name": "Many", "fields": [{"name": "Note", "type": "text"}]},
    )
    note = {"id": many["fields"][0]["id"], "name": "Note", "type": "text"}
    seed = await alice.thing("Bolt", class_ids=[many["id"]])
    await crowd(api_database, seed, THINGS - 1)
    path = f"/api/classes/{many['id']}"

    with longest_statement() as most:
        await alice.edit_class_ok(
            path, {"name": "Many", "fields": [{**note, "default": "x", "fill_empty": True}]}
        )
        assert await _holding(api_database, "Note", "x") == THINGS
        # What the block of every Thing shows: a field of its own, filled.
        await alice.edit_class_ok(
            "/api/classes/builtin/details",
            {
                "hidden_fields": [],
                "fields": [{"name": "Extra", "type": "text", "default": "1", "fill_empty": True}],
            },
        )
        assert await _holding(api_database, "Extra", "1") == THINGS
        for extends, holding in ((parent["id"], THINGS), (None, 0)):
            await alice.edit_class_ok(
                path,
                {
                    "name": "Many",
                    "parent_id": extends,
                    "confirm_parent_change": True,
                    "fields": [note],
                },
            )
            assert await _holding(api_database, "Up", "u") == holding
        gone = await alice.ok("DELETE", f"{path}?detach=true")
        assert gone["detached_things"] == THINGS
        assert await _holding(api_database, "Note", "x") == 0

    assert most[0] < THINGS, most
    # Each keeps what it held, in its archive, and its History says why.
    now = await alice.ok("GET", f"/api/things/{seed['id']}")
    assert {(row["field_name"], row["value"]) for row in now["archived_values"]} >= {
        ("Note", "x"),
        ("Up", "u"),
    }
