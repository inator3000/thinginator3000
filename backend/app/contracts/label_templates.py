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
    # What the print dialog starts with for each label size it names
    # (``12x40``): ``builtin:<id>`` (``builtin:qr-code``) or a template's id.
    # A size not named starts with ``builtin:qr-code``.
    defaults: dict[str, str]


class LabelTemplateDefaultIn(StrictRequestModel):
    # ``12x40``.
    size: str = Field(max_length=16)
    # ``builtin:<id>``, a template's id (one drawn for this size), or null for
    # ``builtin:qr-code``.
    template: str | None = Field(default=None, max_length=64)


__all__ = ["LabelTemplateDefaultIn", "LabelTemplateIn", "LabelTemplateOut", "LabelTemplatesOut"]
