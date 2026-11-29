"""date, choice and boolean fields: three more types a class field may have

Revision ID: 0055_date_choice_boolean_fields
Revises: 0054_oidc_identity_picture
Create Date: 2026-11-29 20:30:00

``class_fields.field_type`` takes ``date``, ``choice`` and ``boolean`` as
well; their values are ``thing_field_values.text_value`` like a text
field's. ``class_fields.options`` is new and nullable: a choice field's list.
No existing row changes: every field keeps its type, and none has options.

Additive and idempotent: a column that exists already (a rerun after a
partial upgrade) is left as it is. The downgrade stops while a field of a new
type is left (the narrower check fails): no field's type is guessed here.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0055_date_choice_boolean_fields"
down_revision: Union[str, Sequence[str], None] = "0054_oidc_identity_picture"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NEW = "field_type IN ('text', 'number', 'url', 'date', 'choice', 'boolean', 'item')"
_OLD = "field_type IN ('text', 'number', 'url', 'item')"


def _columns() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("class_fields")}


def upgrade() -> None:
    """Upgrade schema."""
    if "options" not in _columns():
        op.add_column(
            "class_fields",
            sa.Column(
                "options",
                sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
                nullable=True,
            ),
        )
    if op.get_bind().dialect.name == "sqlite":
        # SQLite cannot change a constraint of an existing table (the tests
        # build their SQLite schema from the models, which carry the check).
        return
    op.drop_constraint("ck_class_fields_type", "class_fields", type_="check")
    op.create_check_constraint("ck_class_fields_type", "class_fields", _NEW)


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("ck_class_fields_type", "class_fields", type_="check")
        op.create_check_constraint("ck_class_fields_type", "class_fields", _OLD)
    if "options" in _columns():
        op.drop_column("class_fields", "options")
