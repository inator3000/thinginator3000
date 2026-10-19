"""Small synthetic Homebox collection exports (schema version 1), built in memory."""

from __future__ import annotations

import io
import json
import zipfile
from uuid import uuid4

from tests.app_http import app_request_raw

ZERO = "0001-01-01T00:00:00Z"
LOCATION_TYPE = "11111111-1111-4111-8111-111111111111"
ITEM_TYPE = "22222222-2222-4222-8222-222222222222"
TYPES = [
    {"id": LOCATION_TYPE, "name": "global.location", "is_location": 1},
    {"id": ITEM_TYPE, "name": "global.item", "is_location": 0},
]


def new_id() -> str:
    return str(uuid4())


def entity(name: str, *, parent: str | None = None, place: bool = False, **fields) -> dict:
    """An entity row as Homebox 0.27 exports it: zero dates, empty strings."""

    row = {
        "id": new_id(),
        "name": name,
        "description": "",
        "notes": "",
        "import_ref": "",
        "asset_id": 0,
        "entity_children": parent,
        "entity_location_entities": None,
        "entity_type_entities": LOCATION_TYPE if place else ITEM_TYPE,
        "group_entities": "33333333-3333-4333-8333-333333333333",
        "quantity": 1,
        "insured": 0,
        "archived": 0,
        "lifetime_warranty": 0,
        "sync_child_entity_locations": 0,
        "manufacturer": "",
        "model_number": "",
        "serial_number": "",
        "purchase_date": ZERO,
        "purchase_from": "",
        "purchase_price": 0,
        "warranty_expires": ZERO,
        "warranty_details": "",
        "sold_date": ZERO,
        "sold_to": "",
        "sold_price": 0,
        "sold_notes": "",
        "created_at": "2025-11-18T10:00:00.123456789Z",
        "updated_at": "2025-11-18T10:00:00.123456789Z",
    }
    row.update(fields)
    return row


def attachment(owner: dict, kind: str = "photo", *, title: str = "photo.jpg", primary=0) -> dict:
    return {
        "id": new_id(),
        "entity_attachments": owner["id"],
        "type": kind,
        "primary": primary,
        "title": title,
        # Homebox's own guess, often wrong: the bytes decide.
        "mime_type": "text/plain; charset=utf-8",
        "path": "ignored",
        "attachment_thumbnail": None,
        "created_at": "2025-11-18T10:00:00Z",
        "updated_at": "2025-11-18T10:00:00Z",
    }


def homebox_zip(
    entities: list[dict],
    *,
    attachments: list[dict] | None = None,
    files: dict[str, bytes] | None = None,
    tags: list[dict] | None = None,
    tag_entities: list[dict] | None = None,
    fields: list[dict] | None = None,
    maintenance: list[dict] | None = None,
    types: list[dict] | None = None,
    extra: dict[str, bytes] | None = None,
    manifest: dict | None = None,
) -> bytes:
    """The ZIP: JSON files at the top level, each file at ``attachments/<id>``."""

    documents = {
        "manifest.json": manifest
        or {
            "schemaVersion": 1,
            "exportedAt": "2026-10-19T14:47:37.044080924Z",
            "groupId": "33333333-3333-4333-8333-333333333333",
            "counts": {"entities": len(entities)},
        },
        "entities.json": entities,
        "entity_types.json": TYPES if types is None else types,
        "attachments.json": attachments or [],
        "tags.json": tags or [],
        "tag_entities.json": tag_entities or [],
        "entity_fields.json": fields or [],
        "maintenance_entries.json": maintenance or [],
        "entity_templates.json": [],
        "template_fields.json": [],
        "notifiers.json": [],
    }
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, value in documents.items():
            archive.writestr(name, json.dumps(value))
        for attachment_id, data in (files or {}).items():
            archive.writestr(f"attachments/{attachment_id}", data)
        for name, data in (extra or {}).items():
            archive.writestr(name, data)
    return out.getvalue()


async def upload_export(
    token: str, host: str, data: bytes, name: str = "export.zip", headers: dict | None = None
):
    """POST the ZIP as the body; the status and the JSON answer."""

    status, _headers, response = await app_request_raw(
        "POST",
        f"/api/imports/homebox?name={name}",
        body=data,
        content_type="application/zip",
        headers={"authorization": f"Bearer {token}", **(headers or {})},
        client_host=host,
    )
    return status, (json.loads(response) if response else {})


async def run_queued_import(database) -> bool:
    """What the app's background worker does once: run the next queued import."""

    from app.application.imports import runner
    from app.infrastructure.file_store import get_file_store
    from app.infrastructure.import_archives import get_import_archives
    from app.main import app
    from app.transport.dependencies import get_file_limits, get_import_limits

    def dependency(provider):
        return app.dependency_overrides.get(provider, provider)()

    return await runner.run_next(
        database.session_factory,
        dependency(get_import_archives),
        dependency(get_file_store),
        dependency(get_file_limits),
        dependency(get_import_limits),
    )
