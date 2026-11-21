"""A card icon the server keeps as an emoji is one the ui-kit draws as an
emoji: the kit's ``isEmoji`` answers (``fixtures/kit_is_emoji.json``, written
by ``fixtures/kit_is_emoji.mjs`` from the pinned kit) are the reference. A
stored value the kit would not draw shows the card's usual icon instead, so
the server refuses it with a 422 rather than keep it."""

from __future__ import annotations

import json
from pathlib import Path

from app.contracts.card_icon import is_card_icon

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "kit_is_emoji.json").read_text("utf-8"))


def _shown(text: str) -> str:
    return text.encode("unicode_escape").decode()


def test_every_emoji_the_server_keeps_is_one_the_kit_draws() -> None:
    kept_but_not_drawn = [
        _shown(text)
        for text, kit_draws in FIXTURE["cases"]
        if not text.isascii() and is_card_icon(text) and not kit_draws
    ]
    assert kept_but_not_drawn == [], f"ui-kit {FIXTURE['kit']} draws these as text or as two"


def test_the_emoji_unicode_lists_are_kept_as_the_kit_draws_them() -> None:
    cases = dict(FIXTURE["cases"])
    listed = ["🔧", "🇺🇦", "👨‍👩‍👧", "1️⃣", "1⃣", "#️⃣", "❤️", "👍🏽", "🏴󠁧󠁢󠁳󠁣󠁴󠁿", "🏳️‍🌈", "❤️‍🔥", "⌚", "©️"]
    assert [_shown(text) for text in listed if not cases[text]] == [], "the kit draws each"
    assert [_shown(text) for text in listed if not is_card_icon(text)] == []
