"""Class and field names the search would read as one.

The search names a class or a field by its name in any case, with every run
of spaces or punctuation as one ``_``: "Node js box" and "Node.js box" are
both ``node_js_box``. Two such names would leave the second unreachable, so a
class or field is not given a name another already reads as; an import gives
its class a number instead. Every test runs on a SQLite file and, with
``INATOR_TEST_POSTGRES_URL``, on its own PostgreSQL database.
"""

from __future__ import annotations

from uuid import UUID

import pytest
from sqlalchemy import update

from db.models import ThingClass, name_key
from tests.export_support import fetch_export, import_own, own_zip
from tests.things_support import member

pytestmark = pytest.mark.asyncio


async def test_a_class_named_like_another_but_for_punctuation_is_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    await alice.ok("POST", "/api/classes", {"name": "Node js box"})
    other = await alice.ok("POST", "/api/classes", {"name": "Other"})

    status, created, _ = await alice.call("POST", "/api/classes", {"name": "Node.js box"})
    renamed_status, renamed, _ = await alice.edit_class(
        f"/api/classes/{other['id']}", {"name": "NODE.JS  BOX", "fields": []}
    )

    for code, body in ((status, created), (renamed_status, renamed)):
        detail = body.get("detail") or {}
        assert (code, detail.get("code")) == (409, "class.name_taken"), body
        assert "Node js box" in detail["message"]
    names = [row["name"] for row in (await alice.ok("GET", "/api/classes"))["items"]]
    assert names == ["Node js box", "Other"]


async def test_field_names_alike_in_one_class_are_refused(api_database) -> None:
    alice = await member(api_database, "alice")
    fields = [{"name": "Size (in)", "type": "text"}, {"name": "size in", "type": "text"}]

    status, body, _ = await alice.call("POST", "/api/classes", {"name": "Cap", "fields": fields})
    lid = await alice.ok("POST", "/api/classes", {"name": "Lid", "fields": fields[:1]})
    edited, _edit_body, _ = await alice.edit_class(
        f"/api/classes/{lid['id']}", {"name": "Lid", "fields": [lid["fields"][0], fields[1]]}
    )

    assert status == 422, body
    assert edited == 422


async def test_a_quoted_class_name_finds_that_class_beside_one_named_alike(api_database) -> None:
    """Two such classes saved before they were refused: the class filter's
    quoted name is the class of that very name."""

    alice = await member(api_database, "alice")
    first = await alice.ok("POST", "/api/classes", {"name": "Node js box"})
    second = await alice.ok("POST", "/api/classes", {"name": "Later"})
    await alice.thing("Of the first", class_ids=[first["id"]])
    await alice.thing("Of the second", class_ids=[second["id"]])
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingClass)
            .where(ThingClass.id == UUID(second["id"]))
            .values(name="Node.js box", name_key=name_key("Node.js box"))
        )
        await db.commit()

    found = {}
    for name in ("Node.js box", "Node js box"):
        page = await alice.ok("GET", "/api/things", q=f'class:"{name}"')
        found[name] = [item["name"] for item in page["items"]]

    assert found == {"Node.js box": ["Of the second"], "Node js box": ["Of the first"]}


async def test_an_imported_class_named_like_one_here_comes_under_a_number(
    api_database, storage
) -> None:
    alice = await member(api_database, "alice")
    theirs = await alice.ok("POST", "/api/classes", {"name": "Node.js box"})
    await alice.thing("Imported box", class_ids=[theirs["id"]])
    await alice.ok("POST", "/api/lists", {"name": "Boxes", "q": 'class:"Node.js box"'})
    bob = await member(api_database, "bob")
    mine = await bob.ok("POST", "/api/classes", {"name": "Node js box"})
    await bob.thing("Bob's box", class_ids=[mine["id"]])

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert done["status"] == "done", done
    names = [row["name"] for row in (await bob.ok("GET", "/api/classes"))["items"]]
    assert names == ["Node js box", "Node.js box (2)"]
    page = await bob.ok("GET", "/api/things", q='class:"Node.js box (2)"')
    assert [item["name"] for item in page["items"]] == ["Imported box"]
    (boxes,) = [
        row for row in (await bob.ok("GET", "/api/lists"))["items"] if row["name"] == "Boxes"
    ]
    listed = await bob.ok("GET", "/api/things", q=boxes["q"])
    assert [item["name"] for item in listed["items"]] == ["Imported box"]


async def test_imported_lists_keep_the_first_of_two_classes_named_alike(
    api_database, storage
) -> None:
    """An export from before such names were refused may hold two of them: its
    lists found the first, and still do here, even when both get a number."""

    alice = await member(api_database, "alice")
    first = await alice.ok(
        "POST", "/api/classes", {"name": "Node js box", "fields": [{"name": "A", "type": "text"}]}
    )
    second = await alice.ok(
        "POST", "/api/classes", {"name": "Later", "fields": [{"name": "B", "type": "text"}]}
    )
    await alice.thing("Of the first", class_ids=[first["id"]])
    await alice.thing("Of the second", class_ids=[second["id"]])
    async with api_database.session_factory() as db:
        await db.execute(
            update(ThingClass)
            .where(ThingClass.id == UUID(second["id"]))
            .values(name="Node.js box", name_key=name_key("Node.js box"))
        )
        await db.commit()
    await alice.ok("POST", "/api/lists", {"name": "Boxes", "q": "class:node_js_box"})
    found = await alice.ok("GET", "/api/things", q="class:node_js_box")
    assert [item["name"] for item in found["items"]] == ["Of the first"]
    bob = await member(api_database, "bob")
    await bob.ok(
        "POST", "/api/classes", {"name": "Node:js box", "fields": [{"name": "C", "type": "text"}]}
    )

    done = await import_own(api_database, bob, (await fetch_export(alice)).raw)

    assert done["status"] == "done", done
    lists = (await bob.ok("GET", "/api/lists"))["items"]
    (boxes,) = [row for row in lists if row["name"] == "Boxes"]
    listed = await bob.ok("GET", "/api/things", q=boxes["q"])
    assert [item["name"] for item in listed["items"]] == ["Of the first"]


async def test_an_imported_class_keeps_one_of_two_fields_named_alike(api_database, storage) -> None:
    bob = await member(api_database, "bob")
    fields = [
        {"id": "f1", "name": "Size (in)", "type": "text"},
        {"id": "f2", "name": "size in", "type": "text"},
    ]
    archive = own_zip(
        [{"id": "t1", "name": "Cap", "classes": ["c1"]}],
        classes=[{"id": "c1", "name": "Cap", "fields": fields}],
    )

    done = await import_own(api_database, bob, archive)

    assert done["status"] == "done", done
    (cap,) = (await bob.ok("GET", "/api/classes"))["items"]
    assert [item["name"] for item in cap["fields"]] == ["Size (in)"]
