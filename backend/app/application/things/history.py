"""Rows of a Thing's history."""

from __future__ import annotations

from uuid import UUID

from app.application.things import presenters
from db.models import ThingEvent


def event(
    workspace_id: UUID,
    thing_id: UUID,
    event_type: str,
    payload: dict,
    save_id: UUID | None = None,
) -> ThingEvent:
    return ThingEvent(
        workspace_id=workspace_id,
        thing_id=thing_id,
        event_type=event_type,
        payload=presenters.json_value(payload),
        save_id=save_id,
    )
