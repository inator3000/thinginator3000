"""The import limits a server has out of the box take the export of a
workspace as large as one import may be."""

from __future__ import annotations

from pathlib import Path

from app import config
from app.application.imports.own_export import open_export
from app.transport.dependencies import get_import_limits
from tests.export_support import own_zip


def _thing(number: int) -> dict:
    """A Thing as a household's export has it: some 22 objects and lists, 1 KB."""

    at = "2026-05-01T10:00:00.000000+00:00"
    change = {"changes": {"notes": {"from": "a", "to": "b"}}}
    return {
        "id": f"t{number}",
        "name": f"Thing {number}",
        "tags": ["tag"],
        "classes": ["c1"],
        "values": [{"field": f"f{n}", "text": f"value {number}"} for n in range(1, 4)],
        "purchases": [{"vendor": "Shop", "total": "9.99", "currency": "EUR", "shown": True}],
        "events": [{"type": "updated", "at": at, "payload": change} for _ in range(3)],
        "photos": [{"file": f"files/{number}.jpg", "name": "photo.jpg", "added_at": at}],
        "notes": "Bought used, box kept on the top shelf",
    }


def test_an_export_of_as_many_things_as_an_import_takes_is_read(tmp_path: Path) -> None:
    count = config.THING_IMPORT_MAX_THINGS
    fields = [{"id": f"f{n}", "name": f"Field {n}", "type": "text"} for n in range(1, 4)]
    path = tmp_path / "export.zip"
    path.write_bytes(
        own_zip(
            [_thing(number) for number in range(1, count + 1)],
            classes=[{"id": "c1", "name": "Class", "fields": fields}],
            files={f"files/{number}.jpg": b"" for number in range(1, count + 1)},
        )
    )

    archive, export = open_export(path, get_import_limits())
    archive.close()

    assert (len(export.entities), export.warnings) == (count, [])
