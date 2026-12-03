"""How the Things search language reads a query: what binds to what, quoting,
negation, and the span a mistake is reported at (docs/reference/query-language.md)."""

from __future__ import annotations

import pytest

from app.application.thing_query import (
    MAX_DEPTH,
    MAX_LENGTH,
    MAX_TERMS,
    All,
    Condition,
    Not,
    QueryError,
    Text,
    parse,
)


def shape(node) -> str:
    """The tree as a short s-expression, to compare readings."""

    if node is None:
        return "-"
    if isinstance(node, Text):
        return repr(node.value) if node.quoted else node.value
    if isinstance(node, Condition):
        value = "" if node.value is None else repr(node.value)
        return f"[{'.'.join(node.key)} {node.op} {value}]".replace(" ]", "]")
    if isinstance(node, Not):
        return f"(not {shape(node.item)})"
    word = "and" if isinstance(node, All) else "or"
    return f"({word} {' '.join(shape(item) for item in node.items)})"


def error(text: str) -> tuple[str, str]:
    """The message and the part of ``text`` it points at."""

    with pytest.raises(QueryError) as caught:
        parse(text)
    return caught.value.message, text[caught.value.start : caught.value.end]


@pytest.mark.parametrize(
    ("query", "reading"),
    [
        ("", "-"),
        ("   ", "-"),
        ("cable", "cable"),
        ("usb cable", "(and usb cable)"),
        # OR binds tighter than the space between terms.
        ("a b OR c", "(and a (or b c))"),
        ("a OR b c", "(and (or a b) c)"),
        ("a OR b OR c", "(or a b c)"),
        ("(a b) OR c", "(or (and a b) c)"),
        ("a (b OR c) d", "(and a (or b c) d)"),
        # Only upper-case OR, standing alone, is the operator.
        ("a or b", "(and a or b)"),
        ("a ORb", "(and a ORb)"),
        ('a "OR" b', "(and a 'OR' b)"),
        # A leading - negates the next term or group, before OR applies.
        ("-a", "(not a)"),
        ("-a OR b", "(or (not a) b)"),
        ("-(a OR b) c", "(and (not (or a b)) c)"),
        # A run of - is one negation when odd, none when even.
        ("--a", "a"),
        ("---a", "(not a)"),
        ("-" * 400 + "a", "a"),
        ("usb-c", "usb-c"),
        ("-class:server", "(not [class : 'server'])"),
    ],
)
def test_what_binds_to_what(query: str, reading: str) -> None:
    assert shape(parse(query)) == reading


@pytest.mark.parametrize(
    ("query", "reading"),
    [
        ('"rack 2"', "'rack 2'"),
        ('name:"rack 2"', "[name : 'rack 2']"),
        ('"say \\"hi\\""', "'say \"hi\"'"),
        ('"back\\\\slash"', "'back\\\\slash'"),
        ('server.motherboard:"ASUS (ROG)"', "[server.motherboard : 'ASUS (ROG)']"),
        # A quoted * is the character, not "any value".
        ('server.motherboard:"*"', "[server.motherboard : '*']"),
        ('"a" "b"', "(and 'a' 'b')"),
    ],
)
def test_quotes_keep_spaces_operators_and_parentheses_as_text(query: str, reading: str) -> None:
    assert shape(parse(query)) == reading


@pytest.mark.parametrize(
    ("query", "reading"),
    [
        ("class:server", "[class : 'server']"),
        ("status:owned|wanted", "[status : 'owned|wanted']"),
        ("server.motherboard:asus", "[server.motherboard : 'asus']"),
        ("Server.MotherBoard=x", "[Server.MotherBoard = 'x']"),
        ("gpu.vram>=12", "[gpu.vram >= '12']"),
        ("gpu.vram<=12", "[gpu.vram <= '12']"),
        ("gpu.vram>12", "[gpu.vram > '12']"),
        ("gpu.vram<12", "[gpu.vram < '12']"),
        ("gpu.vram=12", "[gpu.vram = '12']"),
        ("gpu.vram!=12", "[gpu.vram != '12']"),
        ("!server.motherboard", "[server.motherboard empty]"),
        ("server.motherboard:*", "[server.motherboard filled]"),
        ("server.gpu:*", "[server.gpu filled]"),
        ("memory_module.capacity>=16", "[memory_module.capacity >= '16']"),
        ("сервер.плата:asus", "[сервер.плата : 'asus']"),
        # The value runs to the next space: further colons belong to it.
        ("server.url:https://x.test/a", "[server.url : 'https://x.test/a']"),
    ],
)
def test_keys_operators_and_values(query: str, reading: str) -> None:
    assert shape(parse(query)) == reading


@pytest.mark.parametrize(
    "query",
    ["12:30", "1:2", "v1.2", "hello!", "<3", "a.1:2", "!=", "C++"],
)
def test_words_that_only_look_like_keys_stay_text(query: str) -> None:
    # A key's name has a letter in it and nothing but letters, digits, _ and -.
    assert shape(parse(query)) == query


def test_spans_point_at_the_key_and_the_value() -> None:
    text = 'x server.board:"ASUS ROG"'
    node = parse(text).items[1]
    assert [text[s.start : s.end] for s in node.key_spans] == ["server", "board"]
    assert text[node.value_span.start : node.value_span.end] == '"ASUS ROG"'
    assert text[node.span.start : node.span.end] == 'server.board:"ASUS ROG"'


@pytest.mark.parametrize(
    ("query", "message", "at"),
    [
        ('name:"rack 2', "This quote is never closed", '"rack 2'),
        ("a (b c", "This ( is never closed", "("),
        ("(a (b) c", "This ( is never closed", "("),
        ("a b)", "This ) closes nothing", ")"),
        (")", "This ) closes nothing", ")"),
        ("a ()", "These parentheses hold nothing", "()"),
        ("OR a", "OR needs a term before it", "OR"),
        ("a OR", "OR needs a term after it", "OR"),
        ("a OR OR b", "OR needs a term after it", "OR"),
        ("(a OR)", "OR needs a term after it", "OR"),
        ("a -", "Put what to leave out right after -", "-"),
        ("a - b", "Put what to leave out right after -", "-"),
        ("class:", "Put a value after class:", "class:"),
        ("x gpu.vram>=", "Put a value after gpu.vram>=", "gpu.vram>="),
        ("!", "Put a field right after !, such as !server.motherboard", "!"),
        (
            "!server.board:x",
            "Put a field right after !, such as !server.motherboard",
            "!server.board:x",
        ),
        ("gpu.vram>=*", "* (any value) goes after :, as in key:*", "gpu.vram>=*"),
    ],
)
def test_mistakes_name_the_part_of_the_query_they_are_in(query, message, at) -> None:
    assert error(query) == (message, at)


@pytest.mark.parametrize(
    ("query", "written", "value"),
    [
        ('3.5"', '"3.5\\""', '3.5"'),
        ('hdd name:3.5"', 'name:"3.5\\""', '3.5"'),
        ('-tag:12"', '-tag:"12\\""', '12"'),
        ('a\\b" x', '"a\\\\b\\""', 'a\\b"'),
    ],
)
def test_a_quote_after_a_word_says_how_to_search_for_a_quote(query, written, value) -> None:
    # An inch mark (3.5") opens a quote that never closes: the message says
    # how to write it, and what it says to write finds the text with the quote.
    message, at = error(query)
    assert message == (
        f'This quote is never closed. To search for a ", write \\" inside quotes: {written}'
    )
    assert at == query[query.index('"') :]
    node = parse(written)
    node = getattr(node, "item", node)  # -tag:… leaves out
    assert node.value == value


def test_a_quote_that_opens_a_term_is_only_never_closed() -> None:
    # A quote at the start of a term opened a phrase on purpose: no hint.
    assert error('a "rack 2')[0] == "This quote is never closed"
    assert error('("rack')[0] == "This quote is never closed"


def test_limits_on_length_nesting_and_terms() -> None:
    assert parse("a" * MAX_LENGTH) is not None
    message, at = error("a" * (MAX_LENGTH + 5))
    assert message == f"A query is at most {MAX_LENGTH} characters" and at == "a" * 5

    deep = "(" * MAX_DEPTH + "a" + ")" * MAX_DEPTH
    assert shape(parse(deep)) == "a"
    message, at = error("(" * (MAX_DEPTH + 1) + "a" + ")" * (MAX_DEPTH + 1))
    assert message == f"Parentheses nest at most {MAX_DEPTH} deep" and at == "("

    assert parse(" ".join(["a"] * MAX_TERMS)) is not None
    message, _at = error(" ".join(["a"] * (MAX_TERMS + 1)))
    assert message == f"A query has at most {MAX_TERMS} terms"


def test_spans_count_code_points_past_characters_outside_the_bmp() -> None:
    text = '🔌 "open'
    with pytest.raises(QueryError) as caught:
        parse(text)
    assert (caught.value.start, caught.value.end) == (2, 7)
