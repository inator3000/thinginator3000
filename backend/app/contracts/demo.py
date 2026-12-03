from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class DemoOut(BaseModel):
    """Whether this instance is a public demo (``THING_DEMO=1``), and then
    when its data is next reset and the shared account to sign in with."""

    enabled: bool
    reset_minutes: int | None = None
    next_reset_at: datetime | None = None
    username: str | None = None
    password: str | None = None
