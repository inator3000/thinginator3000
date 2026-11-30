"""The kinds of export that can be imported, and where they differ.

Upload, preview, queue, lease, progress and files are the same for all of them.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.application.imports import homebox, own_commit, own_export, own_lists, thing_commit
from app.application.things import tags
from app.ports.imports import ImportLimits


async def _no_preview_extra(_db: AsyncSession, _workspace_id: UUID, _export: Any) -> dict:
    return {}


async def _no_plan(_db: AsyncSession, _job: Any, _export: Any, _result: dict) -> None:
    return None


async def _nothing_after(
    _db: AsyncSession, _job: Any, _export: Any, _progress: Any, _plan: Any
) -> None:
    return None


async def _add_homebox_thing(db, job, entity, asset_id, parent_id, stored, progress, _plan) -> None:
    await thing_commit.add_thing(db, job, entity, asset_id, parent_id, stored, progress)


async def _fill_tags(db: AsyncSession, job: Any, export: Any, progress: Any) -> None:
    # Where each tag sits, its icon and colour, once the Things carry them: a
    # tag already set up here keeps what it has. The tags only others sit
    # under are made now, and counted with the ones the Things made.
    made = await tags.fill_tag_tree(db, job.workspace_id, export.tag_tree)
    progress.result["tags_created"] += made


async def _homebox_after(db, job, export, progress, _plan) -> None:
    await _fill_tags(db, job, export, progress)


async def _own_after(db, job, export, progress, plan) -> None:
    await _fill_tags(db, job, export, progress)
    await own_lists.add_lists(db, job, export, progress, plan)
    await own_lists.add_rules(db, job, export, progress, plan)


@dataclass(frozen=True, slots=True)
class Source:
    key: str
    default_file_name: str
    open_export: Callable[[Path, ImportLimits, str | None], tuple[Any, Any]]
    # What its preview says beyond the counts.
    preview_extra: Callable[[AsyncSession, UUID, Any], Awaitable[dict]]
    # What a run needs in place before its first Thing; found again when it carries on.
    prepare_run: Callable[[AsyncSession, Any, Any, dict], Awaitable[Any]]
    add_thing: Callable[..., Awaitable[None]]
    # What comes after its last Thing, in one transaction; found again when it carries on.
    finish_run: Callable[..., Awaitable[None]] = _nothing_after


SOURCES = {
    homebox.SOURCE: Source(
        key=homebox.SOURCE,
        default_file_name="homebox-export.zip",
        open_export=homebox.open_export,
        preview_extra=_no_preview_extra,
        prepare_run=_no_plan,
        add_thing=_add_homebox_thing,
        finish_run=_homebox_after,
    ),
    own_export.SOURCE: Source(
        key=own_export.SOURCE,
        default_file_name="thinginator-export.zip",
        open_export=own_export.open_export,
        preview_extra=own_commit.preview_extra,
        prepare_run=own_commit.resolve_classes,
        add_thing=own_commit.add_thing,
        finish_run=_own_after,
    ),
}
