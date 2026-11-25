"""Request and response schemas of a workspace's settings."""

from __future__ import annotations

from inator_backend_kit import StrictRequestModel, StrictResponseModel

from app.contracts.classes import ClassRefOut
from app.contracts.things import CurrencyCode
from app.contracts.workspaces import WarrantyWindowDays


class WorkspaceSettingsOut(StrictResponseModel):
    # ISO 4217: new Things, maintenance costs and imports use it when they
    # name no currency. Prices are never converted between currencies.
    default_currency: str
    # A warranty ends soon (amber, on the dashboard) this many days before its
    # end; an ended one stays on the dashboard this many days after it.
    warranty_soon_days: int
    warranty_ended_days: int
    # The query the Things page lays its search box over (owners and editors
    # change it: PUT /api/workspaces/{id}/default-search).
    default_search: str
    # Default classes for new things: every new Thing (not a place) gets them,
    # in this order, unless the request that makes it names its classes (the
    # Add form starts with them picked; owners and editors change them:
    # PUT /api/workspaces/{id}/default-classes).
    default_classes: list[ClassRefOut]


class WorkspaceSettingsIn(StrictRequestModel):
    default_currency: CurrencyCode
    # Left out: unchanged.
    warranty_soon_days: WarrantyWindowDays | None = None
    warranty_ended_days: WarrantyWindowDays | None = None


__all__ = ["WorkspaceSettingsIn", "WorkspaceSettingsOut"]
