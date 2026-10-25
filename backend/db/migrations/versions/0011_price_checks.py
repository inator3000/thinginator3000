"""price checks: a Thing's price is not negative, a priced Thing has a currency, currencies are ISO codes

Revision ID: 0011_price_checks
Revises: 0010_single_line_values
Create Date: 2026-10-25 20:30:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011_price_checks"
down_revision: Union[str, Sequence[str], None] = "0010_single_line_values"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CURRENCY_CODE = "length(currency) = 3 AND upper(currency) = currency"


def upgrade() -> None:
    """Upgrade schema."""
    if op.get_bind().dialect.name == "sqlite":
        # SQLite cannot add a constraint to an existing table (the tests build
        # their SQLite schema from the models, which carry the checks).
        return
    # The API has always given a priced Thing the workspace's default
    # currency; a row written some other way would now stop the migration.
    # It gets that same currency (value totals skipped it until now).
    op.execute(
        "UPDATE things SET currency = workspaces.default_currency FROM workspaces"
        " WHERE workspaces.id = things.workspace_id"
        " AND things.price IS NOT NULL AND things.currency IS NULL"
    )
    op.create_check_constraint("ck_things_price", "things", "price IS NULL OR price >= 0")
    op.create_check_constraint(
        "ck_things_currency", "things", f"currency IS NULL OR ({CURRENCY_CODE})"
    )
    op.create_check_constraint(
        "ck_things_priced_currency", "things", "price IS NULL OR currency IS NOT NULL"
    )
    op.create_check_constraint(
        "ck_thing_imports_currency", "thing_imports", f"currency IS NULL OR ({CURRENCY_CODE})"
    )


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name == "sqlite":
        return
    op.drop_constraint("ck_thing_imports_currency", "thing_imports", type_="check")
    op.drop_constraint("ck_things_priced_currency", "things", type_="check")
    op.drop_constraint("ck_things_currency", "things", type_="check")
    op.drop_constraint("ck_things_price", "things", type_="check")
