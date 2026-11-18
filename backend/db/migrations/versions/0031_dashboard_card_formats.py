"""dashboard card formats: every built-in card is a query card in its format

Revision ID: 0031_dashboard_card_formats
Revises: 0030_dashboards_v2
Create Date: 2026-11-18 03:00:00.000000

A ``query`` card's ``aggregate`` may also be one of the formats the built-in
cards were drawn in: ``tiles`` (Recently added), ``places`` (Places),
``warranty`` (Warranties ending), ``due`` (Maintenance due), ``missing``
(Needs attention) and ``classes`` (Classes). Each takes ``top_n`` and no
field, as ``rows`` does.

Every ``builtin`` row becomes the query card it is (``BUILTINS``: its search,
format, field, how many it shows and title), keeping its id, page, place,
column, span, click-through and whether it is hidden. Then the ``builtin``
kind goes, with ``builtin_key``, its check and its unique index.

The downgrade puts ``builtin_key`` back and makes the first card of a page
that is exactly a built-in card's query card that built-in row again; any
other card of a format is a ``rows`` card of the same search, title and
``top_n`` (the Things it showed, as plain rows).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0031_dashboard_card_formats"
down_revision: Union[str, Sequence[str], None] = "0030_dashboards_v2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# As this revision has them: a later one may change the code's.
FORMATS = ("tiles", "places", "warranty", "due", "missing", "classes")
# Each built-in card as its query card: query, aggregate, field, top_n, title.
BUILTINS = {
    "recently_added": ("-is:place sort:added:desc", "tiles", None, 10, "Recently added"),
    "places": ("is:place !place sort:name", "places", None, 20, "Places"),
    "paid": ("status:owned", "sum", "price", None, "What it cost"),
    "warranties_ending": ("status:owned sort:warranty", "warranty", None, 8, "Warranties ending"),
    "maintenance_due": ("status:owned", "due", None, 8, "Maintenance due"),
    "needs_attention": ("status:owned", "missing", None, 5, "Needs attention"),
    "classes": ("", "classes", None, 6, "Classes"),
}
CHANGED = (
    "ck_dashboard_cards_kind",
    "ck_dashboard_cards_aggregate",
    "ck_dashboard_cards_shape",
    "ck_dashboard_cards_field",
    "ck_dashboard_cards_top_n",
)
UNIQUE_BUILTIN = "uq_dashboard_cards_dashboard_builtin"
CHECK_BUILTIN = "ck_dashboard_cards_builtin_key"


def _quoted(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _card(key: str) -> dict:
    query, aggregate, field, top_n, title = BUILTINS[key]
    return {
        "key": key,
        "query": query,
        "aggregate": aggregate,
        "field": field,
        "top_n": top_n,
        "title": title,
    }


def _create_checks(constraints: tuple[tuple[str, str], ...]) -> None:
    for name, condition in constraints:
        op.create_check_constraint(name, "dashboard_cards", condition)


def upgrade() -> None:
    bind = op.get_bind()
    for name in (*CHANGED, CHECK_BUILTIN):
        op.drop_constraint(name, "dashboard_cards", type_="check")
    op.drop_index(UNIQUE_BUILTIN, table_name="dashboard_cards")
    for key in BUILTINS:
        bind.execute(
            sa.text(
                "UPDATE dashboard_cards SET kind = 'query', builtin_key = NULL,"
                " query = :query, aggregate = :aggregate, field = :field, top_n = :top_n,"
                " title = :title WHERE kind = 'builtin' AND builtin_key = :key"
            ),
            _card(key),
        )
    left = bind.execute(
        sa.text("SELECT count(*) FROM dashboard_cards WHERE kind = 'builtin'")
    ).scalar_one()
    if left:
        raise RuntimeError(f"{left} built-in dashboard cards of no known key")
    op.drop_column("dashboard_cards", "builtin_key")
    _create_checks(
        (
            ("ck_dashboard_cards_kind", "kind IN ('query', 'group', 'chart')"),
            (
                "ck_dashboard_cards_aggregate",
                "aggregate IS NULL OR aggregate IN"
                f" ({_quoted(('count', 'sum', 'avg', 'top', 'rows', *FORMATS))})",
            ),
            (
                "ck_dashboard_cards_shape",
                "(kind = 'query' AND query IS NOT NULL AND aggregate IS NOT NULL"
                " AND chart_by IS NULL)"
                " OR (kind = 'group' AND list_id IS NULL AND query IS NULL"
                " AND aggregate IS NULL AND field IS NULL AND top_n IS NULL AND chart_by IS NULL)"
                " OR (kind = 'chart' AND list_id IS NULL AND query IS NOT NULL"
                " AND aggregate IN ('count', 'sum') AND top_n IS NULL AND chart_by IS NOT NULL)",
            ),
            (
                "ck_dashboard_cards_field",
                "kind = 'group'"
                f" OR (aggregate IN ({_quoted(('count', 'rows', *FORMATS))})) = (field IS NULL)",
            ),
            (
                "ck_dashboard_cards_top_n",
                "kind = 'group'"
                f" OR (aggregate IN ({_quoted(('top', 'rows', *FORMATS))})) = (top_n IS NOT NULL)",
            ),
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    for name in CHANGED:
        op.drop_constraint(name, "dashboard_cards", type_="check")
    op.add_column("dashboard_cards", sa.Column("builtin_key", sa.String(length=24), nullable=True))
    for key in BUILTINS:
        # A page holds each built-in card once: its first such card by place.
        bind.execute(
            sa.text(
                "UPDATE dashboard_cards SET kind = 'builtin', builtin_key = :key, query = NULL,"
                " aggregate = NULL, field = NULL, top_n = NULL, title = NULL"
                " WHERE id IN (SELECT DISTINCT ON (dashboard_id) id FROM dashboard_cards"
                " WHERE kind = 'query' AND list_id IS NULL AND query = :query"
                " AND aggregate = :aggregate AND field IS NOT DISTINCT FROM :field"
                " AND top_n IS NOT DISTINCT FROM :top_n AND title = :title"
                " ORDER BY dashboard_id, position, id)"
            ),
            _card(key),
        )
    bind.execute(
        sa.text(
            f"UPDATE dashboard_cards SET aggregate = 'rows' WHERE aggregate IN ({_quoted(FORMATS)})"
        )
    )
    op.create_index(
        UNIQUE_BUILTIN,
        "dashboard_cards",
        ["dashboard_id", "builtin_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NOT NULL"),
    )
    _create_checks(
        (
            ("ck_dashboard_cards_kind", "kind IN ('builtin', 'query', 'group', 'chart')"),
            (CHECK_BUILTIN, f"builtin_key IS NULL OR builtin_key IN ({_quoted(tuple(BUILTINS))})"),
            (
                "ck_dashboard_cards_aggregate",
                "aggregate IS NULL OR aggregate IN ('count', 'sum', 'avg', 'top', 'rows')",
            ),
            (
                "ck_dashboard_cards_shape",
                "(kind = 'builtin' AND builtin_key IS NOT NULL AND list_id IS NULL"
                " AND aggregate IS NULL AND field IS NULL AND top_n IS NULL AND title IS NULL"
                " AND query IS NULL AND chart_by IS NULL)"
                " OR (kind = 'query' AND builtin_key IS NULL AND query IS NOT NULL"
                " AND aggregate IS NOT NULL AND chart_by IS NULL)"
                " OR (kind = 'group' AND builtin_key IS NULL AND list_id IS NULL"
                " AND query IS NULL AND aggregate IS NULL AND field IS NULL AND top_n IS NULL"
                " AND chart_by IS NULL)"
                " OR (kind = 'chart' AND builtin_key IS NULL AND list_id IS NULL"
                " AND query IS NOT NULL AND aggregate IN ('count', 'sum') AND top_n IS NULL"
                " AND chart_by IS NOT NULL)",
            ),
            (
                "ck_dashboard_cards_field",
                "kind IN ('builtin', 'group') OR (aggregate IN ('count', 'rows')) = (field IS NULL)",
            ),
            (
                "ck_dashboard_cards_top_n",
                "kind IN ('builtin', 'group')"
                " OR (aggregate IN ('top', 'rows')) = (top_n IS NOT NULL)",
            ),
        )
    )
