"""url fields: a class field may hold a web link, and a Thing has a built-in Link

Revision ID: 0016_url_fields
Revises: 0015_event_saves
Create Date: 2026-11-10 23:30:00.000000

``class_fields.field_type`` takes ``url`` as well: its values are
``thing_field_values.text_value`` like a text field's. ``things.link`` is new
and nullable: Purchase & warranty's Link (where it was bought online). No
existing row changes: every field keeps its type, every Thing starts without
a link.
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0016_url_fields"
down_revision: Union[str, Sequence[str], None] = "0015_event_saves"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("things", sa.Column("link", sa.String(length=2000), nullable=True))
    if op.get_bind().dialect.name == "sqlite":
        # SQLite cannot change a constraint of an existing table (the tests
        # build their SQLite schema from the models, which carry the check).
        return
    op.drop_constraint("ck_class_fields_type", "class_fields", type_="check")
    op.create_check_constraint(
        "ck_class_fields_type", "class_fields", "field_type IN ('text', 'number', 'url', 'item')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    if op.get_bind().dialect.name != "sqlite":
        # With a url field left the narrower check fails and the downgrade
        # stops: no field's type is guessed here. Retype or delete them first.
        op.drop_constraint("ck_class_fields_type", "class_fields", type_="check")
        op.create_check_constraint(
            "ck_class_fields_type", "class_fields", "field_type IN ('text', 'number', 'item')"
        )
    op.drop_column("things", "link")
