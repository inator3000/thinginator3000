"""The Things search language as text: a query parsed into a tree of terms,
each with the span of the query it was read from. No database here; the
compiler (``compiler.py``) gives the terms their meaning.

Grammar (``docs/reference/query-language.md`` explains it for users)::

    query   := all?
    all     := any+                     terms side by side: all of them
    any     := unary ('OR' unary)*      OR binds tighter than the space
    unary   := '-' unary | primary      a leading '-' negates
    primary := '(' all ')' | term
    term    := '"text"' | word | '!' key (':*')? | key op value
                                        ``key:*`` has a value, ``key:any`` is no
                                        filter on the key (``key:"any"`` is the
                                        value "any")
    key     := field | 'sum(' field ')' | 'total(' field ')'
                                        ``sum(price)``: what the Thing and
                                        everything inside it add up to;
                                        ``total(price)`` is the same key
    field   := name ('.' name)?         ``status``, ``server.motherboard``
    op      := ':' | '=' | '!=' | '<' | '<=' | '>' | '>='
                                        after ``<``, ``<=``, ``>`` or ``>=`` a value
                                        written as a field (``quantity<consumable.keep``)
                                        may be one: ``field_named``

Spans count Unicode code points (Python string indices), end exclusive.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

MAX_LENGTH = 500
MAX_DEPTH = 8
MAX_TERMS = 40

Op = Literal[":", "=", "!=", "<", "<=", ">", ">=", "filled", "empty", "any"]
COMPARISONS: tuple[str, ...] = ("!=", ">=", "<=", ":", "=", "<", ">")

# A key's name: letters, digits, ``_`` and ``-`` of any alphabet, with a
# letter among them, so that ``12:30`` stays text.
_NAME = r"(?=[\w-]*[^\W\d_])\w[\w-]*"
_KEYED = re.compile(rf"({_NAME}(?:\.{_NAME})?)(!=|>=|<=|:|=|<|>)", re.UNICODE)
_KEY = re.compile(rf"{_NAME}(?:\.{_NAME})?", re.UNICODE)
# ``sum(price)``, ``total(server.ram)``: a key whose word holds parentheses
# (``sum`` and ``total`` are one). Only a whole field inside them makes one:
# ``sum(ram OR cpu)`` stays a word and a group.
SUMS = ("sum", "total")
TOTAL = re.compile(rf"(?:sum|total)\(({_NAME}(?:\.{_NAME})?)\)", re.UNICODE | re.IGNORECASE)
_TOTAL_KEYED = re.compile(rf"{TOTAL.pattern}(!=|>=|<=|:|=|<|>)", re.UNICODE | re.IGNORECASE)
# What may stand right before ``sum(`` in its word: ``sort:sum(price)``, ``!sum(price)``.
_BEFORE_TOTAL = frozenset(":=<>!")
# Where a bare word ends.
_STOP = frozenset('()"')
# ``sort:`` orders the whole query (``sorting.py``) and ``layout:`` says how it
# shows (``layout.py``): neither is a term of a part of it.
ALONE = ("sort", "layout")


def placed_alone(key: str) -> str:
    """What a query is told of a ``sort:`` or ``layout:`` term out of place."""

    return f"{key}: stands on its own: not in ( ), beside OR or after -"


SORT_PLACE = placed_alone("sort")


class QueryError(Exception):
    """An unreadable or meaningless query: ``message`` for a person and the
    span of the query it is about."""

    def __init__(self, message: str, start: int, end: int) -> None:
        super().__init__(message)
        self.message = message
        self.start = start
        self.end = max(end, start)


class NameNotFound(QueryError):
    """A query naming a class, field or list the workspace has none of: it
    may read once one is made (or comes back under that name)."""


@dataclass(frozen=True)
class Span:
    start: int
    end: int


@dataclass(frozen=True)
class Text:
    """Free text: a word, or a quoted phrase matched as one piece."""

    value: str
    quoted: bool
    span: Span


def summed_name(match: re.Match[str]) -> str:
    """How a ``TOTAL`` match was written: ``sum`` or ``total``."""

    return match.string[match.start() : match.start(1) - 1].casefold()


@dataclass(frozen=True)
class Condition:
    """``key op value``. ``key`` has one part (``status``) or two
    (``class``, ``field``); ``op`` is ``filled`` for ``key:*``, ``empty`` for
    ``!key`` and ``any`` for ``key:any`` (no filter on the key), which carry
    no value. ``total``: the key was written ``sum(key)`` (or ``total(key)``,
    ``summed`` says which), what the Thing and everything inside it add up to."""

    key: tuple[str, ...]
    op: Op
    value: str | None
    span: Span
    key_spans: tuple[Span, ...]
    value_span: Span | None
    total: bool = False
    summed: str = "sum"

    @property
    def written(self) -> str:
        """The key as a person writes it (``server.ram``, ``sum(price)``)."""

        key = ".".join(self.key)
        return f"{self.summed}({key})" if self.total else key


# The comparisons that order: their value may name another field of the Thing.
ORDERING: tuple[str, ...] = ("<", "<=", ">", ">=")
_ORDERED_AFTER_COLON = re.compile(r"(>=|<=|>|<)(.*)", re.DOTALL)


@dataclass(frozen=True)
class FieldNamed:
    """The value of ``quantity<consumable.keep`` read as a field: its key (one
    part or two, as a term's), the spans of its parts and the comparison
    (``key:>value`` reads as ``>``)."""

    key: tuple[str, ...]
    key_spans: tuple[Span, ...]
    op: str
    span: Span

    @property
    def written(self) -> str:
        return ".".join(self.key)


def field_named(node: Condition) -> FieldNamed | None:
    """The field an ordering comparison's value is written as
    (``quantity<consumable.keep``, ``warranty:<bought``), if it is written as
    one; whether the workspace has such a field is the compiler's to say. A
    value in quotes, a range or one after ``:``, ``=`` or ``!=`` is a value."""

    if node.value is None or node.value_span is None:
        return None
    span = node.value_span
    if span.end - span.start != len(node.value):
        return None
    op, value, start = node.op, node.value, span.start
    if op == ":":
        after = _ORDERED_AFTER_COLON.fullmatch(value)
        if after is None:
            return None
        op, value = after.groups()
        start += len(op)
    if op not in ORDERING:
        return None
    match = _KEY.fullmatch(value)
    if match is None:
        return None
    first, dot, second = value.partition(".")
    if not dot:
        return FieldNamed((first,), (Span(start, start + len(first)),), op, Span(start, span.end))
    at = start + len(first) + 1
    return FieldNamed(
        (first, second),
        (Span(start, at - 1), Span(at, at + len(second))),
        op,
        Span(start, span.end),
    )


@dataclass(frozen=True)
class Not:
    item: Node
    span: Span


@dataclass(frozen=True)
class All:
    items: tuple[Node, ...]
    span: Span


@dataclass(frozen=True)
class Any:
    items: tuple[Node, ...]
    span: Span


Node = Text | Condition | Not | All | Any


def walk(node: Node):
    """Every node of the tree, ``node`` first."""

    yield node
    if isinstance(node, Not):
        yield from walk(node.item)
    elif isinstance(node, (All, Any)):
        for item in node.items:
            yield from walk(item)


def parse(text: str) -> Node | None:
    """The tree of ``text``; ``None`` for a query with no terms."""

    if len(text) > MAX_LENGTH:
        raise QueryError(f"A query is at most {MAX_LENGTH} characters", MAX_LENGTH, len(text))
    parser = _Parser(text)
    node = parser.query()
    if parser.terms > MAX_TERMS:
        raise QueryError(f"A query has at most {MAX_TERMS} terms", 0, len(text))
    return node


class _Parser:
    def __init__(self, text: str) -> None:
        self.text = text
        self.pos = 0
        self.depth = 0
        self.terms = 0

    # -- reading -----------------------------------------------------------

    def _skip(self) -> None:
        while self.pos < len(self.text) and self.text[self.pos].isspace():
            self.pos += 1

    def _peek(self) -> str:
        self._skip()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def _at_or(self) -> bool:
        """Whether the next word is the operator ``OR`` (upper case, alone)."""

        self._skip()
        end = self.pos + 2
        return self.text[self.pos : end] == "OR" and (
            end == len(self.text) or self.text[end].isspace() or self.text[end] in "()"
        )

    def _word_end(self, start: int) -> int:
        end = start
        while end < len(self.text) and not self.text[end].isspace():
            if self.text[end] == "(":
                total = self._total_end(start, end)
                if total is None:
                    break
                end = total
                continue
            if self.text[end] in _STOP:
                break
            end += 1
        return end

    def _total_end(self, start: int, at: int) -> int | None:
        """Where ``sum(field)`` ends, for the ``(`` at ``at`` of a word
        from ``start`` that is one (``sum(price)>1``, ``sort:total(price)``)."""

        for name in SUMS:
            lead = at - len(name)
            if lead < start or self.text[lead:at].casefold() != name:
                continue
            if lead > start and self.text[lead - 1] not in _BEFORE_TOTAL:
                return None
            match = TOTAL.match(self.text, lead)
            return match.end() if match else None
        return None

    def _quoted(self) -> tuple[str, Span]:
        start = self.pos
        out: list[str] = []
        i = start + 1
        while i < len(self.text):
            char = self.text[i]
            if char == "\\" and i + 1 < len(self.text) and self.text[i + 1] in '"\\':
                out.append(self.text[i + 1])
                i += 2
                continue
            if char == '"':
                self.pos = i + 1
                return "".join(out), Span(start, i + 1)
            out.append(char)
            i += 1
        raise QueryError("This quote is never closed", start, len(self.text))

    def _quote_hint(self, start: int) -> str | None:
        """For a never-closed quote right after a word (most likely an inch
        mark, ``3.5"``): how to write that word to search for the quote."""

        word = start
        while word > 0 and not self.text[word - 1].isspace() and self.text[word - 1] not in _STOP:
            word -= 1
        lead = word
        while lead < start and self.text[lead] in "-!":
            lead += 1
        keyed = _KEYED.match(self.text, lead, start)
        value = keyed.end() if keyed else lead
        if value == start:
            return None
        escaped = self.text[value:start].replace("\\", "\\\\")
        written = f'{self.text[word:value]}"{escaped}\\""'
        return f'To search for a ", write \\" inside quotes: {written}'

    # -- grammar -----------------------------------------------------------

    def query(self) -> Node | None:
        if not self._peek():
            return None
        node = self._all()
        if self.pos < len(self.text):
            # Only a ``)`` stops ``_all`` before the end.
            raise QueryError("This ) closes nothing", self.pos, self.pos + 1)
        return node

    def _all(self) -> Node:
        items: list[Node] = []
        while True:
            char = self._peek()
            if not char or char == ")":
                break
            if self._at_or():
                raise QueryError("OR needs a term before it", self.pos, self.pos + 2)
            items.append(self._any())
        if not items:
            raise QueryError("This ) closes nothing", self.pos, self.pos + 1)
        if len(items) == 1:
            return items[0]
        return All(tuple(items), Span(items[0].span.start, items[-1].span.end))

    def _any(self) -> Node:
        items = [self._unary()]
        while self._at_or():
            at = self.pos
            self.pos += 2
            char = self._peek()
            if not char or char == ")" or self._at_or():
                raise QueryError("OR needs a term after it", at, at + 2)
            items.append(self._unary())
        if len(items) == 1:
            return items[0]
        return Any(tuple(items), Span(items[0].span.start, items[-1].span.end))

    def _unary(self) -> Node:
        self._skip()
        start = self.pos
        # A run of - is read in one go, not one call deep per dash: an odd run
        # leaves out, an even one keeps, so no length of it nests the tree.
        while self.text[self.pos] == "-":
            following = self.text[self.pos + 1 : self.pos + 2]
            if not following or following.isspace() or following == ")":
                raise QueryError("Put what to leave out right after -", self.pos, self.pos + 1)
            self.pos += 1
        dashes = self.pos - start
        item = self._primary()
        if dashes % 2 == 0:
            return item
        if isinstance(item, Condition) and item.op == "any":
            written = item.written
            raise QueryError(
                f"{written}:any is no filter on {written}, so it leaves nothing out:"
                f" write {written}:any, without -",
                start,
                item.span.end,
            )
        return Not(item, Span(start, item.span.end))

    def _primary(self) -> Node:
        start = self.pos
        if self.text[start] == "(":
            self.depth += 1
            if self.depth > MAX_DEPTH:
                raise QueryError(f"Parentheses nest at most {MAX_DEPTH} deep", start, start + 1)
            self.pos += 1
            if self._peek() == ")":
                raise QueryError("These parentheses hold nothing", start, self.pos + 1)
            if not self._peek():
                raise QueryError("This ( is never closed", start, start + 1)
            node = self._all()
            if self._peek() != ")":
                raise QueryError("This ( is never closed", start, start + 1)
            # A group returns what it holds, so its sort (or layout) would read
            # as the query's own when the group is the whole query: none is taken.
            for item in walk(node):
                if (
                    isinstance(item, Condition)
                    and len(item.key) == 1
                    and not item.total
                    and item.key[0].casefold() in ALONE
                ):
                    raise QueryError(
                        placed_alone(item.key[0].casefold()), item.span.start, item.span.end
                    )
            self.pos += 1
            self.depth -= 1
            return node
        self.terms += 1
        return self._term()

    def _term(self) -> Node:
        start = self.pos
        if self.text[start] == '"':
            try:
                value, span = self._quoted()
            except QueryError as error:
                hint = self._quote_hint(start)
                if hint is None:
                    raise
                raise QueryError(f"{error.message}. {hint}", error.start, error.end) from None
            return Text(value, True, span)
        if self.text[start] == "!" and not self.text.startswith("!=", start):
            end = self._word_end(start + 1)
            # ``!key:*`` says the same as ``!key``: no value.
            key_end = end - 2 if self.text.startswith(":*", end - 2) else end
            total = TOTAL.fullmatch(self.text, start + 1, key_end)
            if total is not None:
                key, key_spans = _key(total.group(1), total.start(1))
                self.pos = end
                return Condition(
                    key,
                    "empty",
                    None,
                    Span(start, end),
                    key_spans,
                    None,
                    total=True,
                    summed=summed_name(total),
                )
            match = _KEY.fullmatch(self.text, start + 1, key_end)
            if match is None:
                raise QueryError(
                    "Put a field right after !, such as !server.motherboard",
                    start,
                    max(end, start + 1),
                )
            key, key_spans = _key(match.group(0), start + 1)
            self.pos = end
            return Condition(key, "empty", None, Span(start, end), key_spans, None)
        end = self._word_end(start)
        if end == start:
            raise QueryError("This ) closes nothing", start, start + 1)
        total = _TOTAL_KEYED.match(self.text, start, end)
        match = total or _KEYED.match(self.text, start, end)
        if match is None:
            if TOTAL.fullmatch(self.text, start, end):
                written = self.text[start:end]
                raise QueryError(
                    f"{written} is compared, as in {written}>1000, or sorted by: sort:{written}",
                    start,
                    end,
                )
            self.pos = end
            return Text(self.text[start:end], False, Span(start, end))
        key, key_spans = _key(match.group(1), match.start(1))
        op = match.group(2)
        value_start = match.end()
        if value_start < end:
            self.pos = end
            value = self.text[value_start:end]
            value_span = Span(value_start, end)
        elif value_start < len(self.text) and self.text[value_start] == '"':
            self.pos = value_start
            value, value_span = self._quoted()
        else:
            raise QueryError(f"Put a value after {match.group(0)}", start, value_start)
        span = Span(start, value_span.end)
        summed = {"total": True, "summed": summed_name(total)} if total is not None else {}
        if value == "*" and value_span.end - value_span.start == 1:
            if op != ":":
                raise QueryError("* (any value) goes after :, as in key:*", start, span.end)
            return Condition(key, "filled", None, span, key_spans, None, **summed)
        if value_span.end - value_span.start == 3 and value.casefold() == "any":
            if op != ":":
                raise QueryError(
                    "any (no filter on the key) goes after :, as in key:any", start, span.end
                )
            return Condition(key, "any", None, span, key_spans, None, **summed)
        return Condition(key, op, value, span, key_spans, value_span, **summed)


def _key(raw: str, start: int) -> tuple[tuple[str, ...], tuple[Span, ...]]:
    parts = raw.split(".")
    spans = []
    at = start
    for part in parts:
        spans.append(Span(at, at + len(part)))
        at += len(part) + 1
    return tuple(parts), tuple(spans)
