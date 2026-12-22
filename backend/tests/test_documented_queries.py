"""The searches the documentation shows are ones the app takes.

The pages a newcomer reads first (the site's front page, the overview, the
Search guide, the API page) show only searches that work in a new workspace, on
the classes it starts with. The other pages and the README may also use the few
classes the guides have the reader make (``MADE``). A search a page says is refused is
in ``REFUSED``, and is refused.

The suite inside the backend image has no documentation, so there the module is
skipped.
"""

from __future__ import annotations

import html
import re
from pathlib import Path
from uuid import UUID

import pytest
import pytest_asyncio

from app import config
from app.application import thing_query
from tests.test_workspaces_api import personal_id
from tests.things_support import Member, member

DOCS = Path(__file__).resolve().parents[2] / "docs"

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not (DOCS / "index.md").is_file(), reason="no documentation (the backend image)"
    ),
]

FIRST_PAGES = ("index.md", "overview.md", "guides/search.md", "administration/api.md")

# Directories of docs/ that are not pages of today's documentation.
OTHER_FILES = {"history", "node_modules", ".vitepress"}

# Classes the guides and the reference have the reader make.
MADE = {
    "GPU": [{"name": "VRAM", "type": "number", "unit": "GB"}],
    "Lens": [
        {"name": "Mount", "type": "choice", "options": ["RF", "EF"]},
        {"name": "Serviced", "type": "date"},
        {"name": "Stabilised", "type": "boolean"},
    ],
    "SIM": [{"name": "Expiry", "type": "date"}, {"name": "Keep", "type": "number"}],
    "Consumable": [
        {"name": "Keep", "type": "number"},
        {"name": "Restock by", "type": "date"},
    ],
    "Details (2)": [{"name": "RAM", "type": "number"}],
    "Storage": [],
    "Server 2": [],
    "Sold": [],
    "Battery powered": [],
    "Node.js box": [{"name": "Size (in)", "type": "number"}],
}
MADE_FIELDS = {
    "details": {"name": "Firmware", "type": "text"},
    "purchase": {"name": "Order", "type": "number"},
}
MADE_LISTS = ("Wish list", "Gifts", "Tools", "Hand tools")

# What the reference names as refused, and a bare field name (`class.field` is how
# it is written).
REFUSED = {
    'price:"1..2"',
    "currency:eu",
    "layout=table",
    "layout:*",
    "layout:rows",
    "class:server ram>=64",
}

_KEYS = (
    "class|status|tag|place|list|in|parent|is|has|maintenance|name|maker|model|serial|shop"
    "|link|notes|currency|qty|quantity|price|bought|warranty|added|changed|asset|sort|layout"
)
# A code span that reads as a search: a key (or ``class.field``, or a sum) with
# a value, or an empty one (``!tag``).
_SEARCH = re.compile(
    rf"""^[-(]*(?:
        (?:{_KEYS}|(?:sum|total)\([\w.]+\)|[a-z]\w*\.[a-z]\w*)(?::|!=|<=?|>=?|=)\S
        |!(?:{_KEYS}|sum\([\w.]+\)|[a-z]\w*\.[a-z]\w*)(?::\*)?(?:\s|$)
    )""",
    re.VERBOSE,
)


def _searches(text: str) -> set[str]:
    """The searches a page shows: its code (inline, or ``<code>`` in the front
    page's cards), and ``q=…`` of its API calls."""

    called = re.findall(r"'q=([^']+)'", text)
    prose = re.sub(r"^```.*?^```", "", text, flags=re.DOTALL | re.MULTILINE)
    spans = [span.replace("\\|", "|") for span in re.findall(r"(?<!`)`([^`\n]+)`(?!`)", prose)]
    spans += [html.unescape(span) for span in re.findall(r"<code>(.+?)</code>", prose)]
    # "…" stands for something left out; ``sort=`` is the API's parameter.
    shown = (s for s in spans if not re.search(r"…|\.\.\.|^sort=", s) and _SEARCH.search(s))
    return {*called, *shown}


def _page(name: str) -> str:
    return (DOCS / name).read_text(encoding="utf-8")


async def _refusals(database, who: Member, searches: set[str]) -> dict[str, str]:
    """What the app answers to each search it refuses in ``who``'s workspace."""

    workspace = UUID(await personal_id(who))
    out: dict[str, str] = {}
    async with database.session_factory() as db:
        for text in sorted(searches):
            try:
                query = await thing_query.read(db, workspace, text)
                query.condition()
                query.sorts()
            except thing_query.QueryError as error:
                out[text] = str(error)
    return out


@pytest_asyncio.fixture
async def newcomer(api_database, monkeypatch) -> Member:
    """An account whose workspace has the starter classes, as a new one has."""

    monkeypatch.setattr(config, "THING_STARTER_CLASSES", True)
    return await member(api_database, "alice")


@pytest.mark.parametrize("name", FIRST_PAGES)
async def test_the_first_pages_searches_work_in_a_new_workspace(
    api_database, newcomer: Member, name: str
) -> None:
    searches = _searches(_page(name))
    assert searches, f"no search found in {name}"
    assert await _refusals(api_database, newcomer, searches) == {}


async def test_every_other_page_s_searches_work_too(api_database, newcomer: Member) -> None:
    for name, fields in MADE.items():
        await newcomer.ok("POST", "/api/classes", {"name": name, "fields": fields})
    for block, field in MADE_FIELDS.items():
        await newcomer.edit_class_ok(f"/api/classes/builtin/{block}", {"fields": [field]})
    for name in MADE_LISTS:
        await newcomer.ok("POST", "/api/lists", {"name": name, "q": "status:owned"})

    refused: dict[str, dict[str, str]] = {}
    shown = 0
    pages = [DOCS.parent / "README.md", *DOCS.glob("*.md"), *DOCS.glob("*/**/*.md")]
    for path in sorted(pages):
        name = path.relative_to(DOCS.parent).as_posix()
        if name.removeprefix("docs/") in FIRST_PAGES or OTHER_FILES & set(name.split("/")):
            continue
        searches = _searches(path.read_text(encoding="utf-8")) - REFUSED
        shown += len(searches)
        found = await _refusals(api_database, newcomer, searches)
        if found:
            refused[name] = found
    assert shown, "no search found"
    assert refused == {}


async def test_what_the_reference_says_is_refused_is(api_database, newcomer: Member) -> None:
    assert set(await _refusals(api_database, newcomer, REFUSED)) == REFUSED
