"""Scan several, kept on the server: the Things a member gathers on the Scan page."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel

from app.contracts.bulk import BulkIds
from app.contracts.things import ThingListItemOut


class ScanSessionItemOut(StrictResponseModel):
    # The Thing as the Things list shows it (no class fields).
    thing: ThingListItemOut
    added_at: datetime


class ScanSessionOut(StrictResponseModel):
    # Newest first, each Thing once.
    items: list[ScanSessionItemOut]
    # 24 hours after its last change it is over; ``null`` while it holds nothing.
    expires_at: datetime | None


class ScanSessionItemIn(StrictRequestModel):
    thing_id: UUID


class ScanSessionAddOut(StrictResponseModel):
    # ``false``: it was in it already, and keeps its place.
    added: bool
    session: ScanSessionOut


class ScanSessionRemoveIn(StrictRequestModel):
    """The Things an action on the selection was done to; one it does not
    hold is no matter."""

    thing_ids: BulkIds
