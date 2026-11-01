"""Exports as a client sees them: the ZIP read back through ``zipfile``."""

from __future__ import annotations

import io
import json
import zipfile
from dataclasses import dataclass
from uuid import uuid4

from tests.app_http import app_request_raw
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


def own_zip(
    things: list[dict] | object,
    *,
    classes: list[dict] | None = None,
    builtin: dict | None = None,
    files: dict[str, bytes] | None = None,
    manifest: dict | None = None,
    extra_entries: dict[str, bytes] | None = None,
) -> bytes:
    """A hand-made Thinginator export: what someone edited, or wrote from nothing."""

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "format": "thinginator-export",
                    "version": 1,
                    "export_id": str(uuid4()),
                    "exported_at": "2026-11-01T10:00:00+00:00",
                    "app_version": "0.1.0+1.gabc",
                    "default_currency": "EUR",
                    **(manifest or {}),
                }
            ),
        )
        archive.writestr(
            "things.json",
            json.dumps({"classes": classes or [], "builtin": builtin or {}, "things": things}),
        )
        for name, data in {**(files or {}), **(extra_entries or {})}.items():
            archive.writestr(name, data)
    return out.getvalue()


async def upload_own(member: Member, data: bytes, name: str = "export.zip"):
    status, _headers, response = await app_request_raw(
        "POST",
        f"/api/imports/thinginator?name={name}",
        body=data,
        content_type="application/zip",
        headers={"authorization": f"Bearer {member.token}"},
        client_host=member.host,
    )
    return status, (json.loads(response) if response else {})
