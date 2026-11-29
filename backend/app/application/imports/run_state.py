"""What an import run carries: its job, its lease and its progress.

The worker holds a claimed import through the kit's ``LeaseQueue``. Each
Thing commits with the import's progress (``done``, the result's counts, the
run's own warnings) and the lease extended in that same transaction, so a
worker that lost its lease commits nothing (``LeaseLost``). While a Thing's
files are read the lease is extended in short transactions of its own.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit import bind_audit_context
from inator_backend_kit.leases import Lease, LeaseQueue, exponential_backoff
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.imports import homebox
from app.application.things import presenters
from app.contracts.things import TEXT_MAX_LENGTH
from db.models import ThingImport, ThingImportRef

LEASE_SECONDS = 300
MAX_ATTEMPTS = 3
# The run's own warnings (files skipped) kept on the import; the count goes on.
MAX_RUN_WARNINGS = 200
# A warning's text: what it names is cut to a Thing's text bound (a file's
# title in an archive has none), and the whole to this. The result is saved
# with every Thing and listed with every import, so it stays small.
MAX_WARNING_LENGTH = 600

QUEUE = LeaseQueue(
    ThingImport,
    lease_seconds=LEASE_SECONDS,
    max_attempts=MAX_ATTEMPTS,
    backoff=exponential_backoff(5.0, 300.0),
)

SessionFactory = Callable[[], AsyncSession]


class LeaseLost(Exception):
    """Another worker holds the import now; this one stops without committing."""


@dataclass(frozen=True)
class ImportJob:
    id: UUID
    workspace_id: UUID
    actor_id: UUID | None
    conflict_policy: str
    # What the export's prices, sales and maintenance costs are in.
    currency: str
    # Given to every Thing the run creates, before its own.
    tags: list[str]
    # The Thing its top-level Things go into; none = the top level.
    destination_id: UUID | None
    source: str
    done: int
    result: dict
    # What a Thinginator export's classes and fields do here (``ThingImport.choices``).
    choices: dict | None = None

    def bind(self, db: AsyncSession) -> None:
        if self.actor_id is not None:
            bind_audit_context(db, actor_id=self.actor_id, workspace_id=self.workspace_id)


@dataclass
class RunProgress:
    """The run's lease, how many Things it has handled and its result."""

    session_factory: SessionFactory
    job_id: UUID
    lease: Lease
    result: dict
    done: int
    total: int

    def warn(self, code: str, message: str) -> None:
        warnings = self.result.setdefault("warnings", [])
        if len(warnings) < MAX_RUN_WARNINGS:
            warnings.append(
                {"code": code, "message": _cut(message, MAX_WARNING_LENGTH), "count": 1}
            )

    def skipped(self, entity: homebox.Entity, attachment: homebox.Attachment, why: str) -> None:
        self.result["files_skipped"] += 1
        title = _cut(attachment.title or "unnamed file", TEXT_MAX_LENGTH)
        self.warn("file_skipped", f"{entity.name}: “{title}” — {why}, skipped")

    async def handled(self, db: AsyncSession, entity: homebox.Entity) -> None:
        """Count the Thing as handled, record its ref and extend the lease, in
        its transaction."""

        db.add(ThingImportRef(import_id=self.job_id, ref=entity.import_ref))
        self.done += 1
        job = await db.get(ThingImport, self.job_id)
        job.done = self.done
        job.total = self.total
        await self.keep_lease_in(db)

    async def keep_lease_in(self, db: AsyncSession) -> None:
        """Save the result and extend the lease in the caller's transaction: it
        commits nothing if the lease is lost."""

        job = await db.get(ThingImport, self.job_id)
        job.result = presenters.json_value(dict(self.result))
        await db.flush()
        extended = await QUEUE.extend(db, self.lease)
        if extended is None:
            raise LeaseLost
        self.lease = extended

    async def keep_lease(self) -> None:
        """Extend the lease in a transaction of its own, before a file is read."""

        async with self.session_factory() as db:
            extended = await QUEUE.extend(db, self.lease)
            if extended is None:
                raise LeaseLost
            await db.commit()
        self.lease = extended


async def handled_refs(db: AsyncSession, import_id: UUID) -> set[str]:
    """The refs of the Things the import's earlier attempts handled."""

    rows = await db.scalars(select(ThingImportRef.ref).where(ThingImportRef.import_id == import_id))
    return set(rows)


async def record_handled(
    db: AsyncSession, import_id: UUID, entities: list[homebox.Entity]
) -> set[str]:
    """Record ``entities`` as handled by an earlier attempt; their refs."""

    refs = {entity.import_ref for entity in entities}
    db.add_all(ThingImportRef(import_id=import_id, ref=ref) for ref in refs)
    await db.flush()
    return refs


async def forget_handled(db: AsyncSession, import_id: UUID) -> None:
    """Once the import is done its handled refs are of no more use."""

    await db.execute(delete(ThingImportRef).where(ThingImportRef.import_id == import_id))


def _cut(text: str, length: int) -> str:
    return text if len(text) <= length else text[: length - 1] + "…"
