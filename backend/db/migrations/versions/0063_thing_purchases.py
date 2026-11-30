"""purchases: a Thing bought more than once keeps each purchase

Revision ID: 0063_thing_purchases
Revises: 0062_counted_classes
Create Date: 2026-11-30 19:40:00

``thing_purchases``: one row per purchase of a Thing (day, vendor, link,
quantity, what they cost together and its currency, an optional receipt among
the Thing's documents).

Each Thing with a purchase recorded (a day, a price, a vendor or a link) gets
it as its one purchase row: its quantity is the Thing's, its total the price of
one times that quantity (``total`` holds any price of one times any
quantity up to a million; a product past its bound is left without a total),
its currency the Thing's; it is the purchase the Thing shows
(``shown``). The Thing's own purchase columns stay as they are and keep reading
as that purchase (expand: no column is dropped here).

Idempotent: a table or index that exists already (a rerun after a partial
upgrade) is left as it is, and a Thing that has a purchase row already gets no
second one. The downgrade drops the table; the Things keep their latest
purchase in their own columns.
"""

from collections.abc import Sequence
from decimal import Decimal

import sqlalchemy as sa
from alembic import op
from inator_backend_kit import uuid7

# revision identifiers, used by Alembic.
revision: str = "0063_thing_purchases"
down_revision: str | Sequence[str] | None = "0062_counted_classes"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLE = "thing_purchases"
PAGE = 500
# The largest ``total`` (Numeric(20, 2)); a Thing's price times a quantity past
# it is moved without a total rather than stopping the upgrade.
TOTAL_MAX = Decimal("999999999999999999.99")


def _tables() -> set[str]:
    return set(sa.inspect(op.get_bind()).get_table_names())


def _indexes(table: str) -> set[str]:
    return {index["name"] for index in sa.inspect(op.get_bind()).get_indexes(table)}


def _create() -> None:
    if TABLE not in _tables():
        op.create_table(
            TABLE,
            sa.Column("id", sa.Uuid(), nullable=False),
            sa.Column("workspace_id", sa.Uuid(), nullable=False),
            sa.Column("thing_id", sa.Uuid(), nullable=False),
            sa.Column("purchased_at", sa.Date(), nullable=True),
            sa.Column("vendor", sa.String(length=200), nullable=True),
            sa.Column("link", sa.String(length=2000), nullable=True),
            sa.Column("quantity", sa.Integer(), server_default="1", nullable=False),
            sa.Column("total", sa.Numeric(20, 2), nullable=True),
            sa.Column("currency", sa.String(length=3), nullable=True),
            sa.Column("shown", sa.Boolean(), server_default=sa.false(), nullable=False),
            sa.Column("receipt_file_id", sa.Uuid(), nullable=True),
            sa.Column(
                "created_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column(
                "updated_at",
                sa.DateTime(timezone=True),
                server_default=sa.func.now(),
                nullable=False,
            ),
            sa.Column("created_by_id", sa.Uuid(), nullable=True),
            sa.Column("updated_by_id", sa.Uuid(), nullable=True),
            sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"], ondelete="CASCADE"),
            sa.ForeignKeyConstraint(["created_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
            sa.ForeignKeyConstraint(
                ["thing_id", "workspace_id"],
                ["things.id", "things.workspace_id"],
                name="fk_thing_purchases_thing_workspace",
                ondelete="CASCADE",
            ),
            sa.ForeignKeyConstraint(
                ["receipt_file_id"],
                ["thing_files.id"],
                name="fk_thing_purchases_receipt",
                ondelete="SET NULL",
            ),
            sa.CheckConstraint("quantity >= 1", name="ck_thing_purchases_quantity"),
            sa.CheckConstraint("total IS NULL OR total >= 0", name="ck_thing_purchases_total"),
            sa.CheckConstraint(
                "currency IS NULL OR (length(currency) = 3 AND upper(currency) = currency)",
                name="ck_thing_purchases_currency",
            ),
            sa.CheckConstraint(
                "total IS NULL OR currency IS NOT NULL",
                name="ck_thing_purchases_priced_currency",
            ),
            sa.PrimaryKeyConstraint("id"),
        )
    indexes = _indexes(TABLE)
    if "ix_thing_purchases_workspace_id" not in indexes:
        op.create_index("ix_thing_purchases_workspace_id", TABLE, ["workspace_id"])
    if "ix_thing_purchases_workspace_thing" not in indexes:
        op.create_index("ix_thing_purchases_workspace_thing", TABLE, ["workspace_id", "thing_id"])
    if "ix_thing_purchases_receipt" not in indexes:
        op.create_index("ix_thing_purchases_receipt", TABLE, ["receipt_file_id"])
    if "ux_thing_purchases_shown" not in indexes:
        op.create_index(
            "ux_thing_purchases_shown",
            TABLE,
            ["workspace_id", "thing_id"],
            unique=True,
            postgresql_where=sa.text("shown"),
            sqlite_where=sa.text("shown"),
        )


def _move_purchases() -> int:
    bind = op.get_bind()
    things = sa.table(
        "things",
        sa.column("id", sa.Uuid()),
        sa.column("workspace_id", sa.Uuid()),
        sa.column("quantity", sa.Integer()),
        sa.column("purchased_at", sa.Date()),
        sa.column("price", sa.Numeric(14, 2)),
        sa.column("currency", sa.String()),
        sa.column("vendor", sa.String()),
        sa.column("link", sa.String()),
        sa.column("created_by_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
    )
    purchases = sa.table(
        TABLE,
        sa.column("id", sa.Uuid()),
        sa.column("workspace_id", sa.Uuid()),
        sa.column("thing_id", sa.Uuid()),
        sa.column("purchased_at", sa.Date()),
        sa.column("vendor", sa.String()),
        sa.column("link", sa.String()),
        sa.column("quantity", sa.Integer()),
        sa.column("total", sa.Numeric(20, 2)),
        sa.column("currency", sa.String()),
        sa.column("shown", sa.Boolean()),
        sa.column("created_by_id", sa.Uuid()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    held = sa.select(purchases.c.id).where(
        purchases.c.thing_id == things.c.id, purchases.c.workspace_id == things.c.workspace_id
    )
    recorded = (
        sa.select(things)
        .where(
            sa.or_(
                things.c.purchased_at.is_not(None),
                things.c.price.is_not(None),
                things.c.vendor.is_not(None),
                things.c.link.is_not(None),
            ),
            ~sa.exists(held),
        )
        .order_by(things.c.id)
    )
    moved = 0
    after = None
    while True:
        page = recorded if after is None else recorded.where(things.c.id > after)
        rows = bind.execute(page.limit(PAGE)).all()
        if not rows:
            return moved
        after = rows[-1].id
        made = []
        for row in rows:
            quantity = max(row.quantity or 1, 1)
            total = None if row.price is None else row.price * quantity
            made.append(
                {
                    "id": uuid7(),
                    "workspace_id": row.workspace_id,
                    "thing_id": row.id,
                    "purchased_at": row.purchased_at,
                    "vendor": row.vendor,
                    "link": row.link,
                    "quantity": quantity,
                    "total": total if total is not None and total <= TOTAL_MAX else None,
                    "currency": row.currency,
                    "shown": True,
                    "created_by_id": row.created_by_id,
                    "created_at": row.created_at,
                    "updated_at": row.created_at,
                }
            )
        bind.execute(purchases.insert(), made)
        moved += len(made)


def upgrade() -> None:
    """Upgrade schema."""
    _create()
    _move_purchases()


def downgrade() -> None:
    """Downgrade schema."""
    if TABLE in _tables():
        op.drop_table(TABLE)
