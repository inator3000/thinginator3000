"""Write the built-in fields' spec where the frontend and the docs read it.

``app.application.builtin_fields`` is the one spec of Details' and Purchase &
warranty's own fields: names, keys, aliases, default order, the two-column
grid. This writes it as ``frontend/src/api/generated/builtin-fields.json``
(the frontend's search, forms, page and table read it) and as the table of
keys and aliases in ``docs/reference/query-language.md`` (between its ``builtin-fields``
markers). ``--check`` writes nothing and fails when either is out of date.

    uv run python -m scripts.export_builtin_fields [--check]
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from pathlib import Path

from app.application.builtin_fields import BLOCK_SPECS, spec_document

PRODUCT_ROOT = Path(__file__).resolve().parents[2]
FRONTEND_JSON = PRODUCT_ROOT / "frontend" / "src" / "api" / "generated" / "builtin-fields.json"
DOCS = PRODUCT_ROOT / "docs" / "reference" / "query-language.md"
START = "<!-- builtin-fields:start (scripts/export_builtin_fields.py writes this table) -->"
END = "<!-- builtin-fields:end -->"


def frontend_json() -> str:
    return json.dumps(spec_document(), indent=2, ensure_ascii=False) + "\n"


def docs_table() -> str:
    rows = [
        "| Field | Key | Also read as | `sort:` |",
        "| --- | --- | --- | --- |",
    ]
    for block in BLOCK_SPECS:
        for item in block.fields:
            aliases = ", ".join(f"`{alias}:`" for alias in item.aliases) or "—"
            sort = f"`sort:{item.key}`" if item.sortable else "—"
            rows.append(f"| {block.name} → {item.name} | `{item.key}:` | {aliases} | {sort} |")
    return "\n".join(rows)


def docs_text(current: str) -> str:
    before, rest = current.split(START, 1)
    _old, after = rest.split(END, 1)
    return f"{before}{START}\n{docs_table()}\n{END}{after}"


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    check = "--check" in args
    wanted = {FRONTEND_JSON: frontend_json(), DOCS: docs_text(DOCS.read_text(encoding="utf-8"))}
    stale = [path for path, text in wanted.items() if path.read_text(encoding="utf-8") != text]
    if check:
        for path in stale:
            print(
                f"{path.relative_to(PRODUCT_ROOT)} is out of date: run scripts.export_builtin_fields"
            )
        return 1 if stale else 0
    for path in stale:
        path.write_text(wanted[path], encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
