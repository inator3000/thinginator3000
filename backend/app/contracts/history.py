"""A Thing's History: its history entries and its done maintenance, one feed."""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from inator_backend_kit import StrictResponseModel

from app.contracts.maintenance import MaintenanceOut

# ``maintenance``: the done maintenance entries and the history entries about
# maintenance (planned, skipped, repeats, changed, removed). ``changes``: the
# rest, what happened to the Thing itself.
HistoryKind = Literal["all", "maintenance", "changes"]

# The ``event_type`` of a done maintenance entry standing in the feed.
MAINTENANCE_RECORD = "maintenance_record"


class ThingEventOut(StrictResponseModel):
    """A history entry, or a done maintenance entry (``event_type``
    ``maintenance_record``, the entry in ``maintenance``, ``id`` its id)."""

    id: UUID
    thing_id: UUID
    event_type: str
    # Empty for a done maintenance entry.
    payload: dict
    # The field edits one save wrote share it (History shows them as one entry);
    # null on other entries and on those older than it.
    save_id: UUID | None
    created_by_id: UUID | None
    # Where the entry stands in the feed. A done maintenance entry stands
    # where the history entry that recorded it done stood, held within the
    # day it was done (UTC, from 14 hours before its midnight): one logged for
    # a past day stands at its end, as does one logged west of UTC on its day
    # after UTC midnight.
    created_at: datetime
    # Of the Things the entry names (the one it was put in, came from or went
    # to, was duplicated or split from, went with, installed, took out or
    # deleted; a ``slot_changed`` entry's ``from``/``to`` ``parent``), those
    # still in the workspace: History links these and leaves a deleted one
    # plain text.
    linkable_thing_ids: list[UUID]
    # Of the class the entry names (``class_applied``, ``class_removed``,
    # ``class_fields_removed``), the one still in the workspace: History links
    # it to the class's page.
    linkable_class_ids: list[UUID]
    # The done maintenance entry; null on a history entry. It is edited and
    # deleted through the Thing's maintenance routes.
    maintenance: MaintenanceOut | None


class ThingEventPageOut(StrictResponseModel):
    items: list[ThingEventOut]
    next_cursor: str | None
    has_more: bool
