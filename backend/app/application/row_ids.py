"""When a row was written, read from its id.

Rows are named by a UUIDv7: its first 48 bits are the Unix time, in
milliseconds, at which the server made it. Unlike a ``created_at``, which a
migration, a split or an import may carry over from an older row, it always
says when this row came to be.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID

_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def made_at(row_id: UUID) -> datetime | None:
    """None for an id that is no UUIDv7."""

    if row_id.version != 7:
        return None
    return _EPOCH + timedelta(milliseconds=row_id.int >> 80)
