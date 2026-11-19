"""Page cursors whose values a database can bind.

The cursors are not signed, so a client can rewrite the values in one. The
kit's codec checks each value's type, not whether a database takes it: a
string with NUL or a lone surrogate half, or a time whose UTC instant is
outside years 1 to 9999, reached PostgreSQL and answered 500. Here they are a
cursor this listing did not give (``CursorShapeMismatch``, 400), like any
other edited one. A whole number is bounded by its key's column, which only
the listing knows (``INTEGER_RANGE`` for an ``Integer`` one).
"""

from __future__ import annotations

from datetime import datetime

from inator_backend_kit import require_bounded_datetime, validate_storable_text
from inator_backend_kit.pagination import (
    CursorCodec,
    CursorQuery,
    CursorShapeMismatch,
    CursorValue,
)

# What an ``Integer`` column holds on PostgreSQL.
INTEGER_RANGE = range(-(2**31), 2**31)


def _bindable(value: CursorValue) -> CursorValue:
    try:
        if isinstance(value, str):
            return validate_storable_text(value)
        if isinstance(value, datetime):
            return require_bounded_datetime(value)
    except ValueError:
        raise CursorShapeMismatch("Cursor value is out of range") from None
    return value


class BindableCursorCodec(CursorCodec):
    """A ``CursorCodec`` whose decoded text and times a database can bind."""

    def decode(self, cursor: str, *, query: CursorQuery | None = None) -> tuple[CursorValue, ...]:
        return tuple(_bindable(value) for value in super().decode(cursor, query=query))


__all__ = ["INTEGER_RANGE", "BindableCursorCodec"]
