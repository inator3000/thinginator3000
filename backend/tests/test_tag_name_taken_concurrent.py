"""New tag while a Thing's save makes a tag of that name, on PostgreSQL.

New tag looks the name up first; a save of a Thing's tags can make a tag of
that name after the look-up and before New tag's insert (Thing saves do not
take the tag tree's lock). The unique name then refuses the insert and New
tag answers 409 ``tag.name_taken`` with the saved tag's name: not a 500, and
the tag the save made stays as it is. PostgreSQL only: SQLite runs no
concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from app.application.things import tags
from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_new_tag_of_a_name_a_save_made_meanwhile_is_refused_as_taken(
    postgres_schema_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        rake = await alice.thing("Rake", tags=[])

        looked, saved = asyncio.Event(), asyncio.Event()
        name_had = tags._name_had

        async def held(db, workspace_id, name):
            found = await name_had(db, workspace_id, name)
            if not looked.is_set():
                looked.set()
                await saved.wait()
            return found

        async def save():
            await looked.wait()
            try:
                return await alice.call("PATCH", f"/api/things/{rake['id']}", {"tags": ["GARDEN"]})
            finally:
                saved.set()

        monkeypatch.setattr(tags, "_name_had", held)
        (made, made_body, _), (patched, patched_body, _) = await asyncio.gather(
            alice.call(
                "POST", "/api/things/tags", {"name": "Garden", "color": "red", "create_only": True}
            ),
            save(),
        )
        monkeypatch.undo()

        assert patched == 200, patched_body
        assert (made, made_body["detail"]["code"]) == (409, "tag.name_taken"), made_body
        assert made_body["detail"]["params"] == {"name": "GARDEN"}
        listed = [tag for tag in await alice.ok("GET", "/api/things/tags")]
        assert [(tag["name"], tag["color"], tag["things_count"]) for tag in listed] == [
            ("GARDEN", None, 1)
        ]
