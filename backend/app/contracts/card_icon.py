"""A dashboard card's own icon, by its shape: a name as the ui-kit's icon
registry spells them (``camera``, ``maintenance``, ``rowsView``) or one emoji
(🔧, 🇺🇦, 👨‍👩‍👧, 1️⃣, 🏴󠁧󠁢󠁳󠁣󠁴󠁿). Whether the registry has the name is not checked:
the registry is the kit's and can lose a name, and the app draws the card's
usual icon for one it does not have.

An emoji is one emoji as Unicode builds them (UTS #51): a pictograph with
its variation selector and skin tone, joined to others by ZWJ; a flag of two
regional indicators; a keycap; a black flag with its tag letters. And one a
font draws as an emoji, as the kit's ``isEmoji`` asks: a character emoji by
default or asked to be one (U+FE0F). ``©``, ``™`` and ``↔`` are pictographs
drawn as text, and a joiner after one does not change that; the app would
draw the card's usual icon for them."""

from __future__ import annotations

import re

# In UTF-16 units, as the app counts them: the longest name is 12, a ZWJ
# family or a tag flag 11–14.
ICON_MAX_LENGTH = 32
_NAME = re.compile(r"[a-z][A-Za-z0-9]{0,31}")

_ZWJ = 0x200D
_VS15, _VS16 = 0xFE0E, 0xFE0F
_KEYCAP = 0x20E3
_BLACK_FLAG = 0x1F3F4
_TAG_END = 0xE007F
# Extended_Pictographic in the BMP (emoji-data); above it, the planes'
# pictographs as one span, less what is no pictograph there.
_BMP_PICTOGRAPHS = (
    (0x00A9, 0x00A9), (0x00AE, 0x00AE), (0x203C, 0x203C), (0x2049, 0x2049),
    (0x2122, 0x2122), (0x2139, 0x2139), (0x2194, 0x2199), (0x21A9, 0x21AA),
    (0x231A, 0x231B), (0x2328, 0x2328), (0x2388, 0x2388), (0x23CF, 0x23CF),
    (0x23E9, 0x23F3), (0x23F8, 0x23FA), (0x24C2, 0x24C2), (0x25AA, 0x25AB),
    (0x25B6, 0x25B6), (0x25C0, 0x25C0), (0x25FB, 0x25FE), (0x2600, 0x27BF),
    (0x2934, 0x2935), (0x2B05, 0x2B07), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50),
    (0x2B55, 0x2B55), (0x3030, 0x3030), (0x303D, 0x303D), (0x3297, 0x3297),
    (0x3299, 0x3299),
)  # fmt: skip
# Emoji_Presentation (emoji-data, Unicode 17, as the kit reads it in Node).
_PRESENTATION = (
    (0x231A, 0x231B), (0x23E9, 0x23EC), (0x23F0, 0x23F0), (0x23F3, 0x23F3),
    (0x25FD, 0x25FE), (0x2614, 0x2615), (0x2648, 0x2653), (0x267F, 0x267F),
    (0x2693, 0x2693), (0x26A1, 0x26A1), (0x26AA, 0x26AB), (0x26BD, 0x26BE),
    (0x26C4, 0x26C5), (0x26CE, 0x26CE), (0x26D4, 0x26D4), (0x26EA, 0x26EA),
    (0x26F2, 0x26F3), (0x26F5, 0x26F5), (0x26FA, 0x26FA), (0x26FD, 0x26FD),
    (0x2705, 0x2705), (0x270A, 0x270B), (0x2728, 0x2728), (0x274C, 0x274C),
    (0x274E, 0x274E), (0x2753, 0x2755), (0x2757, 0x2757), (0x2795, 0x2797),
    (0x27B0, 0x27B0), (0x27BF, 0x27BF), (0x2B1B, 0x2B1C), (0x2B50, 0x2B50),
    (0x2B55, 0x2B55), (0x1F004, 0x1F004), (0x1F0CF, 0x1F0CF), (0x1F18E, 0x1F18E),
    (0x1F191, 0x1F19A), (0x1F1E6, 0x1F1FF), (0x1F201, 0x1F201), (0x1F21A, 0x1F21A),
    (0x1F22F, 0x1F22F), (0x1F232, 0x1F236), (0x1F238, 0x1F23A), (0x1F250, 0x1F251),
    (0x1F300, 0x1F320), (0x1F32D, 0x1F335), (0x1F337, 0x1F37C), (0x1F37E, 0x1F393),
    (0x1F3A0, 0x1F3CA), (0x1F3CF, 0x1F3D3), (0x1F3E0, 0x1F3F0), (0x1F3F4, 0x1F3F4),
    (0x1F3F8, 0x1F43E), (0x1F440, 0x1F440), (0x1F442, 0x1F4FC), (0x1F4FF, 0x1F53D),
    (0x1F54B, 0x1F54E), (0x1F550, 0x1F567), (0x1F57A, 0x1F57A), (0x1F595, 0x1F596),
    (0x1F5A4, 0x1F5A4), (0x1F5FB, 0x1F64F), (0x1F680, 0x1F6C5), (0x1F6CC, 0x1F6CC),
    (0x1F6D0, 0x1F6D2), (0x1F6D5, 0x1F6D8), (0x1F6DC, 0x1F6DF), (0x1F6EB, 0x1F6EC),
    (0x1F6F4, 0x1F6FC), (0x1F7E0, 0x1F7EB), (0x1F7F0, 0x1F7F0), (0x1F90C, 0x1F93A),
    (0x1F93C, 0x1F945), (0x1F947, 0x1F9FF), (0x1FA70, 0x1FA7C), (0x1FA80, 0x1FA8A),
    (0x1FA8E, 0x1FAC6), (0x1FAC8, 0x1FAC8), (0x1FACD, 0x1FADC), (0x1FADF, 0x1FAEA),
    (0x1FAEF, 0x1FAF8),
)  # fmt: skip


def _presented(code: int) -> bool:
    """Drawn as an emoji: by default, or asked to be (U+FE0F); a keycap is."""

    if code in (_VS16, _KEYCAP):
        return True
    return any(start <= code <= end for start, end in _PRESENTATION)


def _regional(code: int) -> bool:
    return 0x1F1E6 <= code <= 0x1F1FF


def _skin_tone(code: int) -> bool:
    return 0x1F3FB <= code <= 0x1F3FF


def _pictograph(code: int) -> bool:
    if 0x1F000 <= code <= 0x1FFFD:
        return not (_regional(code) or _skin_tone(code))
    return any(start <= code <= end for start, end in _BMP_PICTOGRAPHS)


def _element(codes: list[int], at: int) -> int | None:
    """Where the emoji element starting at ``at`` ends, or None: it is none."""

    end = len(codes)
    code = codes[at]
    if _regional(code):
        return at + 2 if at + 1 < end and _regional(codes[at + 1]) else None
    if chr(code) in "0123456789#*":
        at += 1
        if at < end and codes[at] == _VS16:
            at += 1
        return at + 1 if at < end and codes[at] == _KEYCAP else None
    if not _pictograph(code):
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
