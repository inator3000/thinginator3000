"""The dashboard's built-in cards as the query cards they are now: each is
its search in its format (``formats``), titled as it was, in the column it
had, opening its search. A workspace's new Home has these; a page made
before 0031 may still hold built-in rows, which the API shows as these, an
edit turns into one, and an export writes as one (as an import reads a
built-in card of a definition).

Warranties ending's search names no window: the ``warranty`` format lists
the workspace's own (Settings → Warranty ends soon) when its search has no
``warranty:`` term, so a change of the setting reaches the card.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.things.queries import MAINTENANCE_DUE_SHOWN, RECENTLY_ADDED_SHOWN
from app.contracts.dashboard import PRICE, CardAggregate, CardColumn
from db.models import DASHBOARD_BUILTINS


@dataclass(frozen=True)
class BuiltinCard:
    query: str
    aggregate: CardAggregate
    title: str
    column: CardColumn
    top_n: int | None = None
    field: str | None = None


def builtin_card(key: str) -> BuiltinCard:
    """The query card the built-in card ``key`` is."""

    narrow = CardColumn.NARROW
    cards = {
        "recently_added": BuiltinCard(
            "-is:place sort:added:desc",
            CardAggregate.TILES,
            "Recently added",
            CardColumn.WIDE,
            RECENTLY_ADDED_SHOWN,
        ),
        # Every top-level place, as many as a card shows.
        "places": BuiltinCard(
            "is:place !place sort:name", CardAggregate.PLACES, "Places", CardColumn.WIDE, 20
        ),
        "paid": BuiltinCard("status:owned", CardAggregate.SUM, "What it cost", narrow, field=PRICE),
        "warranties_ending": BuiltinCard(
            "status:owned sort:warranty",
            CardAggregate.WARRANTY,
            "Warranties ending",
            narrow,
            8,
        ),
        "maintenance_due": BuiltinCard(
            "status:owned", CardAggregate.DUE, "Maintenance due", narrow, MAINTENANCE_DUE_SHOWN
        ),
        "needs_attention": BuiltinCard(
            "status:owned", CardAggregate.MISSING, "Needs attention", narrow, 5
        ),
        "classes": BuiltinCard("", CardAggregate.CLASSES, "Classes", narrow, 6),
    }
    return cards[key]


def home_cards() -> list[BuiltinCard]:
    """A new Home's cards after its Counts, in the built-in order."""

    return [builtin_card(key) for key in DASHBOARD_BUILTINS]
