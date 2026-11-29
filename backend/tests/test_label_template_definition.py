"""What a label template's definition may hold, as the server checks it
before keeping it: the shape of each item kind, positions on the label, the
fields text may hold, every problem with where it is."""

from __future__ import annotations

import pytest

from app.application.label_templates.definition import check_definition, field_problem


def _template(*items, size="12x40") -> dict:
    return {"name": "T", "size": size, "items": list(items)}


def _where(definition) -> list[tuple]:
    checked, problems = check_definition(definition)
    assert checked is None
    return [where[1:] for where, _message in problems]


def test_the_example_from_the_docs_holds_and_names_its_size() -> None:
    checked, problems = check_definition(
        _template(
            {"qrcode": {"x": 0, "y": 0, "size": 12}},
            {"text": "{name}", "x": 13, "y": 1, "font": 9, "lines": 2},
            {"text": "{code} · {place}", "x": 13, "y": 8, "font": 7},
            {"line": None, "x1": 13, "y1": 7.5, "x2": 39, "y2": 7.5},
            {"rect": None, "x": 0, "y": 0, "w": 40, "h": 12, "width": 0.2},
        )
    )
    assert problems == []
    assert checked is not None
    assert (checked.name, checked.size.key, checked.size.across) == ("T", "12x40", 12)


def test_a_qr_code_takes_its_place_in_its_own_mapping_or_beside_it() -> None:
    for item in (
        {"qrcode": {"x": 0, "y": 0, "size": 12}},
        {"qrcode": None, "x": 0, "y": 0, "size": 12},
    ):
        assert check_definition(_template(item))[1] == []
    assert _where(_template({"qrcode": {"x": 0, "y": 0, "size": 12}, "x": 1})) == [
        ("items", 0, "x")
    ], "given twice"


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        ("{code} {name} {place} {path} {class} {bought}", None),
        ("{field:Serial number} · {field: RAM }", None),
        ("{{literal}} and }} too", None),
        ("{Name}", "unknown field {Name}"),
        ("{field:}", "{field:…} names a field"),
        ("{name", "a { without its }"),
        ("{na{me}", "a { without its }"),
        ("name}", "a } without its {"),
    ],
)
def test_text_holds_the_known_fields_in_braces(text: str, problem: str | None) -> None:
    found = field_problem(text)
    if problem is None:
        assert found is None
    else:
        assert found is not None and found.startswith(problem), found


def test_positions_are_on_the_label_and_what_is_drawn_ends_on_it() -> None:
    assert _where(
        _template(
            {"qrcode": {"x": -1, "y": 0, "size": 5}},
            {"qrcode": {"x": 0, "y": 0, "size": 13}},
            {"text": "x", "x": 39.9, "y": 0, "width": 0.2},
            {"text": "x", "x": 1, "y": 12},
            {"line": None, "x1": 0, "y1": 0, "x2": 40.5, "y2": 12},
            {"rect": None, "x": 1, "y": 1, "w": 39.5, "h": 1},
        )
    ) == [
        ("items", 0, "qrcode", "x"),
        ("items", 1, "qrcode", "size"),
        ("items", 2, "width"),
        ("items", 3, "y"),
        ("items", 4, "x2"),
        ("items", 5, "w"),
    ]
    # The far edges themselves are on the label.
    assert (
        check_definition(
            _template(
                {"qrcode": {"x": 28, "y": 0, "size": 12}},
                {"line": None, "x1": 0, "y1": 12, "x2": 40, "y2": 12},
            )
        )[1]
        == []
    )


def test_text_is_as_many_lines_of_its_font_as_the_label_holds() -> None:
    # 8 pt at 1.2 lines is 3.39 mm a line: three lines reach 10.16 mm from y 0.
    assert check_definition(_template({"text": "{name}", "x": 0, "y": 0, "lines": 3}))[1] == []
    _checked, problems = check_definition(_template({"text": "{name}", "x": 0, "y": 2, "lines": 3}))
    assert problems == [
        (
            ("definition", "items", 0, "y"),
            "the text ends at 12.16 mm, past the 12 mm label: a smaller font or fewer lines",
        )
    ]


def test_each_option_takes_its_own_kind_of_value() -> None:
    assert _where(
        _template(
            {
                "text": "x",
                "x": 0,
                "y": 0,
                "font": 100,
                "lines": 1.5,
                "align": "justify",
                "valign": "center",
                "bold": "yes",
                "mono": 1,
                "shrink": None,
            },
            {"text": 2026, "x": 0, "y": 0},
            {"line": None, "x1": 0, "y1": 0, "x2": 1, "y2": 1, "width": 9},
            {"rect": None, "x": 0, "y": 0, "w": 0, "h": 1, "fill": "no"},
            {"qrcode": {"x": True, "y": 0, "size": 4}},
        )
    ) == [
        ("items", 0, "font"),
        ("items", 0, "lines"),
        ("items", 0, "align"),
        ("items", 0, "valign"),
        ("items", 0, "bold"),
        ("items", 0, "mono"),
        ("items", 0, "shrink"),
        ("items", 1, "text"),
        ("items", 2, "width"),
        ("items", 3, "w"),
        ("items", 3, "fill"),
        ("items", 4, "qrcode", "x"),
    ]


def test_an_item_missing_where_it_goes_is_named_at_the_item() -> None:
    checked, problems = check_definition(_template({"text": "{name}", "x": 1}))
    assert checked is None
    assert problems == [
        (
            ("definition", "items", 0),
            "y is missing: a text takes x, y, width, font, lines, align, valign, bold, mono, shrink",
        )
    ]


def test_sizes_are_across_by_along_within_what_a_label_may_be() -> None:
    for size, key in (("12x40", "12x40"), (" 15 × 30 ", "15x30"), ("12.5x40.0", "12.5x40")):
        checked, problems = check_definition(_template({"text": "x", "x": 0, "y": 0}, size=size))
        assert problems == [] and checked is not None and checked.size.key == key
    for size in ("40", "12x", "4x40", "12x9", "12x1001", "1001x40", 1240, None):
        assert _where(_template({"text": "x", "x": 0, "y": 0}, size=size)) == [("size",)]


def test_a_label_may_be_any_printers_up_to_1000_mm_a_side() -> None:
    # Wider than a 12 mm printhead and longer than a D11_H's roll: the bound
    # is what the browser can draw, not one printer.
    for size, key in (("60x40", "60x40"), ("12x1000", "12x1000"), ("1000x10", "1000x10")):
        checked, problems = check_definition(_template({"text": "x", "x": 0, "y": 0}, size=size))
        assert problems == [] and checked is not None and checked.size.key == key, size
    for size in ("12x1001", "4x40", "12x9"):
        _checked, problems = check_definition(_template({"text": "x", "x": 0, "y": 0}, size=size))
        assert [message for _where, message in problems] == [
            "size is across × along the tape in mm, as 12x40: 5 to 1000 across, 10 to 1000 along"
        ], size


def test_a_definition_that_is_not_a_mapping_or_too_long_is_refused() -> None:
    assert check_definition(["name"])[1] == [
        (("definition",), "a template is a mapping of name, size and items")
    ]
    assert _where(_template(*[{"text": "x", "x": 0, "y": 0}] * 41)) == [("items",)]
    assert _where({"size": "12x40", "items": [{"text": "x", "x": 0, "y": 0}]}) == [()]
    assert _where({**_template({"text": "x", "x": 0, "y": 0}), "name": "n" * 81}) == [("name",)]


def test_a_number_too_big_for_a_float_is_a_problem_at_its_key_not_a_server_error() -> None:
    assert _where(_template({"qrcode": {"x": 10**400, "y": 0, "size": 12}})) == [
        ("items", 0, "qrcode", "x")
    ]


def test_repeat_splits_the_label_along_its_length_into_slots_the_items_fit() -> None:
    # 3 Things on a 12 x 40 label: each slot is 13.33 mm long, its items placed in it.
    slot = (
        {"qrcode": {"x": 2, "y": 0.4, "size": 9}},
        {"text": "{code}", "x": 1, "y": 9.5, "font": 5},
    )
    checked, problems = check_definition({**_template(*slot), "repeat": 3})
    assert problems == [] and checked is not None
    assert checked.definition["repeat"] == 3
    # Without repeat (or repeat 1) nothing changes and nothing extra is kept.
    checked, problems = check_definition({**_template(*slot), "repeat": 1})
    assert problems == [] and checked is not None and "repeat" not in checked.definition
    # An item past its slot is refused at the item, as past a label.
    assert _where({**_template({"qrcode": {"x": 10, "y": 0, "size": 9}}), "repeat": 3}) == [
        ("items", 0, "qrcode", "size")
    ]


@pytest.mark.parametrize("repeat", [0, 5, 2.5, "3", True, None])
def test_repeat_out_of_range_is_refused_with_what_it_takes(repeat) -> None:
    checked, problems = check_definition(
        {**_template({"text": "x", "x": 0, "y": 0}), "repeat": repeat}
    )
    assert checked is None
    assert problems == [
        (
            ("definition", "repeat"),
            (
                "repeat is how many Things one label holds, side by side along it:"
                " a whole number, 1 to 4"
            ),
        )
    ]
