"""A label template's definition: what the template editor reads from its
YAML and sends as JSON, checked before it is kept.

A definition names the template, the label it is drawn for (``size``,
across × along the tape in mm, as ``12x40``) and what is on it (``items``):
QR codes, text, lines and boxes, each placed in mm from the label's top left
as it reads (``x`` along the tape, ``y`` across it). Text holds the Thing's
fields in braces: ``{code}``, ``{name}``, ``{place}`` (the place it is in),
``{path}`` (every place it is in, outermost first), ``{class}``, ``{bought}`` and ``{field:<Field name>}``, ``{{`` and ``}}`` for a brace.

An item is a mapping with one kind key. A QR code, a line and a box take
their place in the key's own mapping (``qrcode:`` with ``x``, ``y`` and
``size`` indented under it, as the editor writes it) or beside the key (on
the lines after it, level with the key); text takes its place beside it. ``repeat`` (1 to 4, 1 when not given) splits the
label along its length into that many equal slots, one Thing in each: the
items are then placed in a slot (``x`` along it) and drawn in every one.
Every problem comes back at once, each with
where it is in what was given (``("definition", "items", 2, "x")``), worded
for the person editing it: the editor shows each at its line.

The browser checks the same rules as the text is typed
(``frontend/src/lib/niimbot/templates.ts``); this check is what is kept.
"""

from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass

Location = tuple[str | int, ...]
Problem = tuple[Location, str]

# A label's sides, in mm: what the app can draw, not what one printer takes.
# The browser draws a label at its printer's resolution on a canvas, and a
# canvas stops at 32,767 dots a side: 1000 mm holds up to about 830 dpi.
# What a printer prints across is its own printhead's (the print panel says
# so when a label is wider). The browser's copy is frontend/src/lib/niimbot/templates.ts.
ACROSS = (5, 1000)
ALONG = (10, 1000)
MAX_ITEMS = 40
MAX_NAME = 80
MAX_TEXT = 200
FONT_PT = (4, 72)
MAX_LINES = 5
STROKE_MM = (0.1, 5)
REPEAT = (1, 4)
REPEAT_HELP = (
    "repeat is how many Things one label holds, side by side along it:"
    f" a whole number, {REPEAT[0]} to {REPEAT[1]}"
)
# A text line is 1.2 of its font size high; a point is 1/72 inch.
LINE_HEIGHT = 1.2
MM_PER_PT = 25.4 / 72
EPSILON = 1e-6

FIELDS = ("code", "name", "place", "path", "class", "bought")
KINDS = ("qrcode", "text", "line", "rect")
KEYS = {
    "qrcode": ("x", "y", "size"),
    "text": ("x", "y", "width", "font", "lines", "align", "valign", "bold", "mono", "shrink"),
    "line": ("x1", "y1", "x2", "y2", "width"),
    "rect": ("x", "y", "w", "h", "width", "fill"),
}
REQUIRED = {
    "qrcode": ("x", "y", "size"),
    "text": ("x", "y"),
    "line": ("x1", "y1", "x2", "y2"),
    "rect": ("x", "y", "w", "h"),
}
ALIGNS = ("left", "center", "right")
VALIGNS = ("top", "middle", "bottom")
FIELD_HELP = "use {code}, {name}, {place}, {path}, {class}, {bought} or {field:Field name}"

_SIZE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*$")


@dataclass(frozen=True)
class LabelSize:
    across: float
    along: float

    @property
    def key(self) -> str:
        return f"{mm(self.across)}x{mm(self.along)}"


def mm(value: float) -> str:
    """A length as the editor shows it: ``12``, ``12.5``."""

    return f"{round(value, 2):g}"


def parse_size(value: object) -> LabelSize | None:
    """``12x40`` (or ``12 × 40``) within the sizes a label may be, else None."""

    if not isinstance(value, str):
        return None
    found = _SIZE.match(value)
    if not found:
        return None
    across, along = float(found.group(1)), float(found.group(2))
    if not (ACROSS[0] <= across <= ACROSS[1] and ALONG[0] <= along <= ALONG[1]):
        return None
    return LabelSize(across, along)


SIZE_HELP = (
    f"size is across × along the tape in mm, as 12x40: {ACROSS[0]} to {ACROSS[1]} across,"
    f" {ALONG[0]} to {ALONG[1]} along"
)


def _unprintable(text: str, *, lines: bool = False) -> bool:
    """Whether ``text`` holds what no label prints and the database does not
    keep: a control character (a line break too, unless ``lines``) or half
    of a character."""

    return any(
        unicodedata.category(char) in ("Cc", "Cs") and not (lines and char in "\n\r\t")
        for char in text
    )


UNPRINTABLE = "has a character that cannot be printed: type it again"


def field_problem(text: str) -> str | None:
    """What is wrong with the fields in ``text``, or None."""

    at = 0
    while at < len(text):
        char = text[at]
        if char == "{":
            if text.startswith("{{", at):
                at += 2
                continue
            end = text.find("}", at)
            if end < 0:
                return "a { without its }: write {{ for a brace"
            inner = text[at + 1 : end]
            if "{" in inner:
                return "a { without its }: write {{ for a brace"
            if inner.startswith("field:"):
                if not inner[len("field:") :].strip():
                    return "{field:…} names a field: {field:Serial number}"
            elif inner not in FIELDS:
                return f"unknown field {{{inner}}}: {FIELD_HELP}"
            at = end + 1
            continue
        if char == "}":
            if text.startswith("}}", at):
                at += 2
                continue
            return "a } without its {: write }} for a brace"
        at += 1
    return None


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:  # an int past a float's range: no length on a label
        return None
    return number if math.isfinite(number) else None


class _Item:
    """One item's keys, each with where it was written."""

    def __init__(self, where: Location, kind: str, values: dict[str, tuple[object, Location]]):
        self.where = where
        self.kind = kind
        self.values = values
        self.problems: list[Problem] = []

    def problem(self, key: str | None, message: str) -> None:
        where = self.values[key][1] if key and key in self.values else self.where
        self.problems.append((where, message))

    def number(self, key: str, *, default: float | None = None) -> float | None:
        if key not in self.values:
            return default
        value = _number(self.values[key][0])
        if value is None:
            self.problem(key, f"{key} is a number of mm, as 2 or 1.5")
        return value

    def flag(self, key: str) -> None:
        if key in self.values and not isinstance(self.values[key][0], bool):
            self.problem(key, f"{key} is true or false")


def _item(raw: object, where: Location) -> _Item | Problem:
    if not isinstance(raw, dict):
        return (where, f"an item is one of {', '.join(KINDS)}, with where it goes")
    kinds = [key for key in raw if key in KINDS]
    if not kinds:
        return (where, f"an item is one of {', '.join(KINDS)}")
    if len(kinds) > 1:
        return (where, f"an item is one kind: {kinds[0]} or {kinds[1]}, not both")
    kind = kinds[0]
    values: dict[str, tuple[object, Location]] = {}
    item = _Item(where, kind, values)
    allowed = KEYS[kind]
    words = f"a {'QR code' if kind == 'qrcode' else kind} takes {', '.join(allowed)}"
    own = raw[kind]
    if kind == "text":
        if not isinstance(own, str):
            item.problems.append(
                (
                    (*where, kind),
                    "text is the words to print, in quotes, with {name} and other fields",
                )
            )
        else:
            values["text"] = (own, (*where, kind))
    elif isinstance(own, dict):
        for key, value in own.items():
            if key not in allowed:
                item.problems.append(((*where, kind, key), f"unknown key “{key}”: {words}"))
            else:
                values[key] = (value, (*where, kind, key))
    elif own is not None:
        item.problems.append(((*where, kind), f"{kind} takes its place beside it: {words}"))
    for key, value in raw.items():
        if key == kind:
            continue
        if key not in allowed:
            item.problems.append(((*where, key), f"unknown key “{key}”: {words}"))
        elif key in values:
            item.problems.append(((*where, key), f"{key} is given twice"))
        else:
            values[key] = (value, (*where, key))
    for key in REQUIRED[kind]:
        if key not in values:
            item.problem(None, f"{key} is missing: {words}")
    return item


def _start(item: _Item, key: str, value: float | None, label: LabelSize) -> None:
    """A position along (``x``) or across (``y``) the label: on it."""

    if value is None:
        return
    end = label.along if key.startswith("x") else label.across
    if value < -EPSILON or value >= end - EPSILON:
        item.problem(key, f"{key} {mm(value)} mm is outside a {mm(end)} mm label")


def _end(item: _Item, key: str, reach: float, end: float, what: str) -> None:
    if reach > end + EPSILON:
        item.problem(key, f"{what} ends at {mm(reach)} mm, past the {mm(end)} mm label")


def _stroke(item: _Item) -> None:
    width = item.number("width")
    if width is not None and not STROKE_MM[0] <= width <= STROKE_MM[1]:
        item.problem("width", f"width is the line's in mm, {STROKE_MM[0]:g} to {STROKE_MM[1]:g}")


def _check_qrcode(item: _Item, label: LabelSize) -> None:
    x, y, size = item.number("x"), item.number("y"), item.number("size")
    _start(item, "x", x, label)
    _start(item, "y", y, label)
    if size is None:
        return
    if size <= 0:
        item.problem("size", "size is the code's side in mm, more than 0")
        return
    if x is not None and 0 <= x < label.along:
        _end(item, "size", x + size, label.along, "the code")
    if y is not None and 0 <= y < label.across:
        _end(item, "size", y + size, label.across, "the code")


def _check_text(item: _Item, label: LabelSize) -> None:
    if "text" in item.values:
        text = item.values["text"][0]
        assert isinstance(text, str)
        if len(text) > MAX_TEXT:
            item.problem("text", f"text is at most {MAX_TEXT} characters")
        elif _unprintable(text, lines=True):
            item.problem("text", f"text {UNPRINTABLE}")
        elif problem := field_problem(text):
            item.problem("text", problem)
    x, y = item.number("x"), item.number("y")
    _start(item, "x", x, label)
    _start(item, "y", y, label)
    font = item.number("font", default=8)
    if font is not None and not FONT_PT[0] <= font <= FONT_PT[1]:
        item.problem("font", f"font is the size in pt, {FONT_PT[0]} to {FONT_PT[1]}")
        font = None
    lines: float | None = 1
    if "lines" in item.values:
        raw = item.values["lines"][0]
        if isinstance(raw, bool) or not isinstance(raw, int) or not 1 <= raw <= MAX_LINES:
            item.problem("lines", f"lines is a whole number, 1 to {MAX_LINES}")
            lines = None
        else:
            lines = raw
    if "align" in item.values and item.values["align"][0] not in ALIGNS:
        item.problem("align", "align is left, center or right")
    if "valign" in item.values and item.values["valign"][0] not in VALIGNS:
        item.problem("valign", "valign is top, middle or bottom")
    for key in ("bold", "mono", "shrink"):
        item.flag(key)
    width = item.number("width")
    if width is not None and x is not None and 0 <= x < label.along:
        if width <= 0:
            item.problem("width", "width is the text's in mm, more than 0")
        else:
            _end(item, "width", x + width, label.along, "the text")
    if font is not None and lines is not None and y is not None and 0 <= y < label.across:
        reach = y + lines * font * MM_PER_PT * LINE_HEIGHT
        if reach > label.across + EPSILON:
            key = "font" if "font" in item.values else "y"
            item.problem(
                key,
                f"the text ends at {mm(reach)} mm, past the {mm(label.across)} mm label:"
                " a smaller font or fewer lines",
            )


def _check_line(item: _Item, label: LabelSize) -> None:
    for key in ("x1", "x2", "y1", "y2"):
        value = item.number(key)
        if value is None:
            continue
        end = label.along if key.startswith("x") else label.across
        if value < -EPSILON or value > end + EPSILON:
            item.problem(key, f"{key} {mm(value)} mm is outside a {mm(end)} mm label")
    _stroke(item)


def _check_rect(item: _Item, label: LabelSize) -> None:
    x, y, w, h = item.number("x"), item.number("y"), item.number("w"), item.number("h")
    _start(item, "x", x, label)
    _start(item, "y", y, label)
    for key, value, start, end in (("w", w, x, label.along), ("h", h, y, label.across)):
        if value is None:
            continue
        if value <= 0:
            item.problem(key, f"{key} is the box's in mm, more than 0")
        elif start is not None and 0 <= start < end:
            _end(item, key, start + value, end, "the box")
    _stroke(item)
    item.flag("fill")


_CHECKS = {"qrcode": _check_qrcode, "text": _check_text, "line": _check_line, "rect": _check_rect}


@dataclass(frozen=True)
class Checked:
    name: str
    size: LabelSize
    items: list
    repeat: int = 1

    @property
    def definition(self) -> dict:
        """What is kept: the name and size as read (no padding), the repeat
        where it is more than one, the items as checked."""

        repeat = {"repeat": self.repeat} if self.repeat > 1 else {}
        return {"name": self.name, "size": self.size.key, **repeat, "items": self.items}


def check_definition(definition: object) -> tuple[Checked | None, list[Problem]]:
    """The template's name and label size, and every problem in it."""

    root: Location = ("definition",)
    if not isinstance(definition, dict):
        return None, [(root, "a template is a mapping of name, size and items")]
    problems: list[Problem] = []
    for key in definition:
        if key not in ("name", "size", "repeat", "items"):
            problems.append(
                ((*root, key), f"unknown key “{key}”: a template has name, size, repeat, items")
            )
    name = definition.get("name")
    if not isinstance(name, str) or not name.strip():
        where = (*root, "name") if "name" in definition else root
        problems.append((where, "name: give the template a name"))
        name = None
    elif len(name.strip()) > MAX_NAME:
        problems.append(((*root, "name"), f"name is at most {MAX_NAME} characters"))
    elif _unprintable(name.strip()):
        problems.append(((*root, "name"), f"name {UNPRINTABLE}"))
    size = parse_size(definition.get("size"))
    if size is None:
        where = (*root, "size") if "size" in definition else root
        problems.append((where, SIZE_HELP))
    repeat = definition.get("repeat", 1)
    if (
        isinstance(repeat, bool)
        or not isinstance(repeat, int)
        or not REPEAT[0] <= repeat <= REPEAT[1]
    ):
        problems.append(((*root, "repeat"), REPEAT_HELP))
        repeat = None
    # What each Thing's items are placed in: a slot of the label, the whole label for one.
    slot = None if size is None or repeat is None else LabelSize(size.across, size.along / repeat)
    items = definition.get("items")
    if not isinstance(items, list) or not items:
        where = (*root, "items") if "items" in definition else root
        problems.append((where, "items: what is on the label, a list of qrcode, text, line, rect"))
    elif len(items) > MAX_ITEMS:
        problems.append(((*root, "items"), f"a template holds at most {MAX_ITEMS} items"))
    else:
        for index, raw in enumerate(items):
            item = _item(raw, (*root, "items", index))
            if isinstance(item, tuple):
                problems.append(item)
                continue
            if slot is not None:
                _CHECKS[item.kind](item, slot)
            problems.extend(item.problems)
    if problems or name is None or size is None or repeat is None:
        return None, problems
    return Checked(name.strip(), size, items, repeat), []
