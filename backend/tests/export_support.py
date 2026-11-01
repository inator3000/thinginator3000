"""Exports as a client sees them: the ZIP read back through ``zipfile``."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass

from tests.things_support import Member


@dataclass
class Export:
    raw: bytes
    headers: dict[str, str]
    manifest: dict
    document: dict

    @property
    def things(self) -> list[dict]:
        return self.document["things"]

    def thing(self, name: str) -> dict:
        match = [thing for thing in self.things if thing["name"] == name]
        assert len(match) == 1, (name, [thing["name"] for thing in self.things])
        return match[0]

    def class_named(self, name: str) -> dict:
        return next(row for row in self.document["classes"] if row["name"] == name)

    def file(self, entry: str) -> bytes:
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            return archive.read(entry)

    def names(self) -> list[str]:
        with zipfile.ZipFile(io.BytesIO(self.raw)) as archive:
            return archive.namelist()


async def fetch_export(member: Member, path: str = "/api/export") -> Export:
    status, headers, raw = await member.download(path)
    assert status == 200, (status, raw[:300])
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        assert archive.testzip() is None
        manifest = json.loads(archive.read("manifest.json"))
        document = json.loads(archive.read("things.json"))
    return Export(raw=raw, headers=headers, manifest=manifest, document=document)
