"""A workspace being created starts with a few classes (Phone, Server, …), the
slots of a computer accepting its starter RAM and drives; a workspace that
has a class of its own keeps only its own.

Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import UUID

import pytest

from app import config
from app.application.classes import starter
from tests.test_workspaces_api import call_in, personal_id
from tests.things_support import member

pytestmark = pytest.mark.asyncio

NAMES = ["Desktop PC", "Display", "Drive", "Laptop", "Memory module", "Phone", "Server"]


@pytest.fixture
def starter_on(monkeypatch) -> None:
    monkeypatch.setattr(config, "THING_STARTER_CLASSES", True)


def _by_name(body: dict) -> dict[str, dict]:
    return {item["name"]: item for item in body["items"]}


async def test_a_new_users_workspace_starts_with_the_starter_classes(
    api_database, starter_on
) -> None:
    alice = await member(api_database, "alice")
    classes = _by_name(await alice.ok("GET", "/api/classes"))
    assert sorted(classes) == NAMES
    server = {field["name"]: field for field in classes["Server"]["fields"]}
    assert [cls["name"] for cls in server["RAM"]["accepts_classes"]] == ["Memory module"]
    assert [cls["name"] for cls in server["Storage"]["accepts_classes"]] == ["Drive"]
    assert (server["CPU"]["min"], server["CPU"]["max"]) == (1, 2)
    assert (server["Rack units"]["type"], server["Rack units"]["unit"]) == ("number", "U")
    phone = {field["name"]: field for field in classes["Phone"]["fields"]}
    assert phone["Storage"]["required"] is True

    # Classes like any other: a Thing takes one, and the user edits or deletes them.
    pixel = await alice.thing("Pixel 9")
    got = await alice.ok(
        "POST", f"/api/things/{pixel['id']}/classes", {"class_id": classes["Phone"]["id"]}
    )
    assert [cls["name"] for cls in got["classes"]] == ["Phone"]
    await alice.ok("DELETE", f"/api/classes/{classes['Display']['id']}")


async def test_a_shared_workspace_starts_with_them_too_and_another_user_is_not_touched(
    api_database, starter_on
) -> None:
    alice = await member(api_database, "alice")
    workshop = await alice.ok("POST", "/api/workspaces", {"name": "Workshop"})
    status, body, _ = await call_in(alice, workshop["id"], "GET", "/api/classes")
    assert status == 200 and sorted(_by_name(body)) == NAMES
    # Its own classes: none of the personal workspace's.
    status, personal, _ = await call_in(alice, await personal_id(alice), "GET", "/api/classes")
    assert status == 200 and sorted(_by_name(personal)) == NAMES
    assert {item["id"] for item in personal["items"]}.isdisjoint(
        item["id"] for item in body["items"]
    )


async def test_turned_off_a_new_workspace_starts_empty(api_database, monkeypatch) -> None:
    monkeypatch.setattr(config, "THING_STARTER_CLASSES", False)
    alice = await member(api_database, "alice")
    assert (await alice.ok("GET", "/api/classes"))["items"] == []


async def test_a_workspace_with_a_class_of_its_own_gets_none(api_database, monkeypatch) -> None:
    monkeypatch.setattr(config, "THING_STARTER_CLASSES", False)
    alice = await member(api_database, "alice")
    mine = await alice.ok("POST", "/api/classes", {"name": "Server", "fields": []})
    workspace_id = (await alice.ok("GET", "/api/workspaces"))["default_workspace_id"]
    async with api_database.session_factory() as db:
        await starter.seed(db, UUID(workspace_id), enabled=True)
        await db.commit()
    assert [item["id"] for item in (await alice.ok("GET", "/api/classes"))["items"]] == [mine["id"]]
