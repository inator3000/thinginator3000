"""What every bulk route shares: one action per Thing, each Thing's result."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Iterable
from uuid import UUID

from inator_backend_kit.errors import ApplicationError

from app.contracts.bulk import BulkOut, BulkOutcome, BulkResultOut


def summed(results: list[BulkResultOut]) -> BulkOut:
    def count(outcome: BulkOutcome) -> int:
        return sum(1 for one in results if one.outcome is outcome)

    return BulkOut(
        done=count(BulkOutcome.DONE),
        unchanged=count(BulkOutcome.UNCHANGED),
        failed=count(BulkOutcome.FAILED),
        results=results,
    )


def failed(thing_id: UUID, error: ApplicationError) -> BulkResultOut:
    return BulkResultOut(
        id=thing_id, outcome=BulkOutcome.FAILED, code=error.code, message=error.message
    )


async def each(
    ids: Iterable[UUID], one: Callable[[UUID], Awaitable[BulkOutcome]]
) -> list[BulkResultOut]:
    """``one`` for every id in turn; an application failure is that id's result."""

    results = []
    for thing_id in ids:
        try:
            outcome = await one(thing_id)
        except ApplicationError as error:
            results.append(failed(thing_id, error))
        else:
            results.append(BulkResultOut(id=thing_id, outcome=outcome))
    return results
