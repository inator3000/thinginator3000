"""An account's time zone, as its pages read it: the one chosen in
Preferences, else the one its browser reported (Auto). One rule for the
maintenance digest and for a search's ``today``."""

from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


def zone_name(chosen: str | None, detected: str | None, default: str) -> str:
    """The zone the account chose, else the one its browser reported, else
    ``default``; a name this server cannot read is passed over."""

    for name in (chosen, detected):
        if name:
            try:
                ZoneInfo(name)
            except ZoneInfoNotFoundError, ValueError:
                continue
            return name
    return default
