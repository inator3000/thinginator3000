"""Homebox's tag tree, icons and colours, in the shapes Thinginator's tags take.

A Homebox tag (``tags.json``) names the tag it sits under by id
(``tag_children``, ent's column for the ``children`` edge), and has an icon (one
of the names of Homebox's own short list, ``tag-outline``) and a colour (any
CSS hex, ``#22c55e``), each empty for none. The parent becomes the tag's
parent by name; the icon one of the kit's that draws the same thing, or none
(counted in a warning); the colour the nearest of the app's named colours
(``TagColor``): grey for one with little colour in it, else the nearest hue.
"""

from __future__ import annotations

import colorsys
import re
from collections.abc import Callable

from app.application.imports.reading import str_id
from app.application.things.tags import TagSpec
from db.models import name_key

# Homebox's icon names (``frontend/lib/icons.ts``), each as the kit's icon
# that draws the same thing; one with none here is left out.
ICONS = {
    "tag-outline": "tag",
    "laptop": "laptop",
    "book-open-variant-outline": "book",
    "toolbox-outline": "tools",
    "wrench-outline": "tools",
    "file-cabinet-outline": "folder",
    "power-plug-outline": "power",
    "kitchen-counter-outline": "kitchen",
    "dresser-outline": "storage",
    "sofa-outline": "home",
    "bed-outline": "home",
    "bag-suitcase-outline": "shipping",
}

# The hue (0–360) each named colour is drawn at; grey has none.
_HUES = {
    "red": 0,
    "orange": 28,
    "yellow": 50,
    "green": 135,
    "teal": 175,
    "blue": 215,
    "purple": 275,
    "pink": 325,
}
_HEX = re.compile(r"#?([0-9a-fA-F]{3}|[0-9a-fA-F]{6})")


def tag_icon(value: object) -> str | None:
    """The kit's icon for a Homebox icon name; none for an empty or unknown one."""

    return ICONS.get(value.strip()) if isinstance(value, str) else None


def tag_color(value: object) -> str | None:
    """The named colour nearest a Homebox colour (``#rgb`` or ``#rrggbb``); none
    for an empty one or one that is no hex colour."""

    if not isinstance(value, str):
        return None
    match = _HEX.fullmatch(value.strip())
    if match is None:
        return None
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(digit * 2 for digit in digits)
    red, green, blue = (int(digits[at : at + 2], 16) / 255 for at in (0, 2, 4))
    hue, saturation, value_ = colorsys.rgb_to_hsv(red, green, blue)
    if saturation < 0.2 or value_ < 0.2:
        return "grey"
    degrees = hue * 360
    return min(
        _HUES, key=lambda name: min(abs(degrees - _HUES[name]), 360 - abs(degrees - _HUES[name]))
    )


def icon_left_out(row: dict) -> bool:
    """Whether a Homebox tag has an icon that has no match here."""

    icon = row.get("icon")
    return isinstance(icon, str) and bool(icon.strip()) and tag_icon(icon) is None


def tag_specs(rows: list[dict], name_of: Callable[[dict], str]) -> list[TagSpec]:
    """Every tag of ``tags.json`` that has a name (``name_of``: its name as the
    import writes it), the first of each name."""

    names: dict[str, str] = {}
    for row in rows:
        tag_id, name = str_id(row.get("id")), name_of(row)
        if tag_id is not None and name:
            names[tag_id] = name
    specs: dict[str, TagSpec] = {}
    for row in rows:
        name = names.get(str_id(row.get("id")) or "")
        if name is None or name_key(name) in specs:
            continue
        parent = names.get(str_id(row.get("tag_children")) or "")
        specs[name_key(name)] = TagSpec(
            name=name,
            parent=parent if parent and name_key(parent) != name_key(name) else None,
            icon=tag_icon(row.get("icon")),
            color=tag_color(row.get("color")),
        )
    return list(specs.values())
