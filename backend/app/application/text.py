"""Text a value shown as one line can hold."""

from __future__ import annotations

import re
import unicodedata

# A run of whitespace holding a line break or a tab.
_BREAK_RUN = re.compile(r"\s*[\t\n\v\f\r\x85\u2028\u2029]\s*")


def one_line(text: str) -> str:
    """``text`` as one line, what a one-line field accepts (``single_line``):
    line breaks and tabs become a space, other control characters go."""

    joined = _BREAK_RUN.sub(" ", text)
    return "".join(char for char in joined if unicodedata.category(char) != "Cc")
