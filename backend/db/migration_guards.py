"""Downgrades that would lose what members made, refused before they commit.

``0030_dashboards_v2``'s downgrade keeps each workspace's first shared
dashboard and deletes every other page, every member's own pages and every
chart, group and search card v1 has no shape for. Its file is frozen
history, so the refusal is here: ``env.py`` runs it after each migration
step, inside the one transaction every step runs in, and raising there
rolls the whole downgrade back.
"""

from __future__ import annotations

import logging
import os

import sqlalchemy as sa

DASHBOARDS_V2 = "0030_dashboards_v2"
# Set to 1 to downgrade below 0030 on a database with workspaces anyway.
ALLOW_DASHBOARD_LOSS = "THING_DOWNGRADE_DELETES_DASHBOARDS"

logger = logging.getLogger(__name__)


def refuse_lossy_downgrade(*, ctx, step, heads, run_args) -> None:
    """Alembic's ``on_version_apply``: refuse the downgrade of 0030 on a
    database with data, unless ``THING_DOWNGRADE_DELETES_DASHBOARDS=1``."""

    if step.is_upgrade or step.up_revision_id != DASHBOARDS_V2:
        return
    # Rendering SQL (--sql) cannot see the data: it may delete some.
    has_data = ctx.as_sql or (
        ctx.connection.execute(sa.text("SELECT 1 FROM workspaces LIMIT 1")).first() is not None
    )
    if not has_data:
        return
    if os.environ.get(ALLOW_DASHBOARD_LOSS) == "1":
        logger.warning(
            "Downgrading %s on a database with workspaces (%s=1): every dashboard but"
            " each workspace's first shared one is deleted, and on that one every chart,"
            " every group but the first and every search not made from a list card",
            DASHBOARDS_V2,
            ALLOW_DASHBOARD_LOSS,
        )
        return
    raise RuntimeError(
        f"{DASHBOARDS_V2} cannot be downgraded on a database with workspaces: its downgrade"
        " deletes every dashboard but each workspace's first shared one, and on that one"
        " every chart, every group but the first and every search not made from a list"
        " card. Nothing was changed. Roll back by restoring the backup"
        f" taken before the upgrade; to downgrade anyway, set {ALLOW_DASHBOARD_LOSS}=1."
    )
