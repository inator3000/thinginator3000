"""dashboards v2: dashboards (pages), cards from a search, groups of tiles, charts

Revision ID: 0030_dashboards_v2
Revises: 0029_maintenance_digest
Create Date: 2026-11-17 17:00:00.000000

New tables:

- ``dashboards``: a workspace's dashboards. ``owner_id`` NULL is shared by
  its members; set, it is that member's own and goes with the membership.
- ``dashboard_tiles``: the tiles of a ``group`` card.
- ``dashboard_last_opened``: the dashboard a member opened last in a workspace.

``dashboard_cards`` gains its dashboard, its ``column`` (``wide`` or
``narrow``), ``span`` (one column or the whole ``row``), ``click_through``,
a search (``query``) and a chart's ``chart_by``/``chart_step``/``chart_steps``.
Its kinds become ``builtin``, ``query``, ``group`` and ``chart``.

The conversion, in the migration's transaction, loses nothing:

1. Every workspace gets one shared dashboard, "Home", and every card is on it.
2. Each card's column is the one the page gave it: Counts, Recently added,
   Places and a list card's top in the wide one, the others in the narrow
   one. Counts runs across the row.
3. A list card becomes a ``query`` card of ``list:"<its list's name>"``
   (exactly the list's Things), called as it was (its title, else the
   list's name), with its aggregate, field and top. ``list_id`` stays, unread,
   so the downgrade can make it a list card again; its foreign key goes, as
   a card no longer goes with its list.
4. The built-in Counts becomes a ``group`` card without a title, of the four
   tiles the page shows: Things (+N this week), Places (N top level),
   Wanted and Gone.
5. The built-in cards a workspace had no row of (all of them where it
   never saved a layout) become rows after its others, in the built-in
   order, where v1 showed them.

The downgrade keeps each workspace's first shared dashboard: a query card
made from a list card (``list_id`` set, its list still there, a v1
aggregate) is a list card again, the first group card is the built-in
Counts again, the other built-in cards stay; every other card, tile and
dashboard is deleted, with columns, spans and click-through.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from inator_backend_kit import uuid7

# revision identifiers, used by Alembic.
revision: str = "0030_dashboards_v2"
down_revision: Union[str, Sequence[str], None] = "0029_maintenance_digest"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# As this revision has them: a later one may change the code's.
BUILTINS = (
    "recently_added",
    "places",
    "paid",
    "warranties_ending",
    "maintenance_due",
    "needs_attention",
    "classes",
)
WIDE_BUILTINS = ("counts", "recently_added", "places")
COUNTS_TILES = (
    # label, query, tone, note, note_query
    ("Things", "-is:place", None, "+{n} this week", "-is:place added>-7d"),
    ("Places", "is:place", None, "{n} top level", "is:place !place"),
    ("Wanted", "status:wanted -is:place", "brand", "to get later", None),
    ("Gone", "status:gone -is:place", None, "sold, given, thrown", None),
)
V1_BUILTINS = ("counts", *BUILTINS)


def _audit_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("created_by_id", sa.Uuid(), nullable=True),
        sa.Column("updated_by_id", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
    ]


def _list_query(name: str) -> str:
    escaped = name.replace("\\", "\\\\").replace('"', '\\"')
    return f'list:"{escaped}"'


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "dashboards",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("owner_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        *_audit_columns(),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "owner_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_dashboards_owner_membership",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "workspace_id", name="uq_dashboards_id_workspace"),
    )
    op.create_index(op.f("ix_dashboards_workspace_id"), "dashboards", ["workspace_id"])
    op.create_index(
        "ix_dashboards_workspace_owner_position",
        "dashboards",
        ["workspace_id", "owner_id", "position"],
    )
    op.create_table(
        "dashboard_last_opened",
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("dashboard_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["workspace_id", "user_id"],
            ["workspace_memberships.workspace_id", "workspace_memberships.user_id"],
            name="fk_dashboard_last_opened_membership",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["dashboard_id", "workspace_id"],
            ["dashboards.id", "dashboards.workspace_id"],
            name="fk_dashboard_last_opened_dashboard",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("workspace_id", "user_id"),
    )

    for name in (
        "ck_dashboard_cards_kind",
        "ck_dashboard_cards_builtin_key",
        "ck_dashboard_cards_shape",
        "ck_dashboard_cards_aggregate",
        "ck_dashboard_cards_field",
        "ck_dashboard_cards_top_n",
    ):
        op.drop_constraint(name, "dashboard_cards", type_="check")
    op.drop_constraint("fk_dashboard_cards_list_workspace", "dashboard_cards", type_="foreignkey")
    op.drop_index("uq_dashboard_cards_workspace_builtin", table_name="dashboard_cards")
    op.add_column("dashboard_cards", sa.Column("dashboard_id", sa.Uuid(), nullable=True))
    op.add_column(
        "dashboard_cards",
        sa.Column("column", sa.String(length=8), server_default="narrow", nullable=False),
    )
    op.add_column(
        "dashboard_cards",
        sa.Column("span", sa.String(length=8), server_default="column", nullable=False),
    )
    op.add_column(
        "dashboard_cards",
        sa.Column("click_through", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column("dashboard_cards", sa.Column("query", sa.String(length=500), nullable=True))
    op.add_column("dashboard_cards", sa.Column("chart_by", sa.String(length=8), nullable=True))
    op.add_column("dashboard_cards", sa.Column("chart_step", sa.String(length=8), nullable=True))
    op.add_column("dashboard_cards", sa.Column("chart_steps", sa.SmallInteger(), nullable=True))
    op.create_unique_constraint(
        "uq_dashboard_cards_id_workspace", "dashboard_cards", ["id", "workspace_id"]
    )

    op.create_table(
        "dashboard_tiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("card_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("label", sa.String(length=40), nullable=False),
        sa.Column("query", sa.String(length=500), nullable=False),
        sa.Column("aggregate", sa.String(length=8), nullable=False),
        sa.Column("field", sa.String(length=401), nullable=True),
        sa.Column("tone", sa.String(length=8), nullable=True),
        sa.Column("note", sa.String(length=60), nullable=True),
        sa.Column("note_query", sa.String(length=500), nullable=True),
        *_audit_columns(),
        sa.CheckConstraint(
            "aggregate IN ('count', 'sum', 'avg')", name="ck_dashboard_tiles_aggregate"
        ),
        sa.CheckConstraint(
            "(aggregate = 'count') = (field IS NULL)", name="ck_dashboard_tiles_field"
        ),
        sa.CheckConstraint("tone IS NULL OR tone = 'brand'", name="ck_dashboard_tiles_tone"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["card_id", "workspace_id"],
            ["dashboard_cards.id", "dashboard_cards.workspace_id"],
            name="fk_dashboard_tiles_card_workspace",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dashboard_tiles_workspace_id"), "dashboard_tiles", ["workspace_id"])
    op.create_index("ix_dashboard_tiles_card_position", "dashboard_tiles", ["card_id", "position"])

    _convert()

    op.alter_column("dashboard_cards", "dashboard_id", nullable=False)
    op.create_foreign_key(
        "fk_dashboard_cards_dashboard_workspace",
        "dashboard_cards",
        "dashboards",
        ["dashboard_id", "workspace_id"],
        ["id", "workspace_id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "ix_dashboard_cards_dashboard_position", "dashboard_cards", ["dashboard_id", "position"]
    )
    op.create_index(
        "uq_dashboard_cards_dashboard_builtin",
        "dashboard_cards",
        ["dashboard_id", "builtin_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NOT NULL"),
    )
    builtins = ", ".join(f"'{key}'" for key in BUILTINS)
    for name, condition in (
        ("ck_dashboard_cards_kind", "kind IN ('builtin', 'query', 'group', 'chart')"),
        ("ck_dashboard_cards_builtin_key", f"builtin_key IS NULL OR builtin_key IN ({builtins})"),
        ("ck_dashboard_cards_column", "\"column\" IN ('wide', 'narrow')"),
        ("ck_dashboard_cards_span", "span IN ('column', 'row')"),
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
            "kind IN ('builtin', 'group') OR (aggregate IN ('top', 'rows')) = (top_n IS NOT NULL)",
        ),
        (
            "ck_dashboard_cards_chart",
            "(chart_by IS NULL AND chart_step IS NULL AND chart_steps IS NULL)"
            " OR (chart_by IN ('bought', 'added') AND chart_step IN ('week', 'month', 'year')"
            " AND chart_steps BETWEEN 1 AND 60)",
        ),
    ):
        op.create_check_constraint(name, "dashboard_cards", condition)


def _convert() -> None:
    bind = op.get_bind()
    workspaces = [row.id for row in bind.execute(sa.text("SELECT id FROM workspaces"))]
    for workspace_id in workspaces:
        dashboard_id = uuid7()
        bind.execute(
            sa.text(
                "INSERT INTO dashboards (id, workspace_id, owner_id, name, position)"
                " VALUES (:id, :workspace, NULL, 'Home', 0)"
            ),
            {"id": dashboard_id, "workspace": workspace_id},
        )
        # v1 showed each built-in card it had no row of after its rows, in the
        # built-in order (all of them where it had none): they become rows there.
        held = {
            row.builtin_key
            for row in bind.execute(
                sa.text(
                    "SELECT builtin_key FROM dashboard_cards"
                    " WHERE workspace_id = :workspace AND kind = 'builtin'"
                ),
                {"workspace": workspace_id},
            )
        }
        after = bind.execute(
            sa.text(
                "SELECT coalesce(max(position) + 1, 0) FROM dashboard_cards"
                " WHERE workspace_id = :workspace"
            ),
            {"workspace": workspace_id},
        ).scalar_one()
        for position, key in enumerate(
            (key for key in V1_BUILTINS if key not in held), start=after
        ):
            bind.execute(
                sa.text(
                    "INSERT INTO dashboard_cards (id, workspace_id, kind, builtin_key,"
                    " position, hidden) VALUES (:id, :workspace, 'builtin', :key,"
                    " :position, false)"
                ),
                {"id": uuid7(), "workspace": workspace_id, "key": key, "position": position},
            )
        bind.execute(
            sa.text(
                "UPDATE dashboard_cards SET dashboard_id = :dashboard WHERE workspace_id = :workspace"
            ),
            {"dashboard": dashboard_id, "workspace": workspace_id},
        )

    wide = ", ".join(f"'{key}'" for key in WIDE_BUILTINS)
    bind.execute(
        sa.text(
            'UPDATE dashboard_cards SET "column" = CASE'
            f" WHEN kind = 'builtin' AND builtin_key IN ({wide}) THEN 'wide'"
            " WHEN kind = 'list' AND aggregate = 'top' THEN 'wide'"
            " ELSE 'narrow' END,"
            " span = CASE WHEN builtin_key = 'counts' THEN 'row' ELSE 'column' END"
        )
    )

    cards = bind.execute(
        sa.text(
            "SELECT c.id, c.title, l.name FROM dashboard_cards c"
            " JOIN lists l ON l.id = c.list_id AND l.workspace_id = c.workspace_id"
            " WHERE c.kind = 'list'"
        )
    ).all()
    for card in cards:
        bind.execute(
            sa.text(
                "UPDATE dashboard_cards SET kind = 'query', query = :query,"
                " title = coalesce(title, :name) WHERE id = :id"
            ),
            {"id": card.id, "query": _list_query(card.name), "name": card.name},
        )

    counts = bind.execute(
        sa.text(
            "SELECT id, workspace_id FROM dashboard_cards"
            " WHERE kind = 'builtin' AND builtin_key = 'counts'"
        )
    ).all()
    for card in counts:
        bind.execute(
            sa.text("UPDATE dashboard_cards SET kind = 'group', builtin_key = NULL WHERE id = :id"),
            {"id": card.id},
        )
        for position, (label, query, tone, note, note_query) in enumerate(COUNTS_TILES):
            bind.execute(
                sa.text(
                    "INSERT INTO dashboard_tiles (id, workspace_id, card_id, position, label,"
                    " query, aggregate, field, tone, note, note_query) VALUES (:id, :workspace,"
                    " :card, :position, :label, :query, 'count', NULL, :tone, :note, :note_query)"
                ),
                {
                    "id": uuid7(),
                    "workspace": card.workspace_id,
                    "card": card.id,
                    "position": position,
                    "label": label,
                    "query": query,
                    "tone": tone,
                    "note": note,
                    "note_query": note_query,
                },
            )


def downgrade() -> None:
    """Downgrade schema."""
    bind = op.get_bind()
    for name in (
        "ck_dashboard_cards_kind",
        "ck_dashboard_cards_builtin_key",
        "ck_dashboard_cards_column",
        "ck_dashboard_cards_span",
        "ck_dashboard_cards_aggregate",
        "ck_dashboard_cards_shape",
        "ck_dashboard_cards_field",
        "ck_dashboard_cards_top_n",
        "ck_dashboard_cards_chart",
    ):
        op.drop_constraint(name, "dashboard_cards", type_="check")
    op.drop_index("uq_dashboard_cards_dashboard_builtin", table_name="dashboard_cards")
    op.drop_index("ix_dashboard_cards_dashboard_position", table_name="dashboard_cards")

    # Each workspace's first shared dashboard stays; every other goes with its cards.
    bind.execute(
        sa.text(
            "DELETE FROM dashboard_cards c WHERE c.dashboard_id IS DISTINCT FROM ("
            " SELECT d.id FROM dashboards d WHERE d.workspace_id = c.workspace_id"
            " AND d.owner_id IS NULL ORDER BY d.position, d.id LIMIT 1)"
        )
    )
    # The first group is Counts again.
    bind.execute(
        sa.text(
            "UPDATE dashboard_cards c SET kind = 'builtin', builtin_key = 'counts', title = NULL"
            " WHERE c.id IN (SELECT DISTINCT ON (g.workspace_id) g.id FROM dashboard_cards g"
            " WHERE g.kind = 'group' ORDER BY g.workspace_id, g.position, g.id)"
        )
    )
    # A query card made from a list card, with its list and a v1 aggregate, is one again,
    # untitled where its title is its list's name.
    bind.execute(
        sa.text(
            "UPDATE dashboard_cards c SET kind = 'list', query = NULL,"
            " title = CASE WHEN c.title = l.name THEN NULL ELSE c.title END"
            " FROM lists l WHERE l.id = c.list_id AND l.workspace_id = c.workspace_id"
            " AND c.kind = 'query' AND c.aggregate IN ('count', 'sum', 'avg', 'top')"
        )
    )
    bind.execute(sa.text("DELETE FROM dashboard_cards WHERE kind IN ('query', 'group', 'chart')"))

    op.drop_index("ix_dashboard_tiles_card_position", table_name="dashboard_tiles")
    op.drop_index(op.f("ix_dashboard_tiles_workspace_id"), table_name="dashboard_tiles")
    op.drop_table("dashboard_tiles")
    op.drop_constraint("uq_dashboard_cards_id_workspace", "dashboard_cards", type_="unique")
    op.drop_constraint(
        "fk_dashboard_cards_dashboard_workspace", "dashboard_cards", type_="foreignkey"
    )
    for column in (
        "chart_steps",
        "chart_step",
        "chart_by",
        "query",
        "click_through",
        "span",
        "column",
        "dashboard_id",
    ):
        op.drop_column("dashboard_cards", column)
    op.drop_table("dashboard_last_opened")
    op.drop_index("ix_dashboards_workspace_owner_position", table_name="dashboards")
    op.drop_index(op.f("ix_dashboards_workspace_id"), table_name="dashboards")
    op.drop_table("dashboards")

    op.create_foreign_key(
        "fk_dashboard_cards_list_workspace",
        "dashboard_cards",
        "lists",
        ["list_id", "workspace_id"],
        ["id", "workspace_id"],
        ondelete="CASCADE",
    )
    op.create_index(
        "uq_dashboard_cards_workspace_builtin",
        "dashboard_cards",
        ["workspace_id", "builtin_key"],
        unique=True,
        postgresql_where=sa.text("builtin_key IS NOT NULL"),
    )
    v1_builtins = ", ".join(f"'{key}'" for key in V1_BUILTINS)
    for name, condition in (
        ("ck_dashboard_cards_kind", "kind IN ('builtin', 'list')"),
        (
            "ck_dashboard_cards_builtin_key",
            f"builtin_key IS NULL OR builtin_key IN ({v1_builtins})",
        ),
        (
            "ck_dashboard_cards_shape",
            "(kind = 'builtin' AND builtin_key IS NOT NULL AND list_id IS NULL"
            " AND aggregate IS NULL AND field IS NULL AND top_n IS NULL AND title IS NULL)"
            " OR (kind = 'list' AND builtin_key IS NULL AND list_id IS NOT NULL"
            " AND aggregate IS NOT NULL)",
        ),
        (
            "ck_dashboard_cards_aggregate",
            "aggregate IS NULL OR aggregate IN ('count', 'sum', 'avg', 'top')",
        ),
        (
            "ck_dashboard_cards_field",
            "(aggregate = 'count') = (field IS NULL) OR kind = 'builtin'",
        ),
        (
            "ck_dashboard_cards_top_n",
            "(aggregate = 'top') = (top_n IS NOT NULL) OR kind = 'builtin'",
        ),
    ):
        op.create_check_constraint(name, "dashboard_cards", condition)
