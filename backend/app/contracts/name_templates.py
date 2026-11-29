"""A class's name template and the names it gives Things: pure rendering.

A template is text with tokens in braces: ``{class} {maker} {model} {capacity}``.

- ``{class}``: the name of the class whose template it is.
- ``{maker}`` (or ``{manufacturer}``), ``{model}``, ``{serial}``: the Thing's
  built-in Details columns.
- Any other token names one of the class's own fields, by its name in any
  case, written as it reads, spaces included: ``{Capacity}``, ``{bios version}``.
  Runs of spaces inside the braces count as one. A built-in token wins over a
  field of the same name. Slots (item fields) are not tokens.

A number renders with its unit (``2 TB``), a yes/no field as its own name
when it is yes (``{ECC}`` → ``ECC``) and nothing when it is no, a date as
``2026-11-29``, anything else as typed. A token with no value renders as
nothing; empty brackets left behind are dropped and runs of spaces collapse.
When the template names tokens besides ``{class}`` and none of them has a
value, the name is ``Untitled <class>`` (``Untitled thing`` with no class).

With no template of its own a class uses ``DEFAULT_TEMPLATE``; a Thing with no
class uses it too, ``{class}`` rendering as nothing.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass

DEFAULT_TEMPLATE = "{class} {maker} {model}"
TEMPLATE_MAX_LENGTH = 300
# The longest name a Thing may have (``things.name``), the API's limit as well.
NAME_MAX_LENGTH = 200
# What a Thing nobody named is called until its template names it.
UNTITLED = "Untitled thing"

CLASS_TOKEN = "class"
# Built-in tokens: the Thing's column each reads.
BUILTIN_TOKENS = {
    "maker": "manufacturer",
    "manufacturer": "manufacturer",
    "model": "model",
    "serial": "serial_number",
}
# Field types a template may name.
NAMED_TYPES = frozenset({"text", "number", "url", "date", "choice", "boolean"})

_TOKEN = re.compile(r"\{([^{}]*)\}")
_SPACES = re.compile(r"\s+")
_EMPTY_BRACKETS = re.compile(r"\(\s*\)|\[\s*\]")
# Separators a skipped token can leave at either end: ``- WD Red``.
_EDGE = " \t,;:/|-–—·"


def token_key(text: str) -> str:
    """How a token and a field name are compared: any case, runs of spaces as one."""

    return _SPACES.sub(" ", text).strip().casefold()


def tokens(template: str) -> list[str]:
    """The tokens of ``template`` as written, in order, repeats kept."""

    return [match.group(1) for match in _TOKEN.finditer(template)]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    type: str
    unit: str | None = None


def field_names(fields: Iterable) -> list[str]:
    """The names of the class fields (``ClassField`` or ``ClassFieldIn``) a template may name."""

    names = []
    for item in fields:
        kind = getattr(item, "field_type", None) or getattr(item, "type", None)
        kind = getattr(kind, "value", kind)
        if kind in NAMED_TYPES:
            names.append(item.name)
    return names


def unknown_tokens(template: str, field_names: Iterable[str]) -> list[str]:
    """The tokens of ``template`` that name nothing, as first written, each once."""

    known = {CLASS_TOKEN, *BUILTIN_TOKENS, *(token_key(name) for name in field_names)}
    seen: dict[str, str] = {}
    for token in tokens(template):
        key = token_key(token)
        if key not in known:
            seen.setdefault(key, token)
    return list(seen.values())


def rename_tokens(template: str, renamed: dict[str, str]) -> str:
    """``template`` with the tokens of renamed fields (old name → new name,
    compared as ``token_key``) written with the new name."""

    keys = {token_key(old): new for old, new in renamed.items()}

    def replace(match: re.Match) -> str:
        key = token_key(match.group(1))
        if key in BUILTIN_TOKENS or key == CLASS_TOKEN or key not in keys:
            return match.group(0)
        return "{" + keys[key] + "}"

    return _TOKEN.sub(replace, template)


def without_tokens(template: str, names: Iterable[str]) -> str | None:
    """``template`` without the tokens of the fields ``names``, tidied as a
    name is (no ``()`` left over, no separator at an edge), or ``None`` when
    nothing is left."""

    keys = {token_key(name) for name in names}

    def drop(match: re.Match) -> str:
        key = token_key(match.group(1))
        # A built-in token wins over a field of the same name: it stays.
        if key in BUILTIN_TOKENS or key == CLASS_TOKEN or key not in keys:
            return match.group(0)
        return ""

    return _tidy(_TOKEN.sub(drop, template)) or None


def _tidy(text: str) -> str:
    text = _SPACES.sub(" ", text)
    previous = None
    while previous != text:
        previous = text
        text = _EMPTY_BRACKETS.sub("", text)
        text = _SPACES.sub(" ", text)
    return text.strip(_EDGE).strip()


def render(
    template: str | None,
    class_name: str | None,
    builtin: Callable[[str], str | None],
    fields: dict[str, tuple[FieldSpec, str | None]],
) -> str:
    """The name ``template`` gives a Thing.

    ``builtin(column)`` reads a Details column; ``fields`` maps each of the
    class's fields (by ``token_key`` of its name) to its spec and the Thing's
    value as stored (``None``: empty)."""

    template = template if template and template.strip() else DEFAULT_TEMPLATE
    named_any = False
    filled_any = False

    def value(match: re.Match) -> str:
        nonlocal named_any, filled_any
        key = token_key(match.group(1))
        if key == CLASS_TOKEN:
            return class_name or ""
        named_any = True
        text: str | None = None
        if key in BUILTIN_TOKENS:
            text = builtin(BUILTIN_TOKENS[key])
        elif key in fields:
            spec, raw = fields[key]
            text = _field_text(spec, raw)
        text = _SPACES.sub(" ", text or "").strip()
        if text:
            filled_any = True
        return text

    name = _tidy(_TOKEN.sub(value, template))
    if (named_any and not filled_any) or not name:
        name = f"Untitled {class_name}" if class_name else UNTITLED
    return name[:NAME_MAX_LENGTH].rstrip()


def _field_text(spec: FieldSpec, raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    if spec.type == "number":
        return f"{raw} {spec.unit}" if spec.unit else raw
    if spec.type == "boolean":
        return spec.name if raw.strip().casefold() in {"true", "yes"} else None
    return raw
