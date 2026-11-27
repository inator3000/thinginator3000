"""Request and response schemas of a workspace's label templates."""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from inator_backend_kit import StrictRequestModel, StrictResponseModel
from pydantic import Field


class LabelTemplateIn(StrictRequestModel):
    # The template as the editor reads it from its YAML: ``name``, ``size``
    # (``12x40``) and ``items`` (app/application/label_templates/definition.py).
    definition: dict[str, Any]


class LabelTemplateOut(StrictResponseModel):
    id: UUID
    name: str
    # The label it is drawn for, across × along the tape in mm: ``12x40``.
    size: str
    definition: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class LabelTemplatesOut(StrictResponseModel):
    # By name.
    items: list[LabelTemplateOut]
    # What a print starts with, the template last picked for it: for each
    # label size it names (``12x40``) or sheet stock (``sheet:a4-3x8``),
    # ``builtin:<id>`` (``builtin:qr-code``) or a template's id. A size not
    # named starts with ``builtin:qr-code``, a stock with ``builtin:qr-name-code``.
    defaults: dict[str, str]


class LabelTemplateDefaultIn(StrictRequestModel):
    # ``12x40``, or a sheet's label stock as ``sheet:a4-3x8``.
    size: str = Field(max_length=16)
    # ``builtin:<id>``, a template's id (for a label size, one drawn for it),
    # or null for the built-in one it starts with.
    template: str | None = Field(default=None, max_length=64)


__all__ = ["LabelTemplateDefaultIn", "LabelTemplateIn", "LabelTemplateOut", "LabelTemplatesOut"]
