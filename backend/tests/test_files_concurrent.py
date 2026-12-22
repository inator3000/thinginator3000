"""Uploads to one Thing at the same moment: the last place goes to one of them.
Each is counted again under the Thing's lock, after its file was read.
PostgreSQL only: SQLite runs no concurrent writers in production.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest
from inator_backend_kit import DiskSpaceGuard
from sqlalchemy import make_url

from app.infrastructure.file_store import DiskFileStore, get_file_store
from app.main import app
from app.ports.files import FileLimits
from app.transport.dependencies import get_file_limits
from tests.databases import database_bundle
from tests.files_support import PDF, image_bytes
from tests.things_support import member

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize(
    ("kind", "data", "name"),
    [("photos", image_bytes(), "a.png"), ("documents", PDF, "a.pdf")],
    ids=["photos", "documents"],
)
async def test_the_last_place_for_a_file_goes_to_one_upload(
    postgres_schema_database: str, tmp_path: Path, monkeypatch, kind: str, data: bytes, name: str
) -> None:
    store = DiskFileStore(tmp_path / "thing-files", DiskSpaceGuard(tmp_path, 0))
    limits = FileLimits(max_bytes=1024 * 1024, photos_max=2, documents_max=2)
    monkeypatch.setitem(app.dependency_overrides, get_file_store, lambda: store)
    monkeypatch.setitem(app.dependency_overrides, get_file_limits, lambda: limits)
    url = make_url(postgres_schema_database).set(drivername="postgresql+asyncpg")
    async with database_bundle(
        url.render_as_string(hide_password=False), build_schema=False
    ) as database:
        alice = await member(database, "files-race")
        for number in range(5):
            path = f"/api/things/{(await alice.thing(f'Lamp {number}'))['id']}/{kind}"
            assert (await alice.upload(path, data, name))[0] == 201
            answers = await asyncio.gather(*(alice.upload(path, data, name) for _ in range(3)))
            assert sorted(status for status, _body in answers) == [201, 409, 409], answers
            assert len((await alice.ok("GET", path))["items"]) == 2
