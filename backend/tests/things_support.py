"""A signed-in member talking to the Things API through the real app."""

from __future__ import annotations

import json
from dataclasses import dataclass
from urllib.parse import urlencode
from uuid import uuid4

from inator_backend_kit import AsyncSessionBundle

from tests.app_http import app_request, app_request_raw
from tests.files_support import download, upload
from tests.invites_support import admins_invite

PASSWORD = "things-test-password-1"


class Read(dict):
    """A definition as an editor reads it: ``digest`` names it in a save,
    ``max_bytes`` is the longest body the save takes."""

    digest: str
    max_bytes: int


async def read_definition(path: str, *, headers: dict[str, str], client_host: str) -> Read:
    """``GET`` of a dashboard definition, as an editor reads it."""

    status, response_headers, body = await app_request_raw(
        "GET", path, headers=headers, client_host=client_host
    )
    assert status == 200, (path, status, body)
    named = {name.lower(): value for name, value in response_headers}
    read = Read(json.loads(body))
    read.digest = named["definition-digest"]
    read.max_bytes = int(named["definition-max-bytes"])
    return read


@dataclass
class Member:
    token: str
    # Each member signs in from its own client: the kit counts sign-ins per peer.
    host: str

    async def call(self, method: str, path: str, payload: dict | None = None, **query):
        if query:
            path = f"{path}?{urlencode({k: v for k, v in query.items() if v is not None})}"
        return await app_request(
            method,
            path,
            payload=payload,
            headers={"authorization": f"Bearer {self.token}"},
            client_host=self.host,
        )

    async def read(self, path: str) -> Read:
        """``GET`` of a dashboard definition, as an editor reads it."""

        return await read_definition(
            path, headers={"authorization": f"Bearer {self.token}"}, client_host=self.host
        )

    async def ok(self, method: str, path: str, payload: dict | None = None, **query) -> dict:
        status, body, _cookies = await self.call(method, path, payload, **query)
        assert status < 300, (method, path, status, body)
        return body

    async def edit_class(self, path: str, payload: dict):
        """``PUT`` of a class (``/api/classes/{id}`` or ``/builtin/{block}``)
        from an editor opened just now: with the ``updated_at`` it reads."""

        if path.startswith("/api/classes/builtin/"):
            items = (await self.ok("GET", "/api/classes/builtin"))["items"]
            block = path.rsplit("/", 1)[1]
            read = next(item for item in items if item["key"] == block)["updated_at"]
        else:
            read = (await self.ok("GET", path))["updated_at"]
        return await self.call("PUT", path, {**payload, "updated_at": read})

    async def edit_class_ok(self, path: str, payload: dict) -> dict:
        status, body, _cookies = await self.edit_class(path, payload)
        assert status < 300, ("PUT", path, status, body)
        return body

    async def thing(self, name: str, **fields) -> dict:
        return await self.ok("POST", "/api/things", {"name": name, **fields})

    async def upload(self, path: str, data: bytes, file_name: str = "file.bin", **fields: str):
        return await upload(self.token, self.host, path, data, file_name, **fields)

    async def download(
        self, path: str, headers: dict[str, str] | None = None
    ) -> tuple[int, dict[str, str], bytes]:
        return await download(self.token, self.host, path, headers)


async def member(database: AsyncSessionBundle, label: str) -> Member:
    """A user registered through the API, so they own a personal workspace."""

    async with database.session_factory() as db:
        invite = await admins_invite(db)
    host = f"{label}-{uuid4().hex[:6]}"
    status, body, _cookies = await app_request(
        "POST",
        "/api/auth/register",
        payload={
            "username": f"{label}-{uuid4().hex[:8]}",
            "password": PASSWORD,
            "invite_code": invite,
        },
        client_host=host,
    )
    assert status == 200, body
    return Member(token=body["access_token"], host=host)
