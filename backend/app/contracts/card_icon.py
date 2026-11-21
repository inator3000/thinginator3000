"""A dashboard card's own icon, by its shape: a name as the ui-kit's icon
registry spells them (``camera``, ``maintenance``, ``rowsView``) or one emoji
(🔧, 🇺🇦, 👨‍👩‍👧, 1️⃣, 🏴󠁧󠁢󠁳󠁣󠁴󠁿). Whether the registry has the name is not checked:
the registry is the kit's and can lose a name, and the app draws the card's
usual icon for one it does not have.

An emoji is one emoji as Unicode builds them (UTS #51): a pictograph with
its variation selector and skin tone, joined to other pictographs by ZWJ; a
black flag with its tag letters; on its own, a flag of two regional
indicators or a keycap. And one a font draws as an emoji: a character emoji
by default or asked to be one (U+FE0F). ``©``, ``™`` and ``↔`` are pictographs
drawn as text, and a joiner after one does not change that.

Every emoji stored here is one the kit's ``isEmoji`` takes, so the card draws
it (``tests/fixtures/kit_is_emoji.json`` holds the kit's answers). The kit
asks less of a cluster (one grapheme with a pictograph and a presentation
in it), so a few it takes are refused here: marks after the emoji (``👍🏻️``,
``⌚́``) or a joiner with nothing after it (``❤️‍``). None of them is an
emoji Unicode lists, and the refusal is a 422 at ``icon``."""

from __future__ import annotations

import re

from app.contracts._emoji_data import EMOJI_PRESENTATION, EXTENDED_PICTOGRAPHIC

# In UTF-16 units, as the app counts them: the longest name is 12, a ZWJ
# family or a tag flag 11–14.
ICON_MAX_LENGTH = 32
_NAME = re.compile(r"[a-z][A-Za-z0-9]{0,31}")

_ZWJ = 0x200D
_VS15, _VS16 = 0xFE0E, 0xFE0F
_KEYCAP = 0x20E3
_BLACK_FLAG = 0x1F3F4
_TAG_END = 0xE007F


def _within(code: int, ranges: tuple[tuple[int, int], ...]) -> bool:
    return any(start <= code <= end for start, end in ranges)


def _regional(code: int) -> bool:
    return 0x1F1E6 <= code <= 0x1F1FF


def _skin_tone(code: int) -> bool:
    return 0x1F3FB <= code <= 0x1F3FF


def _presented(code: int) -> bool:
    """Drawn as an emoji: by default, or asked to be (U+FE0F)."""

    return code == _VS16 or _within(code, EMOJI_PRESENTATION)


def _alone(codes: list[int]) -> bool:
    """A flag of two regional indicators or a keycap: emoji only as the whole value."""

    if len(codes) == 2 and all(_regional(code) for code in codes):
        return True
    if not codes or chr(codes[0]) not in "0123456789#*":
        return False
    rest = codes[1:]
    return rest in ([_KEYCAP], [_VS16, _KEYCAP])


def _element(codes: list[int], at: int) -> int | None:
    """Where the pictograph element starting at ``at`` ends, or None: it is none."""

    end = len(codes)
    code = codes[at]
    if not _within(code, EXTENDED_PICTOGRAPHIC):
        return None
    at += 1
    if code == _BLACK_FLAG and at < end and 0xE0020 <= codes[at] <= 0xE007E:
        while at < end and 0xE0020 <= codes[at] <= 0xE007E:
            at += 1
        return at + 1 if at < end and codes[at] == _TAG_END else None
    if at < end and codes[at] in (_VS15, _VS16):
        at += 1
    if at < end and _skin_tone(codes[at]):
        at += 1
    return at


def is_emoji(text: str) -> bool:
    """One emoji drawn as one, however many code points it is built of."""

    codes = [ord(char) for char in text]
    if _alone(codes):
        return True
    at = 0
    while True:
        if at >= len(codes):
            return False
        ended = _element(codes, at)
        if ended is None:
            return False
        if ended == len(codes):
            return any(_presented(code) for code in codes)
        if codes[ended] != _ZWJ:
            return False
        at = ended + 1


def is_card_icon(text: str) -> bool:
    """A registry-shaped name or one emoji, at most ``ICON_MAX_LENGTH`` UTF-16 units."""

    if len(text.encode("utf-16-le")) // 2 > ICON_MAX_LENGTH:
        return False
    return bool(_NAME.fullmatch(text)) or is_emoji(text)
