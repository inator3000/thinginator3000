"""Web links: a ``url`` class field's value and a Thing's built-in Link.

The page shows one as a link that opens in a new tab, so only ``http`` and
``https`` with a host are taken: a ``javascript:`` or ``data:`` value would
run in the app's origin when clicked, a ``file:`` one leads nowhere.
"""

from __future__ import annotations

from typing import Annotated
from urllib.parse import urlsplit

from inator_backend_kit import bounded_string, normalize_optional_string
from pydantic import AfterValidator, BeforeValidator

# What browsers and servers handle everywhere; a longer address is pasted by mistake.
LINK_MAX_LENGTH = 2000
LINK_SCHEMES = ("http", "https")


def web_link(text: str) -> str | None:
    """``text`` without the spaces around it when it is an ``http(s)`` address
    with a host and nothing a browser would read otherwise; ``None`` if not."""

    link = text.strip()
    if not link or len(link) > LINK_MAX_LENGTH:
        return None
    # Whitespace or a control character inside: two words, or a paste gone
    # wrong; a lone surrogate (JSON may carry one) is no text at all.
    if any(
        char.isspace() or ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF
        for char in link
    ):
        return None
    try:
        parts = urlsplit(link)
        # A port that is not a number raises here.
        _ = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in LINK_SCHEMES or not parts.hostname:
        return None
    return link


def _checked(value: str) -> str:
    link = web_link(value)
    if link is None:
        raise ValueError(
            f"must be an http:// or https:// address of at most {LINK_MAX_LENGTH} characters"
        )
    return link


def _blank_to_none(value: object) -> object:
    return normalize_optional_string(value) if isinstance(value, str) else value


Link = Annotated[
    str,
    bounded_string(max_length=LINK_MAX_LENGTH, single_line=True),
    AfterValidator(_checked),
]
OptionalLink = Annotated[Link | None, BeforeValidator(_blank_to_none)]
