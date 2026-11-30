"""A tag deleted while a Thing's tags are saved, on PostgreSQL.

The delete locks the tag's row and reads the Things that have it; a save of
a Thing's tags sent meanwhile waits for the delete (both take the Things'
tree lock) and then writes the tags it was given, a tag of the deleted
name made anew: it neither fails on the tag half gone (a 500) nor
deadlocks with the delete (a 503), whether the Thing had the tag or not.
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio

import pytest
from sqlalchemy import make_url

from app.application.things import tags
from tests.databases import database_bundle
from tests.things_support import member

pytestmark = pytest.mark.asyncio

# How long the delete stays open once it has read the Things: the save is
# sent, and is waiting (or, without the lock, has met the tag), well before.
HOLD_SECONDS = 0.5


async def _delete_while_a_save_is_sent(monkeypatch, alice, tag_id: str, thing_id: str):
    """Delete the tag, held open once it has locked it and read its Things,
    while the Thing's tags are saved as Garden and Tools; both answers."""

    read, release = asyncio.Event(), asyncio.Event()
    carriers = tags._carriers

    async def held(db, workspace_id, tag):
        found = await carriers(db, workspace_id, tag)
        read.set()
        await release.wait()
        return found

    async def save():
        await read.wait()
        sent = asyncio.ensure_future(
            alice.call("PATCH", f"/api/things/{thing_id}", {"tags": ["Garden", "Tools"]})
        )
        await asyncio.sleep(HOLD_SECONDS)
        release.set()
        return await sent

    monkeypatch.setattr(tags, "_carriers", held)
    deleted, saved = await asyncio.gather(
        alice.call("DELETE", f"/api/things/tags/{tag_id}"), save()
    )
    monkeypatch.undo()
    return deleted, saved


@pytest.mark.parametrize("had_it", [False, True], ids=["new-to-it", "had-it"])
async def test_a_save_of_tags_sent_while_the_tag_is_deleted_waits_and_is_kept(
    postgres_schema_database: str, monkeypatch: pytest.MonkeyPatch, had_it: bool
) -> None:
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "alice")
        hose = await alice.thing("Hose", tags=["Garden"])
        rake = await alice.thing("Rake", tags=["Garden"] if had_it else [])
        garden = next(
            tag for tag in await alice.ok("GET", "/api/things/tags") if tag["name"] == "Garden"
        )

        (deleted, deleted_body, _), (saved, saved_body, _) = await _delete_while_a_save_is_sent(
            monkeypatch, alice, garden["id"], rake["id"]
        )

        assert (deleted, saved) == (200, 200), (deleted_body, saved_body)
        assert deleted_body["things_count"] == (2 if had_it else 1)
        # The save came after the delete: it gave the Rake a Garden made anew.
        assert sorted((await alice.ok("GET", f"/api/things/{rake['id']}"))["tags"]) == [
            "Garden",
            "Tools",
        ]
        assert (await alice.ok("GET", f"/api/things/{hose['id']}"))["tags"] == []
        listed = {tag["name"]: tag for tag in await alice.ok("GET", "/api/things/tags")}
        assert listed["Garden"]["id"] != garden["id"]
        assert listed["Garden"]["things_count"] == 1
