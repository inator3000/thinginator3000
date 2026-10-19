from __future__ import annotations

from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.things import tree
from db.models import Thing, ThingEvent


def ref(thing: Thing | None) -> dict | None:
    if thing is None:
        return None
    return {"id": thing.id, "name": thing.name, "is_place": thing.is_place}


def _summary(thing: Thing, path: list[Thing], children_count: int) -> dict:
    return {
        "id": thing.id,
        "parent_id": thing.parent_id,
        "name": thing.name,
        "is_place": thing.is_place,
        "status": thing.status,
        "quantity": thing.quantity,
        "manufacturer": thing.manufacturer,
        "model": thing.model,
        "purchased_at": thing.purchased_at,
        "price": thing.price,
        "currency": thing.currency,
        "warranty_until": thing.warranty_until,
        "tags": [tag.name for tag in thing.tags],
        "path": [ref(ancestor) for ancestor in path],
        "children_count": children_count,
        "created_at": thing.created_at,
        "updated_at": thing.updated_at,
    }


async def summaries(db: AsyncSession, workspace_id: UUID, things: list[Thing]) -> list[dict]:
    """List items: each Thing with its path and how many Things it holds."""

    ids = [thing.id for thing in things]
    thing_paths = await tree.paths(db, workspace_id, ids)
    counts = await tree.children_counts(db, workspace_id, ids)
    return [_summary(thing, thing_paths[thing.id], counts[thing.id]) for thing in things]


async def detail(db: AsyncSession, workspace_id: UUID, thing: Thing) -> dict:
    (summary,) = await summaries(db, workspace_id, [thing])
    descendants = await tree.descendants_counts(db, workspace_id, [thing.id])
    return {
        **summary,
        "notes": thing.notes,
        "serial_number": thing.serial_number,
        "vendor": thing.vendor,
        "descendants_count": descendants[thing.id],
    }


def event_out(event: ThingEvent) -> dict:
    return {
        "id": event.id,
        "thing_id": event.thing_id,
        "event_type": event.event_type,
        "payload": event.payload,
        "created_by_id": event.created_by_id,
        "created_at": event.created_at,
    }


def json_value(value):
    """An event payload value as JSON keeps it: ids, dates and amounts as text."""

    if isinstance(value, UUID | date | Decimal):
        return str(value) if not isinstance(value, date) else value.isoformat()
    if isinstance(value, dict):
        return {key: json_value(item) for key, item in value.items()}
    if isinstance(value, list | tuple):
        return [json_value(item) for item in value]
    return value
