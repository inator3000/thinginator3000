"""What a class field's value is, by its type: read from what a person (or an
import) wrote, and the text it is stored and shown as.

One reading for every way a value comes in: a Thing's form, a bulk edit, a
default typed in the class editor, a field following another, a type change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import UUID

from app.application import errors
from app.contracts.links import web_link
from db.models import ClassField

MAX_NUMBER = Decimal("1e18")
# What a number field keeps (``number_value``, ``Numeric(24, 6)``).
DECIMALS = 6
_STEP = Decimal(1).scaleb(-DECIMALS)

# A date field's value as written and stored: a day, no time.
_ISO_DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
# How a yes/no field reads its answer, in any case; stored as ``true``/``false``.
BOOLEAN_WORDS = {"true": True, "yes": True, "false": False, "no": False}


@dataclass(frozen=True)
class FieldShape:
    """What reading a value needs of a field: a field as a save will leave it."""

    id: UUID
    name: str
    field_type: str
    options: list[str] | None = None


FieldLike = ClassField | FieldShape


@dataclass(frozen=True)
class Value:
    """A value as a field stores it: its text (a number's without trailing zeros)."""

    text: str
    number: Decimal | None = None


def number_text(value: Decimal) -> str:
    """``32``, ``2.5``: a stored number without its trailing zeros."""

    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def parse_number(item: FieldLike, text: str) -> Decimal:
    try:
        written = Decimal(text.strip().replace(",", "."))
        if not written.is_finite():
            raise InvalidOperation
        # Past the context's 28 digits quantize itself refuses.
        number = written.quantize(_STEP)
    except InvalidOperation:
        raise errors.invalid_number(item.name, item.id) from None
    if number != written:
        # 2.50000000 is 2.5; 0.0000001 would be stored as 0.
        raise errors.number_too_fine(item.name, item.id, DECIMALS)
    if not number.is_finite() or abs(number) >= MAX_NUMBER:
        raise errors.invalid_number(item.name, item.id)
    return number


def iso_day(text: str) -> str | None:
    """``2026-11-29`` if ``text`` is that day (a real one), else ``None``."""

    text = text.strip()
    if not _ISO_DAY.fullmatch(text):
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def boolean_text(text: str) -> str | None:
    """``true`` or ``false`` for yes/no/true/false in any case, else ``None``."""

    answer = BOOLEAN_WORDS.get(text.strip().casefold())
    return None if answer is None else ("true" if answer else "false")


def option_of(options: list[str] | None, text: str) -> str | None:
    """The option ``text`` names, in any case, as the list spells it."""

    wanted = text.strip().casefold()
    return next((option for option in options or () if option.casefold() == wanted), None)


def read(item: FieldLike, text: str) -> Value:
    """``text`` as a value of ``item`` (not a slot); a value it cannot hold is
    refused with the error a Thing's form shows beside the field."""

    text = text.strip()
    kind = item.field_type
    if kind == "number":
        number = parse_number(item, text)
        return Value(number_text(number), number)
    if kind == "url":
        link = web_link(text)
        if link is None:
            raise errors.invalid_url(item.name, item.id)
        return Value(link)
    if kind == "date":
        day = iso_day(text)
        if day is None:
            raise errors.invalid_field_value(item.name, item.id, kind)
        return Value(day)
    if kind == "boolean":
        answer = boolean_text(text)
        if answer is None:
            raise errors.invalid_field_value(item.name, item.id, kind)
        return Value(answer)
    if kind == "choice":
        option = option_of(item.options, text)
        if option is None:
            raise errors.invalid_field_value(item.name, item.id, kind)
        return Value(option)
    return Value(text)


def converted(text: str, old_type: str, item: FieldLike) -> Value | None:
    """A stored value of ``old_type`` as a value of ``item``'s (new) type, or
    ``None`` where it does not read as one: a type change keeps the values
    only when each of them does. A yes/no becomes Yes or No as text."""

    if old_type == "boolean":
        text = "Yes" if text == "true" else "No"
    try:
        return read(item, text)
    except errors.InvalidInputError:
        return None
