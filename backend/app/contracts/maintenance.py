"""Request and response schemas of a Thing's maintenance entries."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from inator_backend_kit import BoundedDate, StrictRequestModel, StrictResponseModel
from pydantic import field_validator

from app.contracts.things import CurrencyCode, OptionalNotes, Price, ThingName

# Entries one Thing holds; an import (Homebox or Thinginator export) keeps the first ones.
MAINTENANCE_MAX = 500


class _MaintenanceFields(StrictRequestModel):
    notes: OptionalNotes = None
    # A cost without a currency is in the workspace's default currency.
    cost: Price | None = None
    currency: CurrencyCode | None = None
    scheduled_on: BoundedDate | None = None
    # Empty: planned. A day: done on that day.
    done_on: BoundedDate | None = None


class MaintenanceIn(_MaintenanceFields):
    title: ThingName


class MaintenancePatch(_MaintenanceFields):
    """Only the fields sent change; ``null`` clears an optional one (a cleared
    ``done_on`` makes the entry planned again)."""

    title: ThingName | None = None

    @field_validator("title")
    @classmethod
    def _title_is_not_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("cannot be null")
        return value


class MaintenanceOut(StrictResponseModel):
    id: UUID
    thing_id: UUID
    title: str
    notes: str | None
    cost: Decimal | None
    currency: str | None
    scheduled_on: date | None
    done_on: date | None
    created_at: datetime
    updated_at: datetime


class MaintenanceSpentOut(StrictResponseModel):
    currency: str
    total: Decimal
    # Done entries with a cost in this currency.
    entries: int


class MaintenanceListOut(StrictResponseModel):
    # Planned entries first, the soonest day first (undated ones after them);
    # then the done ones, the latest first.
    items: list[MaintenanceOut]
    # What the done entries cost, one total per currency, the workspace's
    # default first: never converted, never part of what the Things cost.
    spent: list[MaintenanceSpentOut]
    # Entries one Thing can hold.
    limit: int


class MaintenanceDeletedOut(StrictResponseModel):
    ok: bool
