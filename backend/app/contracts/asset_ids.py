"""Asset ids as Homebox writes and reads them, so its printed labels keep working.

Homebox (``backend/internal/data/repo/asset_id_type.go``) shows the number
zero-padded to six digits, a dash after the first three: ``1`` is ``000-001``.
A longer number keeps every digit, the dash still after the first three
(``1234567`` is ``123-4567``). Reading, it drops quotes and dashes and takes
what is left as an integer, so ``000-001``, ``000001`` and ``1`` are the same
asset; zero or less means none.
"""

from __future__ import annotations

import re

# The column is a PostgreSQL ``integer``.
MAX_ASSET_ID = 2_147_483_647

# Go's ``strconv.Atoi``: an optional sign (dashes are already gone), then digits.
_DIGITS = re.compile(r"\+?[0-9]+")


def asset_label(asset_id: int | None) -> str | None:
    if asset_id is None or asset_id <= 0:
        return None
    digits = f"{asset_id:06d}"
    return f"{digits[:3]}-{digits[3:]}"


def parse_asset_id(text: str) -> int | None:
    """The asset ``text`` names, or ``None`` when it names none."""

    cleaned = text.strip().replace('"', "").replace("-", "")
    if not _DIGITS.fullmatch(cleaned):
        return None
    value = int(cleaned)
    return value if 1 <= value <= MAX_ASSET_ID else None
