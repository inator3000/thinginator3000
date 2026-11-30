"""Class inheritance: a class extends one other (SSD extends Storage).

A Thing carrying SSD carries Storage too, as an *inherited* link
(``ThingClassLink.inherited``), so everything that asks which classes a
Thing has (the search's ``class:Storage``, a slot accepting Storage, the
maintenance rules, a field following a Storage field, needs-attention)
sees Storage with no change of its own. The inherited links follow the
Thing's own classes (``things.class_links.sync_inherited``): a class applied
brings its ancestors, one removed takes away those no other class of the
Thing still brings. A Thing given both SSD and Storage keeps SSD and has
Storage inherited (shown once, under SSD); taking SSD off takes Storage
with it.

One parent, no loops, a chain of at most ``MAX_DEPTH`` classes; a child's
field may not share a name with a field of a class it extends or that
extends it (the Thing would show two of the name).
"""

from __future__ import annotations

from collections.abc import Iterable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import errors
from db.models import ThingClass, name_key

# Classes in one chain, the root and the class itself included.
MAX_DEPTH = 5


async def parents(db: AsyncSession, workspace_id: UUID) -> dict[UUID, UUID | None]:
    """Each custom class of the workspace and the class it extends."""

    return dict(
        (
            await db.execute(
                select(ThingClass.id, ThingClass.parent_id).where(
                    ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None)
                )
            )
        ).all()
    )


def ancestors(tree: dict[UUID, UUID | None], class_id: UUID) -> list[UUID]:
    """The classes ``class_id`` extends, nearest first (a loop is cut short)."""

    out: list[UUID] = []
    current = tree.get(class_id)
    while current is not None and current not in out and current != class_id:
        out.append(current)
        current = tree.get(current)
    return out


def descendants(tree: dict[UUID, UUID | None], class_id: UUID) -> set[UUID]:
    """The classes that extend ``class_id``, at any depth."""

    return {other for other in tree if class_id in ancestors(tree, other)}


def height(tree: dict[UUID, UUID | None], class_id: UUID) -> int:
    """How many classes below ``class_id`` its longest chain has, itself included."""

    below = [other for other, parent in tree.items() if parent == class_id]
    return 1 + max((height(tree, other) for other in below), default=0)


def check_parent(
    tree: dict[UUID, UUID | None], class_id: UUID | None, parent_id: UUID | None
) -> None:
    """``parent_id`` as the parent of ``class_id`` (``None``: a new class):
    a custom class of the workspace, not the class itself nor one that
    extends it, and the chain no longer than ``MAX_DEPTH``."""

    if parent_id is None:
        return
    if parent_id not in tree:
        raise errors.class_parent_not_found()
    if class_id is not None and (parent_id == class_id or parent_id in descendants(tree, class_id)):
        raise errors.class_parent_loop()
    above = 1 + len(ancestors(tree, parent_id))
    below = height(tree, class_id) if class_id is not None else 1
    if above + below > MAX_DEPTH:
        raise errors.class_parent_too_deep(MAX_DEPTH)


def check_names(own: Iterable[str], related: Iterable[tuple[ThingClass, Iterable[str]]]) -> None:
    """A field of the class may not share its name with one of a class it
    extends or that extends it: ``related`` is each such class with its
    field names."""

    mine = {name_key(name): name for name in own}
    for cls, names in related:
        for name in names:
            if name_key(name) in mine:
                raise errors.class_field_inherited(mine[name_key(name)], cls.name)
