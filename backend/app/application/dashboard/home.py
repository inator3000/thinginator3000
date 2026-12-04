"""A workspace's new Home: after its Counts, these query cards, each its
search in its format (``formats``), titled, in its column, opening its search.
Some have an icon of the app's as their own: What it cost ``price`` (the
picker's Price, a wallet), Places ``storage`` and Classes ``categories``
(the menu's), Needs attention ``warning``; the others none of their own,
each drawing its kind's. A Home made before keeps its cards as they are.

Warranties ending's search names no window: the ``warranty`` format lists
the workspace's own (Settings → Warranty ends soon) when its search has no
``warranty:`` term, so a change of the setting reaches the card.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.application.things.queries import MAINTENANCE_DUE_SHOWN, RECENTLY_ADDED_SHOWN
from app.contracts.dashboard import PRICE, CardAggregate, CardColumn


@dataclass(frozen=True)
class HomeCard:
    query: str
    aggregate: CardAggregate
    title: str
    column: CardColumn
    top_n: int | None = None
    field: str | None = None
    icon: str | None = None


_NARROW = CardColumn.NARROW

HOME_CARDS = (
    HomeCard(
        "sort:added:desc",
        CardAggregate.TILES,
        "Recently added",
        CardColumn.WIDE,
        RECENTLY_ADDED_SHOWN,
    ),
    # Every top-level Thing that holds Things, as many as a card shows.
    HomeCard(
        "has:children !place sort:name",
        CardAggregate.PLACES,
        "Places",
        CardColumn.WIDE,
        20,
        icon="storage",
    ),
    HomeCard("status:owned", CardAggregate.SUM, "What it cost", _NARROW, field=PRICE, icon="price"),
    HomeCard("status:owned sort:warranty", CardAggregate.WARRANTY, "Warranties ending", _NARROW, 8),
    HomeCard("status:owned", CardAggregate.DUE, "Maintenance due", _NARROW, MAINTENANCE_DUE_SHOWN),
    HomeCard("status:owned", CardAggregate.MISSING, "Needs attention", _NARROW, 5, icon="warning"),
    HomeCard("", CardAggregate.CLASSES, "Classes", _NARROW, 6, icon="categories"),
)
