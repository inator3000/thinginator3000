"""Request and response schemas of a Thing's purchases."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from inator_backend_kit import BoundedDate, StrictRequestModel, StrictResponseModel
from pydantic import Field, model_validator

from app.contracts.things import (
    QUANTITY_MAX,
    CurrencyCode,
    OptionalLink,
    OptionalText200,
    Price,
)

# Purchases one Thing holds.
PURCHASE_MAX = 1000
# How many one purchase bought: one at least (a Thing's own quantity may be 0).
PurchaseQuantity = Annotated[int, Field(ge=1, le=QUANTITY_MAX)]


class _PurchaseFields(StrictRequestModel):
    purchased_at: BoundedDate | None = None
    vendor: OptionalText200 = None
    # Where it was bought online: an ``http://`` or ``https://`` address.
    link: OptionalLink = None
    # One of the Thing's documents (a receipt, an invoice).
    receipt_file_id: UUID | None = None


class PurchaseIn(_PurchaseFields):
    """A purchase: what it cost as ``total`` (all of them together) or as
    ``unit_price`` (one of them), never both; the other one follows. A price
    without a currency is in the Thing's currency, else the workspace's."""

    quantity: PurchaseQuantity = 1
    total: Price | None = None
    unit_price: Price | None = None
    currency: CurrencyCode | None = None
    # Adds ``quantity`` to the Thing's own quantity, in the same save.
    # Left out: yes when the Thing has a purchase already (one more of it
    # bought), no for its first one (the Thing's quantity counts it already).
    add_to_stock: bool | None = None

    @model_validator(mode="after")
    def _one_price(self) -> PurchaseIn:
        if self.total is not None and self.unit_price is not None:
            raise ValueError("Send either total or unit_price, not both")
        return self


class PurchasePatch(_PurchaseFields):
    """Fields sent replace the purchase's; ``null`` clears one. A price sent as
    ``unit_price`` is times the (new) quantity. Its quantity changes the
    purchase only, never the Thing's quantity: that is the stock, set apart."""

    quantity: PurchaseQuantity | None = None
    total: Price | None = None
    unit_price: Price | None = None
    currency: CurrencyCode | None = None

    @model_validator(mode="after")
    def _one_price(self) -> PurchasePatch:
        if "total" in self.model_fields_set and "unit_price" in self.model_fields_set:
            raise ValueError("Send either total or unit_price, not both")
        if "quantity" in self.model_fields_set and self.quantity is None:
            raise ValueError("A purchase has a quantity")
        return self


class PurchaseOut(StrictResponseModel):
    id: UUID
    purchased_at: date | None
    vendor: str | None
    link: str | None
    quantity: int
    total: Decimal | None
    # ``total / quantity``, to the cent.
    unit_price: Decimal | None
    currency: str | None
    receipt_file_id: UUID | None
    # The receipt's name, as the Thing's documents show it.
    receipt_name: str | None
    created_at: datetime


class PurchaseCheapestOut(StrictResponseModel):
    purchase_id: UUID
    vendor: str | None
    unit_price: Decimal


class PurchaseStatsOut(StrictResponseModel):
    """The priced purchases in one currency: never mixed with another."""

    currency: str
    purchases: int
    # All of them together over how many were bought, to the cent.
    average_unit_price: Decimal
    cheapest: PurchaseCheapestOut


class PurchaseListOut(StrictResponseModel):
    # The latest first: by day (one with none last), then the newest recorded.
    items: list[PurchaseOut]
    # One line per currency, the latest purchase's first.
    stats: list[PurchaseStatsOut]


class PurchaseSavedOut(StrictResponseModel):
    purchase: PurchaseOut
    # The Thing's quantity after the save.
    thing_quantity: int


class PurchaseDeletedOut(StrictResponseModel):
    id: UUID
