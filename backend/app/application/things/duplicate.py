"""A copy of one Thing: what it is and what is recorded about it, not what it holds.

The copy takes every column of the Thing but those below, its tags, classes,
their values (the built-in classes' custom fields' too), its own slot limits,
its photos (in their order, the same cover) and its documents (their names,
kinds and order); each photo and document a file of its own, see
``file_copies``, so deleting or changing either Thing's leaves the other's. It
does not take maintenance entries, the Things inside, the slot it fills in its
parent, nor its history: its history starts with one ``duplicated`` entry; the
original's is left as it was.
"""

from __future__ import annotations

import unicodedata
from uuid import UUID

from inator_backend_kit import close_clean_read_transaction, uuid7
from inator_backend_kit.context import OperationContext
from inator_backend_kit.file_storage import CommitCheck
from sqlalchemy import insert, literal, select
from sqlalchemy import inspect as sa_inspect
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.files.cleanup import remove_unless_committed
from app.application.things import asset_ids, presenters, purchases, tree
from app.application.things.file_copies import FileCopies, copy_files
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.contracts.things import NAME_MAX_LENGTH, ThingOut
from app.ports.files import FileStore
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    Thing,
    ThingClassLink,
    ThingFieldUnfollowed,
    ThingFieldValue,
    ThingSlotOverride,
    ThingTag,
)

COPY_SUFFIX = " (copy)"
# Columns the copy has of its own; every other column is copied, so one added
# later travels with a duplicate unless it is named here.
_OWN_COLUMNS = frozenset(
    {
        "id",
        "workspace_id",
        # The same parent, set apart; never the slot it fills there.
        "parent_id",
        "slot_field_id",
        "asset_id",
        "name",
        "name_key",
        "import_ref",
        "created_at",
        "updated_at",
        "created_by_id",
        "updated_by_id",
    }
)
# Rows that belong to the Thing and come along, keyed by ``thing_id``.
_COPIED_ROWS = (
    ThingTag,
    ThingClassLink,
    ThingFieldValue,
    # A value changed by hand is one on the copy too: it follows nothing there.
    ThingFieldUnfollowed,
    ThingSlotOverride,
)


_ZWJ = "\u200d"


def _regional_indicator(char: str) -> bool:
    return "\U0001f1e6" <= char <= "\U0001f1ff"


def _joined(name: str, at: int) -> bool:
    """Whether ``name[at]`` belongs to the character before it: a mark (``й``
    stored as ``и`` and a breve, a Thai vowel, a Devanagari matra, a variation
    selector), either side of a zero-width joiner, the letter after a virama,
    a skin tone, a flag's tags or second half, a decomposed Hangul syllable's
    vowel or final. Not a full grapheme segmenter (none is a dependency)."""

    char = name[at]
    if unicodedata.category(char).startswith("M") or _ZWJ in (char, name[at - 1]):
        return True
    # A letter after a virama is half of a conjunct (``क्ष``).
    if unicodedata.combining(name[at - 1]) == 9:
        return True
    # Skin tones; the tags of a subdivision flag; a Hangul syllable's vowel and final jamo.
    if (
        "\U0001f3fb" <= char <= "\U0001f3ff"
        or "\U000e0020" <= char <= "\U000e007f"
        or "\u1160" <= char <= "\u11ff"
    ):
        return True
    if not _regional_indicator(char):
        return False
    # A flag is a pair: an odd count of indicators before this one opens it.
    before = at
    while before > 0 and _regional_indicator(name[before - 1]):
        before -= 1
    return (at - before) % 2 == 1


def copy_name(name: str) -> str:
    """``<name> (copy)``, within the longest name there is: the name gives way
    first, never inside a character as it is seen (see ``_joined``)."""

    cut = min(len(name), NAME_MAX_LENGTH - len(COPY_SUFFIX))
    while 0 < cut < len(name) and _joined(name, cut):
        cut -= 1
    # Nothing left of it (a name of marks alone): no leading space either.
    return (name[:cut].rstrip() + COPY_SUFFIX).lstrip()


def copied_columns(source: Thing) -> dict:
    """The columns a copy of ``source`` takes from it: all but its own."""

    return {
        column.key: getattr(source, column.key)
        for column in Thing.__table__.columns
        if column.key not in _OWN_COLUMNS
    }


async def copy_rows(db: AsyncSession, workspace_id: UUID, source_id: UUID, copy_id: UUID) -> None:
    for model in _COPIED_ROWS:
        # The mapped attributes, not the table's columns: the workspace scope
        # filters what they read, and the audit guard accepts the copy's
        # workspace column only from one of them.
        copied = [
            prop for prop in sa_inspect(model).column_attrs if prop.columns[0].name != "thing_id"
        ]
        await db.execute(
            insert(model).from_select(
                ["thing_id", *(prop.columns[0].name for prop in copied)],
                select(literal(copy_id), *(getattr(model, prop.key) for prop in copied)).where(
                    model.workspace_id == workspace_id, model.thing_id == source_id
                ),
            )
        )


async def duplicate_thing(
    thing_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    store: FileStore,
) -> ThingOut:
    workspace_id = workspace.workspace_id
    copy_id = uuid7()
    copies = FileCopies(store, workspace_id)

    async def copy_exists(fresh: AsyncSession) -> bool:
        found = await fresh.scalar(
            select(Thing.id).where(Thing.workspace_id == workspace_id, Thing.id == copy_id)
        )
        return found is not None

    # A fresh session: the request's may be the one whose commit broke.
    check = CommitCheck(lambda: AsyncSession(db.bind), copy_exists)
    try:
        # The photos' and documents' bytes before the tree lock, with no read
        # transaction open; ``copy_files`` names what is still there.
        await close_clean_read_transaction(db)
        await copies.stage(db.bind, thing_id)
        return await _duplicate(thing_id, workspace_id, db, uow_factory, copy_id, copies)
    except BaseException:
        if copies.ids:
            await remove_unless_committed(check, copies.remove)
        raise


async def _duplicate(
    thing_id: UUID,
    workspace_id: UUID,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
    copy_id: UUID,
    copies: FileCopies,
) -> ThingOut:
    async with uow_factory() as uow:
        # The next free asset id is handed out, and classes change, under this lock.
        await tree.lock_tree(db, workspace_id)
        source = await get_owned_thing(db, workspace_id, thing_id)
        parent = (
            None
            if source.parent_id is None
            else await get_owned_thing(db, workspace_id, source.parent_id)
        )
        copy = Thing(
            id=copy_id,
            workspace_id=workspace_id,
            parent_id=source.parent_id,
            asset_id=await asset_ids.next_free(db, workspace_id),
            # Named by its template, the copy is too: the same name until its values differ.
            name=source.name if source.name_is_auto else copy_name(source.name),
            **copied_columns(source),
        )
        db.add(copy)
        await db.flush()
        # Its purchase fields are its own first purchase: the source's history stays.
        await purchases.follow_thing(db, copy)
        await copy_rows(db, workspace_id, source.id, copy.id)
        # Stored before the lock (``duplicate_thing`` staged them), their rows with the COMMIT.
        await copy_files(db, workspace_id, source.id, copy.id, copies)
        db.add(
            event(
                workspace_id,
                copy.id,
                "duplicated",
                {
                    "from": presenters.ref(source),
                    "from_asset_id": source.asset_id,
                    "name": copy.name,
                    "asset_id": copy.asset_id,
                    "status": copy.status,
                    "parent": presenters.ref(parent),
                    "tags": [tag.name for tag in source.tags],
                },
            )
        )
        # Validated before the commit: a projection that fails rolls the copy back.
        result = await reloaded_thing(db, workspace_id, copy.id)
        await uow.commit()
        return result
