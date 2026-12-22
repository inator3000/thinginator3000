"""Edit N things (``POST /things:bulk-edit``): one form over many Things, all
together, with a dry run and an undo.

The edit is planned for the whole set at once (``_plan``): each Thing's rows
are read once, as a few statements whatever the set's size, and what the
single ``PATCH /things/{id}`` would do to each is worked out in memory: its
columns, status and tags, its class values, the followers those feed, a
hidden built-in block a value is written into shown again with its custom
fields' defaults. A dry run answers that plan as it is (was → will be, and
the Things it cannot be applied to); nothing is written and no lock is
taken. Applied, the plan and every row it writes are made the same way,
before the workspace's tree lock: for thousands of Things that is most of
the work, and every other change of the tree would wait for it. Under the
lock the set is checked as it stands now (the search found again; each
Thing's ``updated_at``, which every change of a Thing, its tags and values
included, stamps; the classes' last edit): unchanged, the rows made are
written, else it is read and planned again there. One Thing the edit cannot
be applied to fails it whole; every change is written with one statement
per table (``_apply``), in one transaction, and each Thing gets the History
entries its single edit writes. The lock is held for those statements, a
fixed number whatever the set's size.

What each Thing held before and after is kept (``ThingBulkEdit``) for the
undo, which plans the way back the same way: every Thing as it was, while it
still holds what the edit wrote; one changed again since fails the undo
whole, one deleted since is left out. It is kept for ``UNDO_FOR``: after that
an undo is refused as too old, and ``prune`` (a background job) deletes it.
The Things' History is not touched by either.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from inator_backend_kit import uuid7
from inator_backend_kit.context import OperationContext
from inator_backend_kit.errors import ApplicationError
from sqlalchemy import bindparam, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.application import errors
from app.application.classes import follow, state
from app.application.classes import values as field_values
from app.application.row_ids import made_at
from app.application.settings.commands import default_currency
from app.application.things import auto_names, bulk_search, presenters, purchases, tree
from app.application.things.builtin import BLOCK_BY_FLAG, BLOCKS, PURCHASE
from app.application.things.tags import make_again, places_of, tag_ids_for
from app.contracts.asset_ids import asset_label
from app.contracts.bulk import BULK_SEARCH_MAX
from app.contracts.bulk_edit import (
    CONFLICTS_MAX,
    PREVIEW_MAX,
    BulkEditChangeOut,
    BulkEditClassFieldOut,
    BulkEditClassOut,
    BulkEditConflictOut,
    BulkEditFieldOut,
    BulkEditIn,
    BulkEditOut,
    BulkEditRowOut,
    BulkEditSummaryOut,
    BulkEditTagOut,
    BulkEditUndoOut,
    ThingBulkEditIn,
)
from app.contracts.things import NAME_MAX_LENGTH, TAGS_MAX
from app.ports.persistence import UnitOfWorkFactory
from db.models import (
    ClassField,
    Tag,
    Thing,
    ThingBulkEdit,
    ThingClass,
    ThingEvent,
    ThingFieldUnfollowed,
    ThingFieldValue,
    ThingTag,
    name_key,
    utc_now,
)

# The Thing's own fields an edit sets or clears, in the form's order, and the
# value each goes back to when cleared.
COLUMNS = {
    "notes": None,
    "quantity": 1,
    "manufacturer": None,
    "model": None,
    "serial_number": None,
    "purchased_at": None,
    "price": None,
    "currency": None,
    "vendor": None,
    "link": None,
    "warranty_until": None,
}
FLAGS = ("details_shown", "purchase_shown")
_DATES = {"purchased_at", "warranty_until"}
# How much of a note the preview shows.
_NOTE_SHOWN = 120


def _label(column: str) -> str:
    if column == "name":
        return "Name"
    if column == "notes":
        return "Notes"
    if column == "status":
        return "Status"
    if column == "tags":
        return "Tags"
    spec = follow._column(column)
    return spec.name if spec is not None else column


def _text(column: str, value: Any) -> str | None:
    """A column's value as the preview and the summary write it."""

    if value is None:
        return None
    if isinstance(value, date):
        return value.isoformat()
    text = str(value)
    if column == "notes" and len(text) > _NOTE_SHOWN:
        return text[:_NOTE_SHOWN] + "…"
    return text


def _from_json(column: str, value: Any) -> Any:
    """A column's value as the kept edit stores it (JSON), back to the column's."""

    if value is None:
        return None
    if column == "price":
        return Decimal(value)
    if column in _DATES:
        return date.fromisoformat(value)
    return value


# -- the set, read once ---------------------------------------------------------


# How long an edit can be undone; then what it kept is deleted.
UNDO_HOURS = 24
UNDO_FOR = timedelta(hours=UNDO_HOURS)
# Kept edits deleted per transaction: each holds up to thousands of Things.
PRUNE_BATCH = 20


@dataclass
class _Loaded:
    rows: dict[UUID, Any]
    # Each Thing's tags by name_key, with the name and the tag's id.
    tags: dict[UUID, dict[str, tuple[str, UUID]]]
    classes: dict[UUID, state.ThingClasses]
    unfollowed: dict[UUID, set[UUID]]
    builtin: dict[str, ThingClass]


async def _load(
    db: AsyncSession, workspace_id: UUID, ids: Sequence[UUID], *, lock: bool
) -> _Loaded:
    statement = select(
        Thing.id,
        Thing.name,
        Thing.name_is_auto,
        Thing.asset_id,
        Thing.status,
        Thing.updated_at,
        *(getattr(Thing, flag) for flag in FLAGS),
        *(getattr(Thing, column) for column in COLUMNS),
    ).where(Thing.workspace_id == workspace_id, Thing.id.in_(ids))
    if lock:
        statement = statement.with_for_update(of=Thing)
    rows = {row.id: row for row in await db.execute(statement)}
    present = [thing_id for thing_id in ids if thing_id in rows]
    tags: dict[UUID, dict[str, tuple[str, UUID]]] = {thing_id: {} for thing_id in present}
    if present:
        for thing_id, tag_id, name, key in await db.execute(
            select(ThingTag.thing_id, Tag.id, Tag.name, Tag.name_key)
            .join(Tag, Tag.id == ThingTag.tag_id)
            .where(ThingTag.workspace_id == workspace_id, ThingTag.thing_id.in_(present))
            .order_by(Tag.name_key)
        ):
            tags[thing_id][key] = (name, tag_id)
    unfollowed: dict[UUID, set[UUID]] = {thing_id: set() for thing_id in present}
    if present:
        for thing_id, field_id in await db.execute(
            select(ThingFieldUnfollowed.thing_id, ThingFieldUnfollowed.field_id).where(
                ThingFieldUnfollowed.workspace_id == workspace_id,
                ThingFieldUnfollowed.thing_id.in_(present),
            )
        ):
            unfollowed[thing_id].add(field_id)
    return _Loaded(
        rows=rows,
        tags=tags,
        classes=await state.load(db, workspace_id, present, fresh=lock),
        unfollowed=unfollowed,
        builtin=await state.builtin_rows(db, workspace_id),
    )


async def _followers(
    db: AsyncSession,
    workspace_id: UUID,
    columns: Iterable[str],
    field_ids: Iterable[UUID],
    *,
    fresh: bool = False,
) -> list[ClassField]:
    """The fields following any of ``columns`` or ``field_ids`` (``fresh``:
    read past the session's identity map, as under the lock)."""

    columns, field_ids = list(columns), list(field_ids)
    conditions = []
    if columns:
        conditions.append(ClassField.follows_column.in_(columns))
    if field_ids:
        conditions.append(ClassField.follows_field_id.in_(field_ids))
    if not conditions:
        return []
    return list(
        (
            await db.execute(
                select(ClassField)
                .where(ClassField.workspace_id == workspace_id, or_(*conditions))
                .execution_options(**({"populate_existing": True} if fresh else {}))
            )
        ).scalars()
    )


# -- one Thing's change -------------------------------------------------------------


@dataclass
class _Value:
    """A class value written: by hand, by a follower, or a default filled in."""

    cls: ThingClass
    item: ClassField
    was: str | None
    will_be: str | None


@dataclass
class _Plan:
    id: UUID
    # Before the change.
    name: str
    asset_id: int | None
    was_auto: bool
    # Every column, flag, name and status after the change.
    after: dict[str, Any]
    # A changed name is its class's (``name_is_auto``) after the change: a
    # bulk rename types it; its undo gives a Thing named by its template that back.
    name_auto: bool = False
    # The name and the columns that change: (was, will be).
    columns: dict[str, tuple[Any, Any]] = field(default_factory=dict)
    status: tuple[str, str] | None = None
    tags_before: list[str] = field(default_factory=list)
    tags_added: list[str] = field(default_factory=list)
    # The Thing's tags taken off: (name, tag id).
    tags_removed: list[tuple[str, UUID]] = field(default_factory=list)
    values: list[_Value] = field(default_factory=list)
    followed: list[_Value] = field(default_factory=list)
    filled: list[_Value] = field(default_factory=list)
    shown: list[str] = field(default_factory=list)
    hidden: list[str] = field(default_factory=list)
    unfollow: list[UUID] = field(default_factory=list)
    refollow: list[UUID] = field(default_factory=list)
    conflict: ApplicationError | None = None

    def changed(self) -> bool:
        return bool(
            self.columns
            or self.status
            or self.tags_added
            or self.tags_removed
            or self.values
            or self.followed
            or self.filled
            or self.shown
            or self.hidden
            or self.unfollow
            or self.refollow
        )

    def written(self) -> list[_Value]:
        """Each field once, as it was before the edit and as the edit leaves
        it: a field the shown block filled can be typed or followed after."""

        merged: dict[UUID, _Value] = {}
        for value in [*self.filled, *self.values, *self.followed]:
            first = merged.get(value.item.id)
            merged[value.item.id] = value if first is None else replace(value, was=first.was)
        return list(merged.values())


def _start(row: Any) -> _Plan:
    after = {
        "name": row.name,
        "status": row.status,
        **{flag: getattr(row, flag) for flag in FLAGS},
        **{column: getattr(row, column) for column in COLUMNS},
    }
    return _Plan(
        id=row.id, name=row.name, asset_id=row.asset_id, was_auto=row.name_is_auto, after=after
    )


class _After:
    """A Thing's columns after the change, as ``follow.column_value`` reads a Thing."""

    def __init__(self, after: dict[str, Any]) -> None:
        self.__dict__.update(after)


def _applied(classes: state.ThingClasses, extra: Iterable[ThingClass] = ()) -> dict:
    return {
        item.id: (cls, item)
        for cls in [*classes.applied(), *extra]
        for item in cls.fields
        if item.field_type != "item"
    }


def _render(template: str, n: int, name: str, asset: str | None) -> str:
    text = template.format(n=n, name=name, asset=asset or "")
    if asset is None:
        # No label: the space it would have stood between closes up.
        text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


class _Parsed:
    """Each class value asked, parsed once for its field: a value the field
    cannot hold refuses the request whole, as for a single Thing."""

    def __init__(self) -> None:
        self._done: dict[UUID, str | None] = {}

    def text(self, item: ClassField, value: str | None) -> str | None:
        if item.id in self._done:
            return self._done[item.id]
        text = field_values.read(item, value).text if value is not None else None
        self._done[item.id] = text
        return text


def _plan_edit(
    edit: BulkEditIn,
    ids: Sequence[UUID],
    loaded: _Loaded,
    followers: list[ClassField],
    currency: str | None,
) -> list[_Plan]:
    """What the single ``PATCH`` would do to each Thing, in the same order:
    its columns (a price without a currency takes the Thing's, else the
    workspace's), its tags and status, a hidden block written into shown
    again with its custom fields' defaults, the class values asked, then
    whatever follows a column or a value that changed."""

    setting = {name: getattr(edit.set, name) for name in edit.set.model_fields_set}
    clearing = [column.value for column in edit.clear]
    adding = {name_key(tag): tag for tag in edit.add_tags}
    removing = {name_key(tag) for tag in edit.remove_tags}
    parsed = _Parsed()
    plans = []
    for n, thing_id in enumerate(ids, start=1):
        row = loaded.rows[thing_id]
        plan = _start(row)
        after = plan.after
        if edit.name is not None:
            name = _render(edit.name, n, row.name, asset_label(row.asset_id))
            if not name or len(name) > NAME_MAX_LENGTH:
                plan.conflict = errors.bulk_edit_name_invalid(NAME_MAX_LENGTH)
            else:
                after["name"] = name
        after.update(setting)
        if "price" in setting and "currency" not in setting and after["currency"] is None:
            after["currency"] = currency
        for column in clearing:
            after[column] = COLUMNS[column]
            if column == "price":
                after["currency"] = None
        plan.columns = {
            column: (getattr(row, column), after[column])
            for column in ("name", *COLUMNS)
            if getattr(row, column) != after[column]
        }
        if edit.status is not None and edit.status.value != row.status:
            plan.status = (row.status, edit.status.value)
            after["status"] = edit.status.value

        have = loaded.tags[thing_id]
        plan.tags_before = [name for name, _tag in have.values()]
        plan.tags_added = [tag for key, tag in adding.items() if key not in have]
        plan.tags_removed = [have[key] for key in have if key in removing]
        if len(have) + len(plan.tags_added) - len(plan.tags_removed) > TAGS_MAX:
            plan.conflict = plan.conflict or errors.bulk_edit_tags_too_many(TAGS_MAX)

        # A value written into a hidden block shows it (``builtin.reveal_written``).
        revealed = []
        for block in BLOCKS.values():
            if getattr(row, block.flag):
                continue
            named = {c: after[c] for c in plan.columns if c in block.empty}
            if block is PURCHASE:
                named.pop("currency", None)
            if block.recorded({**block.empty, **named}):
                plan.shown.append(block.flag)
                after[block.flag] = True
                if (custom := loaded.builtin.get(block.key.value)) is not None:
                    revealed.append(custom)
        classes = loaded.classes[thing_id]
        applied = _applied(classes, revealed)
        own = loaded.unfollowed[thing_id]
        now: dict[UUID, str | None] = {}

        def value_of(field_id: UUID, now=now, applied=applied, classes=classes) -> str | None:
            if field_id in now:
                return now[field_id]
            found = applied.get(field_id)
            return classes.value_text(found[1]) if found else None

        # Its custom fields start to apply: a source's value, else the default
        # (``follow.fill_applied``): sources first, so a follower takes the
        # default its source was just given, whatever the fields' order.
        starting = sorted(
            ((custom, item) for custom in revealed for item in custom.fields),
            key=lambda pair: follow.follows(pair[1]),
        )
        for custom, item in starting:
            if item.field_type == "item" or not (
                item.default_value is not None or follow.follows(item)
            ):
                continue
            if value_of(item.id) is not None:
                continue
            value = None
            if item.follows_column is not None:
                value = follow.column_value(_After(after), item.follows_column)
            elif item.follows_field_id is not None and (source := value_of(item.follows_field_id)):
                value = follow.Value(source)
            if value is None and item.default_value is not None:
                value = follow.parse(item, item.default_value)
            if value is None:
                continue
            plan.filled.append(_Value(custom, item, None, value.text))
            now[item.id] = value.text

        for entry in edit.field_values:
            found = applied.get(entry.field_id)
            if found is None:
                plan.conflict = plan.conflict or errors.field_not_applicable()
                continue
            cls, item = found
            text = parsed.text(item, entry.value)
            old = value_of(item.id)
            if text == old:
                continue
            plan.values.append(_Value(cls, item, old, text))
            now[item.id] = text
            if follow.follows(item) and item.id not in own:
                plan.unfollow.append(item.id)

        # What follows a column or a value this edit changed, a source filled
        # with its default included (``follow.propagate``).
        typed = {value.item.id for value in plan.values}
        # A follower of a source the shown block filled is part of that fill,
        # in the history too, as on a single edit.
        filled_sources = {
            value.item.id for value in plan.filled if not follow.follows(value.item)
        } - typed
        changed_fields = typed | filled_sources
        kept = own | set(plan.unfollow)
        for follower in followers:
            if follower.follows_column is not None:
                if follower.follows_column not in plan.columns:
                    continue
            elif follower.follows_field_id not in changed_fields:
                continue
            found = applied.get(follower.id)
            if found is None or follower.id in kept:
                continue
            cls, item = found
            if item.follows_column is not None:
                source = follow.column_value(_After(after), item.follows_column)
                new = source.text if source else None
            else:
                new = value_of(item.follows_field_id)
            old = value_of(item.id)
            if old == new:
                continue
            to = plan.filled if item.follows_field_id in filled_sources else plan.followed
            to.append(_Value(cls, item, old, new))
            now[item.id] = new
        plans.append(plan)
    return plans


def _still_takes(item: ClassField, text: str) -> bool:
    try:
        return field_values.read(item, text).text == text
    except errors.InvalidInputError:
        return False


def _plan_undo(kept: list[dict], loaded: _Loaded) -> tuple[list[_Plan], ApplicationError | None]:
    """Each Thing of the edit back as it was, while it still holds what the
    edit wrote; one changed again since is the undo's refusal."""

    plans = []
    for entry in kept:
        thing_id = UUID(entry["id"])
        row = loaded.rows.get(thing_id)
        if row is None:
            continue
        plan = _start(row)
        after = plan.after
        changed = False
        for column, (was, will) in entry.get("columns", {}).items():
            was, will = _from_json(column, was), _from_json(column, will)
            changed |= getattr(row, column) != will
            plan.columns[column] = (will, was)
            after[column] = was
        plan.name_auto = bool(entry.get("name_was_auto"))
        if entry.get("status"):
            was, will = entry["status"]
            changed |= row.status != will
            plan.status = (will, was)
            after["status"] = was
        have = loaded.tags[thing_id]
        added = [name_key(name) for name in entry.get("tags_added", [])]
        removed = entry.get("tags_removed", [])
        changed |= any(key not in have for key in added)
        changed |= any(name_key(name) in have for name in removed)
        plan.tags_before = [name for name, _tag in have.values()]
        plan.tags_removed = [have[key] for key in added if key in have]
        plan.tags_added = list(removed)
        for flag in entry.get("shown", []):
            changed |= not getattr(row, flag)
            plan.hidden.append(flag)
            after[flag] = False
        classes = loaded.classes[thing_id]
        applied = _applied(classes)
        for field_id, (was, will) in entry.get("values", {}).items():
            found = applied.get(UUID(field_id))
            if found is None:
                changed = True
                continue
            cls, item = found
            changed |= classes.value_text(item) != will
            # A value the field no longer takes (its type changed, or the
            # option left the list since) is not put back.
            changed |= was is not None and not _still_takes(item, was)
            plan.values.append(_Value(cls, item, will, was))
        plan.refollow = [
            UUID(field_id)
            for field_id in entry.get("unfollowed", [])
            if UUID(field_id) in loaded.unfollowed[thing_id]
        ]
        if changed:
            return [], errors.bulk_edit_changed(row.name)
        plans.append(plan)
    return plans, None


# -- written together ------------------------------------------------------------


def _number(item: ClassField, text: str | None) -> Decimal | None:
    return Decimal(text) if text is not None and item.field_type == "number" else None


def _entries(plan: _Plan) -> list[tuple[str, dict, UUID | None]]:
    """The History of one Thing's change, as its single edit writes it."""

    entries: list[tuple[str, dict, UUID | None]] = []
    save_id = uuid7()
    changes = {
        column: {"from": was, "to": will}
        for column, (was, will) in plan.columns.items()
        if column != "notes"
    }
    tags_changed = bool(plan.tags_added or plan.tags_removed)
    if changes or "notes" in plan.columns or tags_changed:
        fields = [*changes, *(["notes"] if "notes" in plan.columns else [])]
        payload: dict = {
            "fields": [*fields, *(["tags"] if tags_changed else [])],
            "changes": changes,
        }
        if tags_changed:
            payload["tags"] = {
                "added": plan.tags_added,
                "removed": [name for name, _tag in plan.tags_removed],
            }
        entries.append(("updated", payload, save_id))
    if plan.status:
        entries.append(("status_changed", {"from": plan.status[0], "to": plan.status[1]}, None))
    for flag in plan.shown:
        block = BLOCK_BY_FLAG[flag]
        entries.append(
            (
                "builtin_added",
                {"block": block.key.value, "name": block.name, "reason": "values_set"},
                None,
            )
        )
    for flag in plan.hidden:
        block = BLOCK_BY_FLAG[flag]
        entries.append(
            (
                "builtin_removed",
                {
                    "block": block.key.value,
                    "name": block.name,
                    "dropped_values": 0,
                    "changes": {},
                    "reason": "undo",
                },
                None,
            )
        )

    def change(value: _Value) -> dict:
        return {
            "class": presenters.class_ref(value.cls),
            "field": value.item.name,
            "type": value.item.field_type,
            "from": value.was,
            "to": value.will_be,
        }

    if plan.filled:
        entries.append(
            (
                "fields_changed",
                {"changes": [change(value) for value in plan.filled], "reason": "builtin_added"},
                None,
            )
        )
    by_hand = [*plan.values, *plan.followed]
    if by_hand:
        entries.append(("fields_changed", {"changes": [change(v) for v in by_hand]}, save_id))
    return entries


@dataclass
class _Prepared:
    """What a change writes, worked out before the tree lock is taken: the
    rows each statement of ``_apply`` sends, but the tags' ids (made under
    the lock, on first use) and the time it is written."""

    edit_id: UUID
    keys: list[str]
    things: list[dict]
    tags_added: list[tuple[UUID, str]]
    tags_removed: list[tuple[UUID, UUID]]
    values_dropped: list[tuple[UUID, UUID]]
    values: list[dict]
    unfollowed: list[tuple[UUID, UUID]]
    refollowed: list[tuple[UUID, UUID]]
    events: list[dict]
    kept: list[dict]
    # The Things it names by hand, the ones its undo gives their template
    # back, and the others it changes (their auto names follow their values).
    named: list[UUID]
    auto_again: list[UUID]
    changed: list[UUID]


def _prepare(plans: list[_Plan], workspace: OperationContext) -> _Prepared:
    """The rows of every change of ``plans`` (the ones that change)."""

    workspace_id = workspace.workspace_id
    actor = workspace.actor_id
    keys = sorted(
        {column for plan in plans for column in plan.columns}
        | ({"status"} if any(plan.status for plan in plans) else set())
        | {flag for plan in plans for flag in (*plan.shown, *plan.hidden)}
    )
    if "name" in keys:
        keys.append("name_key")
    things = []
    for plan in plans:
        values = {f"b_{key}": plan.after[key] for key in keys if key != "name_key"}
        if "name" in keys:
            values["b_name_key"] = name_key(plan.after["name"])
        things.append({"b_id": plan.id, **values})
    written = [(plan.id, value) for plan in plans for value in plan.written()]
    return _Prepared(
        edit_id=uuid7(),
        keys=keys,
        things=things,
        tags_added=[(plan.id, name) for plan in plans for name in plan.tags_added],
        tags_removed=[(plan.id, tag) for plan in plans for _name, tag in plan.tags_removed],
        values_dropped=[
            (thing, value.item.id) for thing, value in written if value.was is not None
        ],
        values=[
            {
                "workspace_id": workspace_id,
                "thing_id": thing_id,
                "field_id": value.item.id,
                "text_value": value.will_be if value.item.field_type != "number" else None,
                "number_value": _number(value.item, value.will_be),
            }
            for thing_id, value in written
            if value.will_be is not None
        ],
        unfollowed=[(plan.id, field_id) for plan in plans for field_id in plan.unfollow],
        refollowed=[(plan.id, field_id) for plan in plans for field_id in plan.refollow],
        events=[
            {
                "id": uuid7(),
                "workspace_id": workspace_id,
                "thing_id": plan.id,
                "event_type": kind,
                "payload": presenters.json_value(payload),
                "save_id": save_id,
                "created_by_id": actor,
                "updated_by_id": actor,
            }
            for plan in plans
            for kind, payload, save_id in _entries(plan)
        ],
        kept=[_kept(plan) for plan in plans],
        named=[plan.id for plan in plans if "name" in plan.columns and not plan.name_auto],
        auto_again=[plan.id for plan in plans if "name" in plan.columns and plan.name_auto],
        changed=[plan.id for plan in plans if "name" not in plan.columns or plan.name_auto],
    )


async def _apply(
    db: AsyncSession,
    workspace: OperationContext,
    prepared: _Prepared,
    put_back: dict[UUID, list[dict]] | None = None,
) -> dict[UUID, list[dict]]:
    """Write what ``_prepare`` worked out, a statement per table: the Things'
    rows, their tags, their class values and followers' markings, their
    History. Under the tree lock, in the caller's transaction. ``put_back``:
    purchases an undone edit removed; answers the purchases this one removed,
    per Thing."""

    workspace_id = workspace.workspace_id
    now = utc_now()
    removed: dict[UUID, list[dict]] = {}
    if prepared.things:
        table = Thing.__table__
        stamp = {"b_updated_at": now, "b_updated_by_id": workspace.actor_id}
        await db.execute(
            update(table)
            .where(table.c.workspace_id == workspace_id, table.c.id == bindparam("b_id"))
            .values(
                {
                    **{key: bindparam(f"b_{key}") for key in prepared.keys},
                    "updated_at": bindparam("b_updated_at"),
                    "updated_by_id": bindparam("b_updated_by_id"),
                }
            ),
            [{**row, **stamp} for row in prepared.things],
        )
        if _follows_purchases(prepared):
            # Their purchase fields are the purchases they show.
            removed = await purchases.follow_things(
                db, workspace_id, [row["b_id"] for row in prepared.things], put_back
            )

    adding = sorted({name for _thing, name in prepared.tags_added}, key=name_key)
    tag_ids = dict(zip(map(name_key, adding), await tag_ids_for(db, workspace_id, adding)))
    links = {(thing_id, tag_ids[name_key(name)]) for thing_id, name in prepared.tags_added}
    if links:
        await db.execute(
            insert(ThingTag.__table__),
            [
                {"workspace_id": workspace_id, "thing_id": thing_id, "tag_id": tag_id}
                for thing_id, tag_id in sorted(links)
            ],
        )
    await _delete_pairs(db, ThingTag, ThingTag.tag_id, workspace_id, prepared.tags_removed)
    await _delete_pairs(
        db, ThingFieldValue, ThingFieldValue.field_id, workspace_id, prepared.values_dropped
    )
    if prepared.values:
        await db.execute(insert(ThingFieldValue.__table__), prepared.values)
    if prepared.unfollowed:
        await db.execute(
            insert(ThingFieldUnfollowed.__table__),
            [
                {"workspace_id": workspace_id, "thing_id": thing_id, "field_id": field_id}
                for thing_id, field_id in prepared.unfollowed
            ],
        )
    await _delete_pairs(
        db, ThingFieldUnfollowed, ThingFieldUnfollowed.field_id, workspace_id, prepared.refollowed
    )
    if prepared.events:
        await db.execute(
            insert(ThingEvent.__table__),
            [{**row, "created_at": now} for row in prepared.events],
        )
    for start in range(0, len(prepared.named), 1000):
        await db.execute(
            update(Thing)
            .where(
                Thing.workspace_id == workspace_id,
                Thing.id.in_(prepared.named[start : start + 1000]),
            )
            .values(name_is_auto=False, name_stale=False, updated_at=Thing.updated_at)
            .execution_options(synchronize_session=False)
        )
    for start in range(0, len(prepared.auto_again), 1000):
        await db.execute(
            update(Thing)
            .where(
                Thing.workspace_id == workspace_id,
                Thing.id.in_(prepared.auto_again[start : start + 1000]),
            )
            .values(name_is_auto=True, updated_at=Thing.updated_at)
            .execution_options(synchronize_session=False)
        )
    # A few renamed at once, the rest in the background.
    await auto_names.refresh(db, workspace_id, prepared.changed[: auto_names.BATCH])
    await auto_names.mark_stale(db, workspace_id, prepared.changed[auto_names.BATCH :])
    return removed


async def _delete_pairs(
    db: AsyncSession, model, by, workspace_id: UUID, pairs: Iterable[tuple[UUID, Any]]
) -> None:
    """Delete ``model``'s rows of these (Thing, ``by``) pairs: one statement
    per value of ``by`` (a tag, a field), however many Things have it."""

    grouped: dict[Any, list[UUID]] = {}
    for thing_id, key in pairs:
        grouped.setdefault(key, []).append(thing_id)
    for key, thing_ids in sorted(grouped.items(), key=lambda item: str(item[0])):
        await db.execute(
            delete(model).where(
                model.workspace_id == workspace_id, by == key, model.thing_id.in_(thing_ids)
            ),
            execution_options={"synchronize_session": False},
        )


def _kept(plan: _Plan) -> dict:
    """One Thing's change as the edit keeps it for its undo."""

    entry: dict = {"id": plan.id}
    if plan.columns:
        entry["columns"] = {column: list(pair) for column, pair in plan.columns.items()}
    if "name" in plan.columns and plan.was_auto:
        entry["name_was_auto"] = True
    if plan.status:
        entry["status"] = list(plan.status)
    if plan.tags_added:
        entry["tags_added"] = plan.tags_added
    if plan.tags_removed:
        entry["tags_removed"] = [name for name, _tag in plan.tags_removed]
    if plan.shown:
        entry["shown"] = plan.shown
    if plan.written():
        entry["values"] = {str(v.item.id): [v.was, v.will_be] for v in plan.written()}
    if plan.unfollow:
        entry["unfollowed"] = plan.unfollow
    return presenters.json_value(entry)


def _follows_purchases(prepared: _Prepared) -> bool:
    """The edit writes purchase fields (or the Purchase block's flag), so its
    Things' purchases follow them."""

    return any(key in (*purchases.COLUMNS, PURCHASE.flag) for key in prepared.keys)


def _with_purchases(
    kept: list[dict], removed: dict[UUID, list[dict]], marks: dict[UUID, str]
) -> list[dict]:
    """The edit's entries with the purchases it removed (every purchase field
    cleared), so its undo puts them back, and the mark of the purchases it
    left, so its undo refuses a Thing whose purchases changed since."""

    def entry_with(entry: dict) -> dict:
        thing_id = UUID(entry["id"])
        if thing_id in removed:
            entry = {**entry, "purchases_removed": removed[thing_id]}
        if thing_id in marks:
            entry = {**entry, "purchases_left": marks[thing_id]}
        return entry

    return [entry_with(entry) for entry in kept]


async def _refuse_purchases_changed(
    db: AsyncSession, workspace_id: UUID, kept: list[dict], loaded: _Loaded
) -> None:
    """The undo writes purchase fields back (hiding the Purchase block again
    removes every purchase): a Thing whose purchases are not the ones the edit
    left, one recorded, changed or removed since, is its refusal. An edit kept
    without that mark (one from before it was kept) whose undo hides the
    block is refused for a Thing that has any purchase: unknown is not
    unchanged."""

    left: dict[UUID, str] = {}
    for entry in kept:
        thing_id = UUID(entry["id"])
        if thing_id not in loaded.rows:
            continue
        if "purchases_left" in entry:
            left[thing_id] = entry["purchases_left"]
        elif PURCHASE.flag in entry.get("shown", []):
            left[thing_id] = purchases.NONE_MARK
    if not left:
        return
    now = await purchases.marks(db, workspace_id, list(left))
    for thing_id, mark in left.items():
        if now[thing_id] != mark:
            raise errors.bulk_edit_changed(loaded.rows[thing_id].name)


def _purchases_removed(kept: list[dict]) -> dict[UUID, list[dict]]:
    return {
        UUID(entry["id"]): entry["purchases_removed"]
        for entry in kept
        if entry.get("purchases_removed")
    }


# -- answered -----------------------------------------------------------------------


def _row(plan: _Plan) -> BulkEditRowOut:
    changes = [
        BulkEditChangeOut(
            key=column, label=_label(column), was=_text(column, was), will_be=_text(column, will)
        )
        for column, (was, will) in plan.columns.items()
    ]
    if plan.status:
        changes.insert(
            1 if "name" in plan.columns else 0,
            BulkEditChangeOut(
                key="status", label="Status", was=plan.status[0], will_be=plan.status[1]
            ),
        )
    if plan.tags_added or plan.tags_removed:
        gone = {name_key(name) for name, _tag in plan.tags_removed}
        after = [name for name in plan.tags_before if name_key(name) not in gone]
        after = sorted([*after, *plan.tags_added], key=name_key)
        changes.append(
            BulkEditChangeOut(
                key="tags",
                label="Tags",
                was=", ".join(plan.tags_before) or None,
                will_be=", ".join(after) or None,
            )
        )
    for flag in (*plan.shown, *plan.hidden):
        changes.append(
            BulkEditChangeOut(
                key=flag,
                label=BLOCK_BY_FLAG[flag].name,
                was="shown" if flag in plan.hidden else "hidden",
                will_be="shown" if flag in plan.shown else "hidden",
            )
        )
    for value in plan.written():
        changes.append(
            BulkEditChangeOut(
                key=str(value.item.id),
                label=f"{value.cls.name} · {value.item.name}",
                was=value.was,
                will_be=value.will_be,
            )
        )
    return BulkEditRowOut(
        id=plan.id, name=plan.name, asset_label=asset_label(plan.asset_id), changes=changes
    )


def _answer(plans: list[_Plan], *, summary=None, edit_id=None) -> BulkEditOut:
    changing = [plan for plan in plans if plan.changed()]
    conflicts = [plan for plan in plans if plan.conflict is not None]
    return BulkEditOut(
        count=len(plans),
        changing=len(changing),
        unchanged=len(plans) - len(changing),
        rows=[_row(plan) for plan in changing[:PREVIEW_MAX]],
        more_rows=max(0, len(changing) - PREVIEW_MAX),
        conflicts=[
            BulkEditConflictOut(
                id=plan.id, name=plan.name, code=plan.conflict.code, message=plan.conflict.message
            )
            for plan in conflicts[:CONFLICTS_MAX]
        ],
        more_conflicts=max(0, len(conflicts) - CONFLICTS_MAX),
        summary=summary,
        edit_id=edit_id,
    )


def _summary(ids: Sequence[UUID], loaded: _Loaded) -> BulkEditSummaryOut:
    """What the selection holds: each field's one value or ``mixed``, the
    tags and how many carry each, the classes all of them carry."""

    rows = [loaded.rows[thing_id] for thing_id in ids]

    def one(key: str, values: list) -> BulkEditFieldOut:
        distinct = set(values)
        shared = next(iter(distinct)) if len(distinct) == 1 else None
        return BulkEditFieldOut(
            key=key, label=_label(key), value=_text(key, shared), mixed=len(distinct) > 1
        )

    fields = [one(key, [getattr(row, key) for row in rows]) for key in ("name", "status", *COLUMNS)]
    counted: dict[str, list] = {}
    for thing_id in ids:
        for key, (name, _tag) in loaded.tags[thing_id].items():
            counted.setdefault(key, [name, 0])[1] += 1
    tags = [
        BulkEditTagOut(name=name, count=count) for _key, (name, count) in sorted(counted.items())
    ]

    first = loaded.classes[ids[0]].classes if ids else []
    carried = [{cls.id for cls in loaded.classes[thing_id].classes} for thing_id in ids]
    classes = []
    for cls in first:
        if not all(cls.id in ids_of for ids_of in carried):
            continue
        items = []
        for item in cls.fields:
            if item.field_type == "item":
                continue
            values = {loaded.classes[thing_id].value_text(item) for thing_id in ids}
            items.append(
                BulkEditClassFieldOut(
                    id=item.id,
                    name=item.name,
                    type=item.field_type,
                    unit=item.unit,
                    options=item.options or [],
                    value=next(iter(values)) if len(values) == 1 else None,
                    mixed=len(values) > 1,
                )
            )
        classes.append(BulkEditClassOut(id=cls.id, name=cls.name, fields=items))
    return BulkEditSummaryOut(fields=fields, tags=tags, classes=classes)


# -- the routes ---------------------------------------------------------------------


async def _selection(
    payload: ThingBulkEditIn, workspace_id: UUID, db: AsyncSession, *, check_count: bool
) -> list[UUID]:
    if payload.ids is not None:
        return list(payload.ids)
    found = await bulk_search._found(payload.search, payload.exclude_ids, workspace_id, db)
    if len(found) > BULK_SEARCH_MAX:
        raise errors.bulk_too_many(len(found), BULK_SEARCH_MAX)
    if check_count and len(found) != payload.count:
        raise errors.bulk_count_changed(len(found), payload.count)
    return [thing_id for thing_id, _name in found]


async def _planned(
    payload: ThingBulkEditIn, ids: list[UUID], workspace_id: UUID, db: AsyncSession, *, lock: bool
) -> tuple[_Loaded, list[_Plan], str | None]:
    """The set read and its plan; the workspace's currency a price without
    one took (None: none did)."""

    loaded = await _load(db, workspace_id, ids, lock=lock)
    if len(loaded.rows) != len(ids):
        raise errors.thing_not_found()
    edit = payload.edit
    columns = {*edit.set.model_fields_set, *(column.value for column in edit.clear)}
    if edit.name is not None:
        columns.add("name")
    if "price" in columns:
        columns.add("currency")
    # A built-in block's custom field the edit may reveal is a source too: it
    # starts with its default.
    revealable = [
        item.id
        for row in loaded.builtin.values()
        for item in row.fields
        if item.default_value is not None and not follow.follows(item)
    ]
    followers = await _followers(
        db,
        workspace_id,
        columns,
        [*(entry.field_id for entry in edit.field_values), *revealable],
        fresh=lock,
    )
    currency = None
    if "price" in edit.set.model_fields_set and "currency" not in edit.set.model_fields_set:
        currency = await default_currency(db, workspace_id)
    return loaded, _plan_edit(edit, ids, loaded, followers, currency), currency


def _refuse(plans: list[_Plan]) -> None:
    refused = next((plan for plan in plans if plan.conflict is not None), None)
    if refused is not None:
        raise errors.bulk_failed(refused.name, refused.conflict)


async def _classes_stamp(db: AsyncSession, workspace_id: UUID) -> tuple:
    """How many classes the workspace has and its last class edit: a class
    edit or delete changes it (``classes.commands`` stamps every save)."""

    return tuple(
        (
            await db.execute(
                select(func.count(ThingClass.id), func.max(ThingClass.updated_at)).where(
                    ThingClass.workspace_id == workspace_id
                )
            )
        ).one()
    )


async def _unchanged(db: AsyncSession, workspace_id: UUID, loaded: _Loaded, classes: tuple) -> bool:
    """Whether the set is as it was read before the lock: the same Things,
    none changed since (every change of a Thing, its tags and values
    included, stamps its ``updated_at``), the same classes. Its rows are
    locked here, as the plan's reads lock them."""

    rows = await db.execute(
        select(Thing.id, Thing.updated_at)
        .where(Thing.workspace_id == workspace_id, Thing.id.in_(list(loaded.rows)))
        .with_for_update(of=Thing)
    )
    now = dict(rows.all())
    if now.keys() != loaded.rows.keys():
        return False
    if any(loaded.rows[thing_id].updated_at != at for thing_id, at in now.items()):
        return False
    return await _classes_stamp(db, workspace_id) == classes


async def run(
    payload: ThingBulkEditIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> BulkEditOut:
    workspace_id = workspace.workspace_id
    if payload.dry_run:
        # Only a question: no lock, no row locked, nothing written.
        ids = await _selection(payload, workspace_id, db, check_count=False)
        loaded, plans, _currency = await _planned(payload, ids, workspace_id, db, lock=False)
        return _answer(plans, summary=_summary(ids, loaded))

    # Read, planned and its rows made before the tree lock, as a dry run
    # reads it: for thousands of Things that is most of the work, and every
    # other change of the workspace's tree would wait for it.
    ids = await _selection(payload, workspace_id, db, check_count=True)
    loaded, plans, currency = await _planned(payload, ids, workspace_id, db, lock=False)
    _refuse(plans)
    classes = await _classes_stamp(db, workspace_id)
    changing = [plan for plan in plans if plan.changed()]
    prepared = _prepare(changing, workspace)

    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        # Under the lock: the search found again, and the set as it was read?
        # If anything changed meanwhile, it is planned again here, as it is now.
        again = await _selection(payload, workspace_id, db, check_count=True)
        if (
            again != ids
            or not await _unchanged(db, workspace_id, loaded, classes)
            or (currency is not None and await default_currency(db, workspace_id) != currency)
        ):
            ids = again
            _loaded, plans, _currency = await _planned(payload, ids, workspace_id, db, lock=True)
            _refuse(plans)
            changing = [plan for plan in plans if plan.changed()]
            prepared = _prepare(changing, workspace)
        edit_id = None
        if changing:
            removed = await _apply(db, workspace, prepared)
            marks = (
                await purchases.marks(db, workspace_id, [row["b_id"] for row in prepared.things])
                if _follows_purchases(prepared)
                else {}
            )
            edit_id = prepared.edit_id
            # Where the tags it took off sit, so the undo can make one deleted
            # since again there: kept once, with the first Thing's entry.
            places = await places_of(db, workspace_id, {tag for _t, tag in prepared.tags_removed})
            if places:
                prepared.kept[0] = {**prepared.kept[0], "tag_places": places}
            await db.execute(
                insert(ThingBulkEdit).values(
                    id=edit_id,
                    workspace_id=workspace_id,
                    count=len(changing),
                    things=_with_purchases(prepared.kept, removed, marks),
                    created_by_id=workspace.actor_id,
                    updated_by_id=workspace.actor_id,
                )
            )
        answer = _answer(plans, edit_id=edit_id)
        await uow.commit()
    return answer


def _too_old(at: datetime | None) -> bool:
    if at is None:
        return False
    return (at if at.tzinfo is not None else at.replace(tzinfo=UTC)) < utc_now() - UNDO_FOR


async def prune(session_factory: async_sessionmaker[AsyncSession]) -> int:
    """Delete one batch of the edits too old to undo; returns how many. One an
    undo holds now is left to the next look."""

    async with session_factory() as db, db.begin():
        old = list(
            (
                await db.execute(
                    select(ThingBulkEdit.id)
                    .where(ThingBulkEdit.created_at < utc_now() - UNDO_FOR)
                    .order_by(ThingBulkEdit.created_at)
                    .limit(PRUNE_BATCH)
                    .with_for_update(skip_locked=True)
                )
            ).scalars()
        )
        if old:
            await db.execute(
                delete(ThingBulkEdit).where(ThingBulkEdit.id.in_(old)),
                execution_options={"synchronize_session": False},
            )
    return len(old)


async def _kept_edit(db: AsyncSession, workspace_id: UUID, edit_id: UUID, *, lock: bool) -> list:
    statement = select(
        ThingBulkEdit.things, ThingBulkEdit.undone_at, ThingBulkEdit.created_at
    ).where(ThingBulkEdit.workspace_id == workspace_id, ThingBulkEdit.id == edit_id)
    if lock:
        statement = statement.with_for_update()
    kept = (await db.execute(statement)).one_or_none()
    if kept is None:
        # Deleted by ``prune``, or never one of this workspace's: its id says
        # how old it is either way, and nothing of whose it was.
        if _too_old(made_at(edit_id)):
            raise errors.bulk_edit_too_old(UNDO_HOURS)
        raise errors.bulk_edit_not_found()
    if kept.undone_at is not None:
        raise errors.bulk_edit_undone()
    if _too_old(kept.created_at):
        raise errors.bulk_edit_too_old(UNDO_HOURS)
    return kept.things


async def _planned_undo(
    db: AsyncSession, workspace_id: UUID, kept: list, *, lock: bool
) -> tuple[_Loaded, list[_Plan]]:
    ids = [UUID(entry["id"]) for entry in kept]
    loaded = await _load(db, workspace_id, ids, lock=lock)
    plans, refused = _plan_undo(kept, loaded)
    if refused is not None:
        raise refused
    return loaded, plans


async def undo(
    edit_id: UUID,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> BulkEditUndoOut:
    workspace_id = workspace.workspace_id
    # Planned before the tree lock, as the edit is; checked again under it.
    kept = await _kept_edit(db, workspace_id, edit_id, lock=False)
    loaded, plans = await _planned_undo(db, workspace_id, kept, lock=False)
    classes = await _classes_stamp(db, workspace_id)
    prepared = _prepare([plan for plan in plans if plan.changed()], workspace)
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        await _kept_edit(db, workspace_id, edit_id, lock=True)
        if not await _unchanged(db, workspace_id, loaded, classes):
            loaded, plans = await _planned_undo(db, workspace_id, kept, lock=True)
            prepared = _prepare([plan for plan in plans if plan.changed()], workspace)
        await _refuse_purchases_changed(db, workspace_id, kept, loaded)
        await make_again(
            db, workspace_id, [place for entry in kept for place in entry.get("tag_places", [])]
        )
        await _apply(db, workspace, prepared, _purchases_removed(kept))
        await db.execute(
            update(ThingBulkEdit)
            .where(ThingBulkEdit.workspace_id == workspace_id, ThingBulkEdit.id == edit_id)
            .values(undone_at=utc_now(), updated_by_id=workspace.actor_id),
            execution_options={"synchronize_session": False},
        )
        await uow.commit()
    return BulkEditUndoOut(restored=len(plans), gone=len(kept) - len(plans))
