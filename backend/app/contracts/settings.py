"""Request and response schemas of a workspace's settings."""

from __future__ import annotations

from inator_backend_kit import StrictRequestModel, StrictResponseModel

from app.contracts.things import CurrencyCode


class WorkspaceSettingsOut(StrictResponseModel):
    # ISO 4217: new Things, maintenance costs and imports use it when they
    # name no currency. Prices are never converted between currencies.
    default_currency: str


class WorkspaceSettingsIn(StrictRequestModel):
    default_currency: CurrencyCode


__all__ = ["WorkspaceSettingsIn", "WorkspaceSettingsOut"]
