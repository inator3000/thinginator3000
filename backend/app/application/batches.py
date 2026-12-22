"""Ids a statement binds one by one, a batch at a time.

PostgreSQL's driver takes at most 32,767 parameters in one statement, and a
class, a tag or a search may cover more Things than that: a statement over
Things named by their ids is sent once per batch of them.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from itertools import batched

BATCH = 1000


def batches[T](ids: Iterable[T]) -> Iterator[list[T]]:
    """``ids`` in their order, at most ``BATCH`` at a time."""

    return (list(batch) for batch in batched(ids, BATCH))
