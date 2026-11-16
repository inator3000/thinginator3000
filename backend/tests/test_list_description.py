"""A list's description: plain text of up to 2000 characters that keeps its
lines. Owners and editors write it, a viewer reads it; the list's public link
shows it, and the workspace's export carries it there and back.

Every API test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database; the migration test runs on PostgreSQL only.
"""

from __future__ import annotations

from uuid import uuid4

import pytest
import sqlalchemy as sa
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from tests.export_support import fetch_export, own_zip, upload_own
from tests.homebox_support import run_queued_import
from tests.test_list_shares_api import _public, _token
from tests.test_lists_api import _joined
from tests.test_lists_export import _lists, _with_lists
from tests.test_maintenance_records_migration import _alembic
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ADDRESS = "Deliver to: 12 Elm St\nApt 4\nBy 20 Dec, see https://shop.example/track?id=1"


async def test_a_description_keeps_its_lines_and_is_taken_away_by_null_or_blank(
    api_database,
) -> None:
    alice = await member(api_database, "alice")
    created = await alice.ok(
        "POST", "/api/lists", {"kind": "static", "name": "Gifts", "description": f"  {ADDRESS}\n"}
    )
    assert created["description"] == ADDRESS
    plain = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Plain"})
    assert plain["description"] is None

    url = f"/api/lists/{created['id']}"
    renamed = await alice.ok("PATCH", url, {"name": "Gifts 2026"})
    assert renamed["description"] == ADDRESS, "a patch that does not send it keeps it"
    assert (await alice.ok("PATCH", url, {"description": "   "}))["description"] is None
    await alice.ok("PATCH", url, {"description": "x" * 2000})
    assert (await alice.ok("GET", url))["description"] == "x" * 2000
    assert (await alice.ok("PATCH", url, {"description": None}))["description"] is None


async def test_a_description_over_2000_characters_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    status, body, _ = await alice.call(
        "POST", "/api/lists", {"kind": "static", "name": "Long", "description": "x" * 2001}
    )
    assert status == 422, body
    created = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Short"})
    status, body, _ = await alice.call(
        "PATCH", f"/api/lists/{created['id']}", {"description": "x" * 2001}
    )
    assert status == 422, body
    assert (await alice.ok("GET", f"/api/lists/{created['id']}"))["description"] is None


async def test_an_editor_writes_it_and_a_viewer_only_reads_it(api_database) -> None:
    alice = await member(api_database, "owner")
    created = await alice.ok("POST", "/api/lists", {"kind": "static", "name": "Gifts"})
    editor = await _joined(api_database, alice, "editor", "editor")
    viewer = await _joined(api_database, alice, "viewer", "viewer")

    status, body = await editor("PATCH", f"/api/lists/{created['id']}", {"description": ADDRESS})
    assert status == 200, body
    status, body = await viewer("PATCH", f"/api/lists/{created['id']}", {"description": "mine"})
    assert status == 403, body
    status, body = await viewer("GET", f"/api/lists/{created['id']}")
    assert (status, body["description"]) == (200, ADDRESS)


async def test_the_public_link_shows_the_description(api_database) -> None:
    alice = await member(api_database, "alice")
    created = await alice.ok(
        "POST", "/api/lists", {"kind": "static", "name": "Gifts", "description": ADDRESS}
    )
    token = _token((await alice.ok("PUT", f"/api/lists/{created['id']}/share"))["path"])
    assert (await _public(token))[1]["description"] == ADDRESS

    await alice.ok("PATCH", f"/api/lists/{created['id']}", {"description": None})
    assert (await _public(token))[1]["description"] is None


async def test_an_export_carries_the_description_there_and_back(api_database, storage) -> None:
    alice = await member(api_database, "alice")
    await alice.ok(
        "POST", "/api/lists", {"kind": "static", "name": "Gifts", "description": ADDRESS}
    )
    await alice.ok("POST", "/api/lists", {"kind": "dynamic", "name": "Plain", "q": "tag:x"})

    bob = await member(api_database, "bob")
    status, preview = await upload_own(bob, (await fetch_export(alice)).raw)
    assert status == 201, preview
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    lists = await _lists(bob)
    assert (lists["Gifts"]["description"], lists["Plain"]["description"]) == (ADDRESS, None)


async def test_an_export_into_a_list_of_another_description_makes_a_new_one(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    await alice.ok(
        "POST", "/api/lists", {"kind": "static", "name": "Gifts", "description": ADDRESS}
    )
    export = (await fetch_export(alice)).raw
    bob = await member(api_database, "bob")
    await bob.ok("POST", "/api/lists", {"kind": "static", "name": "Gifts"})

    for _run in range(2):
        status, preview = await upload_own(bob, export)
        assert status == 201, preview
        await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
        assert await run_queued_import(api_database)

    lists = await _lists(bob)
    assert sorted(lists) == ["Gifts", "Gifts (2)"], "the same export again makes no third"
    assert (lists["Gifts"]["description"], lists["Gifts (2)"]["description"]) == (None, ADDRESS)


async def test_an_imported_description_is_made_to_fit(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    things = [{"id": "t1", "name": "Thing 1"}]
    lists = {
        "lists": [
            {"name": "Long", "kind": "static", "description": "a\x00b\n" + "x" * 3000},
            {"name": "Odd", "kind": "static", "description": ["not", "text"]},
        ]
    }
    status, preview = await upload_own(bob, _with_lists(own_zip(things), lists))
    assert status == 201, preview
    await bob.ok("POST", f"/api/imports/{preview['id']}/start", {})
    assert await run_queued_import(api_database)

    imported = await _lists(bob)
    assert imported["Long"]["description"] == ("ab\n" + "x" * 3000)[:2000]
    assert imported["Odd"]["description"] is None


async def test_existing_lists_have_no_description(postgres_database: str) -> None:
    url = make_url(postgres_database).set(drivername="postgresql+asyncpg")
    migrated_url = url.render_as_string(hide_password=False)
    _alembic(migrated_url, "0025_list_shares")
    engine = create_async_engine(migrated_url)
    workspace, list_id = uuid4(), uuid4()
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
                    "INSERT INTO lists (id, workspace_id, kind, name, name_key)"
                    " VALUES (:id, :workspace, 'static', 'Gifts', 'gifts')"
                ),
                {"id": list_id, "workspace": workspace},
            )
        _alembic(migrated_url, "head")
        async with engine.connect() as connection:
            row = (
                await connection.execute(
                    sa.text("SELECT name, description FROM lists WHERE id = :id"), {"id": list_id}
                )
            ).one()
    finally:
        await engine.dispose()
    assert tuple(row) == ("Gifts", None)
