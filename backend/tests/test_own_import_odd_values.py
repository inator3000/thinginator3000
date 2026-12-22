"""A Thinginator export edited by hand, or damaged: whatever stands in the
place of any one of its values, the upload answers and the run gets to its
end, with everything that was left alone.

Each case takes a real export of a workspace with one of everything and adds,
beside what it holds, a copy of a Thing, class, tag, list and rule for every
value they have, with that value replaced by the case's odd one.
"""

from __future__ import annotations

import copy
import io
import json
import zipfile
from collections.abc import Iterator
from uuid import uuid4

import pytest

from tests.export_support import fetch_export, import_own, things_by_name, upload_own
from tests.export_workspace import rich_workspace
from tests.things_support import member

pytestmark = pytest.mark.asyncio

ODD = {
    "nul": "a\x00b",
    "lone surrogate": "a\ud800b",
    "list": [["x"]],
    "huge number": 10**400,
}


def _paths(value, path: tuple = ()) -> Iterator[tuple]:
    if path:
        yield path
    # A history entry's payload is any JSON: replaced whole.
    if path[-1:] == ("payload",):
        return
    rows = value.items() if isinstance(value, dict) else ()
    rows = enumerate(value) if isinstance(value, list) else rows
    for key, item in rows:
        yield from _paths(item, (*path, key))


def _put(row: dict, path: tuple, value) -> dict:
    row = copy.deepcopy(row)
    at = row
    for key in path[:-1]:
        at = at[key]
    at[path[-1]] = value
    return row


def _changed(rows: list[dict], odd, own) -> list[dict]:
    """A copy of one of ``rows`` for each value one has (one per shape), that
    value being ``odd``; ``own`` makes the copy a row of its own first."""

    out: list[dict] = []
    seen: set[tuple] = set()
    for row in rows:
        for path in _paths(row):
            shape = tuple("#" if isinstance(key, int) else key for key in path)
            if shape not in seen:
                seen.add(shape)
                out.append(_put(own(copy.deepcopy(row), len(seen)), path, odd))
    return out


def _own_class(row: dict, number: int) -> dict:
    row |= {"id": f"c{1000 + number}", "name": f"{row['name']} {number}"}
    for place, item in enumerate(row.get("fields", [])):
        item["id"] = f"f{1000 * number + place}"
    return row


def _own_field(row: dict, number: int) -> dict:
    return row | {"id": f"f{900_000 + number}", "name": f"{row['name']} {number}"}


def _named(row: dict, number: int) -> dict:
    return row | {"name": f"{row['name']} {number}"}


@pytest.mark.parametrize("case", ODD)
async def test_no_odd_value_stops_an_import(api_database, storage, case) -> None:
    odd = ODD[case]
    alice = await member(api_database, "alice")
    await rich_workspace(alice)
    export = await fetch_export(alice)
    with zipfile.ZipFile(io.BytesIO(export.raw)) as archive:
        lists = json.loads(archive.read("lists.json"))
        files = {name: archive.read(name) for name in export.names() if name.startswith("files/")}

    def packed(things: object, lists: object) -> bytes:
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as archive:
            manifest = {**export.manifest, "export_id": str(uuid4())}
            archive.writestr("manifest.json", json.dumps(manifest))
            archive.writestr("things.json", json.dumps(things))
            archive.writestr("lists.json", json.dumps(lists))
            for name, data in files.items():
                archive.writestr(name, data)
        return out.getvalue()

    bob = await member(api_database, "bob")
    document = copy.deepcopy(export.document)
    count = len(document["things"])
    document["things"] += _changed(
        document["things"],
        odd,
        lambda row, number: row | {"id": f"t{count + number}"},
    )
    document["classes"] += _changed(document["classes"], odd, _own_class)
    for block in document["builtin"].values():
        if block.get("fields"):
            block["fields"] += _changed(block["fields"], odd, _own_field)
    document["tags"] += _changed(document["tags"], odd, _named)
    edited = {key: rows + _changed(rows, odd, _named) for key, rows in copy.deepcopy(lists).items()}

    done = await import_own(api_database, bob, packed(document, edited))

    assert (done["status"], done["error"], done["done"]) == ("done", None, done["total"])
    assert {"House", "Server", "Loner", "Old"} <= set(await things_by_name(bob))
    names = {row["name"] for row in (await bob.ok("GET", "/api/lists"))["items"]}
    assert {"Rigs", "Picked"} <= names
    # A whole section of the file being odd is answered too.
    for key in document:
        status, _answer = await upload_own(bob, packed({**document, key: odd}, edited))
        assert status in (201, 422), key
    status, _answer = await upload_own(bob, packed(document, dict.fromkeys(edited, odd)))
    assert status in (201, 422)
