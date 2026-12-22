"""Operator check: do the file store and the database agree?

    python -m scripts.files_reconcile             # report only
    python -m scripts.files_reconcile --delete    # also remove orphans

Two stores are compared with their rows (backend-kit's ``file_reconcile``):

- ``thing-files``: ``<root>/<workspace>/<file>.orig|.thumb`` against
  ``thing_files`` (a photo has both, a document its original);
- ``imports``: ``<root>/.imports/<workspace>/<import>.zip`` against
  ``thing_imports`` that are not done (a ready, queued, running or failed
  import still needs its archive; a done one does not).

It reports files no row names, rows whose file is missing, stale ``.tmp`` /
``.part`` / multipart-spool leftovers and anything unrecognised. ``--delete``
removes only orphans and leftovers older than the grace (``--grace-hours``,
1 by default; an upload writes its bytes before its row). A row whose file is
missing is never deleted: restore the file from the backup. Run it by hand
after a restore or when the disk fills; exit status 1 means something is
left to look at. docs/install/backup-and-restore.md says how to run it in the container.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path

from inator_backend_kit.file_reconcile import ReconcileTarget, StoredFileRef, reconcile_cli
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import config
from app.application.files.presenters import PHOTO
from app.ports.files import Variant
from db.models import ThingFile, ThingImport

IMPORTS_DIRECTORY = ".imports"


class ArchiveVariant(StrEnum):
    ZIP = "zip"


def _variants(role: str) -> tuple[list[Variant], list[Variant]]:
    """The variants a file's row requires, and those it may have."""

    if role == PHOTO:
        return [Variant.ORIGINAL, Variant.THUMBNAIL], [Variant.PREVIEW]
    return [Variant.ORIGINAL], []


def targets(session_factory: async_sessionmaker[AsyncSession], root: Path) -> list[ReconcileTarget]:
    async def thing_files() -> list[StoredFileRef]:
        async with session_factory() as db:
            rows = await db.execute(select(ThingFile.workspace_id, ThingFile.id, ThingFile.role))
            # A photo's preview is made only once a public link shows it.
            return [
                StoredFileRef.of(workspace_id, file_id, *_variants(role))
                for workspace_id, file_id, role in rows
            ]

    async def archives() -> list[StoredFileRef]:
        async with session_factory() as db:
            rows = await db.execute(
                select(ThingImport.workspace_id, ThingImport.id).where(ThingImport.status != "done")
            )
            return [
                StoredFileRef.of(workspace_id, import_id, [ArchiveVariant.ZIP])
                for workspace_id, import_id in rows
            ]

    return [
        ReconcileTarget("thing-files", root, Variant, thing_files, skip={IMPORTS_DIRECTORY}),
        # Most of the time no import is unfinished and no row names an archive.
        ReconcileTarget(
            "imports",
            root / IMPORTS_DIRECTORY,
            ArchiveVariant,
            archives,
            may_name_no_file=True,
        ),
    ]


async def run(argv: Sequence[str] | None = None) -> int:
    from db.session import dispose_database, get_session

    try:
        return await reconcile_cli(argv, targets(get_session(), Path(config.THING_FILES_DIR)))
    finally:
        await dispose_database()


def main(argv: Sequence[str] | None = None) -> int:
    return asyncio.run(run(argv))


if __name__ == "__main__":
    sys.exit(main())
