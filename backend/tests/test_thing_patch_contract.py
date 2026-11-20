"""What ``PATCH /api/things/{id}`` answers when it refuses, against what its
OpenAPI document declares: a client generated from that document (the
frontend's types among them) knows every code the route sends. A 422 is
FastAPI's ``HTTPValidationError`` in every route's document, whatever its
code, so only the other statuses are compared.
Every test runs on a SQLite file and, with ``INATOR_TEST_POSTGRES_URL``, on
its own PostgreSQL database."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.things_support import member

pytestmark = pytest.mark.asyncio


def _declared(status: int) -> set[str]:
    """Every error code the route's document gives for ``status``."""

    from app.main import app

    found: set[str] = set()

    def walk(node) -> None:
        if isinstance(node, dict):
            code = node.get("properties", {}).get("code") if "properties" in node else None
            if isinstance(code, dict):
                found.update(code.get("enum", ()))
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    document = app.openapi()
    response = document["paths"]["/api/things/{thing_id}"]["patch"]["responses"][str(status)]
    walk(response)
    return found


async def test_each_refusal_of_a_thing_edit_is_one_its_contract_declares(api_database) -> None:
    alice = await member(api_database, "alice")
    gpu = await alice.ok(
        "POST",
        "/api/classes",
        {
            "name": "GPU",
            "fields": [
                {"name": "VRAM", "type": "number"},
                {"name": "Driver page", "type": "url"},
            ],
        },
    )
    vram, page = (field["id"] for field in gpu["fields"])
    card = await alice.thing("RTX", class_ids=[gpu["id"]])
    lamp = await alice.thing("Lamp")
    path = f"/api/things/{card['id']}"

    refusals = [
        {"add_class_ids": [str(uuid4())]},
        {"remove_class_ids": [str(uuid4())]},
        {"field_values": [{"field_id": vram, "value": "sixteen"}]},
        {"field_values": [{"field_id": page, "value": "ftp://example.org"}]},
    ]
    answered = []
    for payload in refusals:
        status, body, _ = await alice.call("PATCH", path, payload)
        answered.append((status, body["detail"]["code"]))
    status, body, _ = await alice.call(
        "PATCH", f"/api/things/{lamp['id']}", {"field_values": [{"field_id": vram, "value": "8"}]}
    )
    answered.append((status, body["detail"]["code"]))

    assert [code for _status, code in answered] == [
        "class.not_found",
        "class.not_found",
        "thing.invalid_number",
        "thing.invalid_url",
        "thing.field_not_applicable",
    ]
    for status, code in answered:
        if status != 422:
            assert code in _declared(status), (status, code)
