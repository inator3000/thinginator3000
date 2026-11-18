"""dashboard card formats: a query card in the look of a built-in card

Revision ID: 0031_dashboard_card_formats
Revises: 0030_dashboards_v2
Create Date: 2026-11-18 03:00:00.000000

A ``query`` card's ``aggregate`` may also be one of the formats the built-in
cards are drawn in: ``tiles`` (Recently added), ``places`` (Places),
``warranty`` (Warranties ending), ``due`` (Maintenance due), ``missing``
(Needs attention) and ``classes`` (Classes). Each takes ``top_n`` and no
field, as ``rows`` does. Only the three check constraints on the aggregate
change; no row is touched, and the built-in rows stay as they are.

The downgrade makes every card of a format a ``rows`` card of the same
search, title and ``top_n`` (the Things it showed, as plain rows), then
puts the constraints back.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0031_dashboard_card_formats"
down_revision: Union[str, Sequence[str], None] = "0030_dashboards_v2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# As this revision has them: a later one may change the code's.
FORMATS = ("tiles", "places", "warranty", "due", "missing", "classes")


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _constraints(formats: tuple[str, ...]) -> tuple[tuple[str, str], ...]:
    return (
        (
            "ck_dashboard_cards_aggregate",
            "aggregate IS NULL OR aggregate IN"
            f" ({_quoted(('count', 'sum', 'avg', 'top', 'rows', *formats))})",
        ),
        (
            "ck_dashboard_cards_field",
            "kind IN ('builtin', 'group')"
            f" OR (aggregate IN ({_quoted(('count', 'rows', *formats))})) = (field IS NULL)",
        ),
        (
            "ck_dashboard_cards_top_n",
            "kind IN ('builtin', 'group')"
            f" OR (aggregate IN ({_quoted(('top', 'rows', *formats))})) = (top_n IS NOT NULL)",
        ),
    )


def _replace(formats: tuple[str, ...]) -> None:
    for name, condition in _constraints(formats):
        op.drop_constraint(name, "dashboard_cards", type_="check")
        op.create_check_constraint(name, "dashboard_cards", condition)


def upgrade() -> None:
    _replace(FORMATS)


def downgrade() -> None:
    op.execute(
        f"UPDATE dashboard_cards SET aggregate = 'rows' WHERE aggregate IN ({_quoted(FORMATS)})"
    )
    _replace(())
