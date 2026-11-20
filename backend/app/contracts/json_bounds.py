"""The longest ASCII JSON without escapes a request model accepts, from its
own limits.

A route whose body may be larger than the kit's default cap takes that
length as its cap (``request_body_limit(max_json_length(Model))``), so the
cap follows the model's limits as they change rather than a guess. It is
not a true upper bound: a ``"`` in a string is written as two characters
and a Cyrillic letter is two bytes in UTF-8, so a body at every limit in
those is longer, and refused.
"""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

# The longest of each string format pydantic gives no maxLength.
_FORMATS = {"uuid": 36, "date": 10, "date-time": 32}


def max_json_length(model: type[BaseModel]) -> int:
    """The length of the longest compact JSON (``JSON.stringify``'s, without
    spaces) ``model`` validates, every character of a string counted once,
    as ASCII without escapes is: each optional key present, each list at its ``max_length``,
    each string at its own. A string, list or number without a bound is a
    ``ValueError``: its model has no longest JSON."""

    schema = model.model_json_schema()
    return _longest(schema, schema.get("$defs", {}), model.__name__)


def _longest(schema: dict[str, Any], defs: dict[str, Any], where: str) -> int:
    if "$ref" in schema:
        return _longest(defs[schema["$ref"].rsplit("/", 1)[-1]], defs, where)
    for key in ("anyOf", "oneOf"):
        if key in schema:
            return max(_longest(option, defs, where) for option in schema[key])
    if "const" in schema:
        return len(json.dumps(schema["const"]))
    if "enum" in schema:
        return max(len(json.dumps(value)) for value in schema["enum"])
    kind = schema.get("type")
    if kind == "object":
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is not False:
            raise ValueError(f"{where} takes keys it does not name: it has no longest JSON")
        # {} and a comma between each two members.
        length = 2 + max(len(properties) - 1, 0)
        for name, value in properties.items():
            length += len(json.dumps(name)) + 1 + _longest(value, defs, f"{where}.{name}")
        return length
    if kind == "array":
        if "maxItems" not in schema:
            raise ValueError(f"{where} is a list without max_length")
        items = schema["maxItems"]
        return 2 + items * _longest(schema["items"], defs, f"{where}[]") + max(items - 1, 0)
    if kind == "string":
        if "maxLength" in schema:
            return 2 + schema["maxLength"]
        if schema.get("format") in _FORMATS:
            return 2 + _FORMATS[schema["format"]]
        raise ValueError(f"{where} is a string without max_length")
    if kind == "integer":
        if "minimum" not in schema or "maximum" not in schema:
            raise ValueError(f"{where} is a number without bounds")
        return max(len(str(schema["minimum"])), len(str(schema["maximum"])))
    if kind == "boolean":
        return len("false")
    if kind == "null":
        return len("null")
    raise ValueError(f"{where} is a {kind or 'value'} of no known longest JSON")
