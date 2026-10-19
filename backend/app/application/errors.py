"""Thinginator application failures with no HTTP dependency."""

from __future__ import annotations

from inator_backend_kit.errors import ConflictError, InvalidInputError, NotFoundError

THING_NOT_FOUND = "thing.not_found"
PARENT_NOT_FOUND = "thing.parent_not_found"
MOVE_CYCLE = "thing.move_cycle"
HAS_CHILDREN = "thing.has_children"
FILTER_CONFLICT = "thing.filter_conflict"


def thing_not_found() -> NotFoundError:
    return NotFoundError(THING_NOT_FOUND, "Thing not found")


def parent_not_found() -> NotFoundError:
    # Another workspace's Thing answers like one that never existed.
    return NotFoundError(PARENT_NOT_FOUND, "Parent thing not found")


def move_cycle() -> ConflictError:
    return ConflictError(
        MOVE_CYCLE, "A thing cannot be moved into itself or into a thing inside it"
    )


def has_children(children_count: int) -> ConflictError:
    return ConflictError(
        HAS_CHILDREN,
        "The thing holds other things: say whether to move them to its parent "
        "or delete them with it",
        params={"children_count": children_count},
    )


def filter_conflict() -> InvalidInputError:
    return InvalidInputError(FILTER_CONFLICT, "Use either parent_id or top_level, not both")
