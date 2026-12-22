"""The built-in classes, Details and Purchase & warranty: columns of the Thing.

They behave like classes a Thing carries, with fields nobody can delete: a
Thing shows either block or not (``details_shown``, ``purchase_shown``).
Removing one clears its columns and hides it; adding it back shows it empty.
A request that writes a value into a hidden block shows it again: the value
would otherwise sit where nobody sees it.

A workspace may change both classes (``update_builtin``): hide fields its
pages leave out (the values stay), and add custom fields after the columns.
Those live on the workspace's own ``thing_classes`` row of the block (made
when it is first changed, ``builtin_key`` set): its fields are class fields,
their values ``thing_field_values``, and they apply to a Thing while it shows
the block. Removing the block clears them with the columns.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application import builtin_fields, errors
from app.application.builtin_fields import BuiltinField
from app.application.classes import commands as class_commands
from app.application.classes import follow
from app.application.classes import queries as class_queries
from app.application.classes import state as class_state
from app.application.things import auto_names, purchases, tree
from app.application.things.history import event
from app.application.things.queries import get_owned_thing, reloaded_thing
from app.contracts.classes import BuiltinClassIn
from app.contracts.things import BuiltinBlock, BuiltinClassesOut, BuiltinClassOut, ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import ClassField, Thing, ThingClass, ThingFieldValue, utc_now


@dataclass(frozen=True)
class Block:
    key: BuiltinBlock
    name: str
    flag: str
    # In the block's default order (``builtin_fields``).
    fields: tuple[BuiltinField, ...]
    # The value each column goes back to when the block is removed.
    empty: dict

    def values(self, thing: Thing) -> dict:
        return {column: getattr(thing, column) for column in self.empty}

    def recorded(self, values: dict) -> list[str]:
        """The columns of ``values`` that hold something."""

        return [column for column, empty in self.empty.items() if values.get(column) != empty]


DETAILS = Block(
    key=BuiltinBlock.DETAILS,
    name=builtin_fields.DETAILS.name,
    flag="details_shown",
    fields=builtin_fields.DETAILS.fields,
    empty={"manufacturer": None, "model": None, "serial_number": None, "quantity": 1},
)
PURCHASE = Block(
    key=BuiltinBlock.PURCHASE,
    name=builtin_fields.PURCHASE.name,
    flag="purchase_shown",
    fields=builtin_fields.PURCHASE.fields,
    # The currency belongs to the price: it is not a value of its own.
    empty={
        "purchased_at": None,
        "price": None,
        "currency": None,
        "vendor": None,
        "link": None,
        "warranty_until": None,
    },
)
BLOCKS = {block.key: block for block in (DETAILS, PURCHASE)}
BLOCK_BY_FLAG = {block.flag: block for block in (DETAILS, PURCHASE)}


def recorded_purchase(values: dict) -> bool:
    return bool(PURCHASE.recorded({**values, "currency": None}))


def shown_on_create() -> dict:
    """A new Thing shows both blocks; either can be switched off like any class."""

    return {"details_shown": True, "purchase_shown": True}


def reveal_written(workspace_id: UUID, thing: Thing, written: dict) -> list:
    """Show each hidden block ``written`` puts a value into; its history entries."""

    events = []
    for block in BLOCKS.values():
        if getattr(thing, block.flag):
            continue
        named = {column: value for column, value in written.items() if column in block.empty}
        if block is PURCHASE:
            named.pop("currency", None)
        if not block.recorded({**block.empty, **named}):
            continue
        events.append(_revealed(workspace_id, thing, block))
    return events


def _revealed(workspace_id: UUID, thing: Thing, block: Block):
    setattr(thing, block.flag, True)
    return event(
        workspace_id,
        thing.id,
        "builtin_added",
        {"block": block.key.value, "name": block.name, "reason": "values_set"},
    )


async def reveal(db: AsyncSession, workspace_id: UUID, thing: Thing, block: Block) -> list:
    """Show the block, hidden while something was written into it, with its
    custom fields' defaults and sources; its history entries, none if it is
    shown already."""

    if getattr(thing, block.flag):
        return []
    revealed = _revealed(workspace_id, thing, block)
    await db.flush()
    return [revealed, *await fill_shown(db, workspace_id, thing, [block])]


def show_block(workspace_id: UUID, thing: Thing, block: Block) -> list:
    """Show the block, empty; its history entry, none if it is shown already."""

    if getattr(thing, block.flag):
        return []
    setattr(thing, block.flag, True)
    return [
        event(
            workspace_id, thing.id, "builtin_added", {"block": block.key.value, "name": block.name}
        )
    ]


async def _clear_custom_values(
    db: AsyncSession, workspace_id: UUID, thing: Thing, block: Block
) -> dict[UUID, str]:
    """Drop the Thing's values of the block's custom fields; the fields, by id,
    with their names."""

    row = (await class_state.builtin_rows(db, workspace_id)).get(block.key.value)
    if row is None or not row.fields:
        return {}
    names = {item.id: item.name for item in row.fields}
    dropped = list(
        (
            await db.execute(
                delete(ThingFieldValue)
                .where(
                    ThingFieldValue.workspace_id == workspace_id,
                    ThingFieldValue.thing_id == thing.id,
                    ThingFieldValue.field_id.in_(list(names)),
                )
                .returning(ThingFieldValue.field_id),
                execution_options={"synchronize_session": False},
            )
        ).scalars()
    )
    return {field_id: name for field_id, name in names.items() if field_id in dropped}


async def hide_block(db: AsyncSession, workspace_id: UUID, thing: Thing, block: Block) -> list:
    """Clear the block's values (quantity back to 1, its custom fields too) and
    hide it, and with them what follows them (``follow.propagate``); its
    history entries, none if it is hidden already. The caller holds the tree
    lock."""

    if not getattr(thing, block.flag):
        return []
    before = block.values(thing)
    cleared = block.recorded(before)
    changes = {column: {"from": before[column], "to": block.empty[column]} for column in cleared}
    custom = await _clear_custom_values(db, workspace_id, thing, block)
    if block.key == BuiltinBlock.PURCHASE:
        # Its purchases go with the values: the Thing shows none of them now.
        await purchases.drop_all(db, workspace_id, thing.id)
    for column, empty in block.empty.items():
        setattr(thing, column, empty)
    setattr(thing, block.flag, False)
    payload = {
        "block": block.key.value,
        "name": block.name,
        # The currency goes with the price: one value, as the page shows it.
        "dropped_values": len([column for column in cleared if column != "currency"]) + len(custom),
        "changes": changes,
    }
    if custom:
        payload["dropped_fields"] = list(custom.values())
    events = [event(workspace_id, thing.id, "builtin_removed", payload)]
    handed_on = await follow.propagate(db, workspace_id, thing, custom, cleared)
    if handed_on:
        events.append(event(workspace_id, thing.id, "fields_changed", {"changes": handed_on}))
    return events


def written_into(block: Block, written: dict) -> bool:
    """Whether ``written`` (a request's fields) names a column of the block."""

    return any(column in written for column in block.empty)


async def fill_shown(db: AsyncSession, workspace_id: UUID, thing: Thing, blocks: list) -> list:
    """The custom fields of each of ``blocks`` the Thing shows now start to
    apply: their defaults and sources (``follow.fill_applied``); the history entry."""

    rows = await class_state.builtin_rows(db, workspace_id)
    fields = [
        item
        for block in blocks
        if getattr(thing, block.flag) and (row := rows.get(block.key.value)) is not None
        for item in row.fields
    ]
    filled = await follow.fill_applied(db, workspace_id, thing, fields)
    if not filled:
        return []
    return [
        event(
            workspace_id, thing.id, "fields_changed", {"changes": filled, "reason": "builtin_added"}
        )
    ]


async def add_block(
    thing_id: UUID,
    block_key: BuiltinBlock,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    """Show the block, empty; showing one already shown changes nothing."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        events = show_block(workspace_id, thing, BLOCKS[block_key])
        if events:
            db.add_all(events)
            await db.flush()
            db.add_all(await fill_shown(db, workspace_id, thing, [BLOCKS[block_key]]))
            thing.updated_at = utc_now()
            await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def remove_block(
    thing_id: UUID,
    block_key: BuiltinBlock,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> ThingOut:
    """Clear the block's values (quantity back to 1) and hide it."""

    workspace_id = workspace.workspace_id
    async with uow_factory() as uow:
        await tree.lock_tree(db, workspace_id)
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        events = await hide_block(db, workspace_id, thing, BLOCKS[block_key])
        if not events:
            raise errors.builtin_not_shown()
        db.add_all(events)
        thing.updated_at = utc_now()
        await auto_names.refresh(db, workspace_id, [thing.id])
        result = await reloaded_thing(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def _present(db: AsyncSession, workspace_id: UUID) -> list[dict]:
    counts = (
        await db.execute(
            select(
                func.count().filter(Thing.details_shown),
                func.count().filter(Thing.purchase_shown),
            ).where(Thing.workspace_id == workspace_id)
        )
    ).one()
    shown = dict(zip((DETAILS.key, PURCHASE.key), counts, strict=True))
    rows = await class_state.builtin_rows(db, workspace_id)
    custom = {
        key: out["fields"]
        for key, out in zip(
            rows, await class_queries.present(db, workspace_id, list(rows.values())), strict=True
        )
    }
    items = []
    for block in BLOCKS.values():
        row = rows.get(block.key.value)
        hidden = set(row.hidden_columns) if row is not None else set()
        items.append(
            {
                "key": block.key,
                "name": block.name,
                "fields": [
                    {
                        "key": item.column,
                        "name": item.name,
                        "type": item.type,
                        "hideable": item.hideable,
                        "hidden": item.column in hidden,
                        "query_key": item.key,
                        "aliases": list(item.aliases),
                    }
                    for item in block.fields
                ],
                "custom_fields": custom.get(block.key.value, []),
                "order": field_order(block, row),
                "things_count": shown[block.key],
                "updated_at": row.updated_at if row is not None else None,
            }
        )
    return items


async def builtin_classes(workspace: OperationContext, db: AsyncSession) -> BuiltinClassesOut:
    """The built-in classes as the workspace has them, and how many of its Things show each."""

    return BuiltinClassesOut.model_validate({"items": await _present(db, workspace.workspace_id)})


def field_order(block: Block, row: ThingClass | None) -> list[str]:
    """The block's fields in the workspace's order (``builtin_fields.order_of``)."""

    return builtin_fields.order_of(
        builtin_fields.BLOCK_SPEC[block.key.value],
        [str(item.id) for item in row.fields] if row is not None else [],
        row.field_order if row is not None else None,
    )


def _check_order(block: Block, order: list[str | int], fields: int) -> None:
    """``order`` names every column of the block and every custom field (by its
    index in the request's ``fields``) once."""

    columns = [item.column for item in block.fields]
    named = [entry for entry in order if isinstance(entry, str)]
    indexes = [entry for entry in order if isinstance(entry, int)]
    if sorted(named) != sorted(columns) or sorted(indexes) != list(range(fields)):
        raise errors.builtin_order_invalid([*columns, *range(fields)])


def _stored_order(order: list[str | int], fields: list[ClassField]) -> list[str]:
    return [entry if isinstance(entry, str) else str(fields[entry].id) for entry in order]


def _check_hidden(block: Block, hidden: list[str]) -> list[str]:
    """``hidden`` in the block's order; a field that cannot hide is refused."""

    by_column = {item.column: item for item in block.fields}
    for column in hidden:
        item = by_column.get(column)
        if item is None:
            if column in block.empty:
                # The currency, which goes with the price.
                raise errors.builtin_field_locked(column)
            raise errors.class_field_unknown()
        if not item.hideable:
            raise errors.builtin_field_locked(column)
    return [item.column for item in block.fields if item.column in hidden]


async def own_row(db: AsyncSession, workspace_id: UUID, block: Block) -> ThingClass:
    """The workspace's row of the block, made now if it has none. The caller
    holds the tree lock: two first changes cannot both make one."""

    row = (await class_state.builtin_rows(db, workspace_id)).get(block.key.value)
    if row is not None:
        return row
    db.add(
        ThingClass(
            workspace_id=workspace_id,
            name=block.name,
            builtin_key=block.key.value,
            hidden_columns=[],
        )
    )
    await db.flush()
    return (await class_state.builtin_rows(db, workspace_id))[block.key.value]


async def update_builtin(
    block_key: BuiltinBlock,
    payload: BuiltinClassIn,
    workspace: OperationContext,
    db: AsyncSession,
    uow_factory: UnitOfWorkFactory,
) -> BuiltinClassOut:
    """Hide the fields ``payload`` names and make its fields the block's custom
    fields, like a class edit (deleting one drops its values), unless the block
    changed after the editor read it."""

    workspace_id = workspace.workspace_id
    block = BLOCKS[block_key]
    hidden = _check_hidden(block, payload.hidden_fields)
    if payload.order is not None:
        _check_order(block, payload.order, len(payload.fields))
    # The Thing's own fields keep their names: a custom one cannot take one.
    taken = {item.name.casefold() for item in block.fields} | {"currency"}
    for spec in payload.fields:
        if spec.name.casefold() in taken:
            raise errors.builtin_field_name_taken(spec.name)
    async with uow_factory() as uow:
        # Values are counted, and dropped with a deleted field, under this lock.
        await tree.lock_tree(db, workspace_id)
        row = (await class_state.builtin_rows(db, workspace_id)).get(block.key.value)
        class_commands.check_unchanged(row.updated_at if row else None, payload.updated_at)
        specs = [spec.as_class_field() for spec in payload.fields]
        await class_commands.check_sources(
            db, workspace_id, specs, row.fields if row is not None else ()
        )
        row = await own_row(db, workspace_id, block)
        await class_commands.replace_fields(
            db, workspace_id, row, [spec.as_class_field() for spec in payload.fields]
        )
        row.hidden_columns = hidden
        row.updated_at = utc_now()
        await db.flush()
        db.expire(row)
        row = (await class_state.builtin_rows(db, workspace_id))[block.key.value]
        if payload.order is not None:
            row.field_order = _stored_order(payload.order, list(row.fields))
        else:
            # The fields kept keep their places; new ones go at the end.
            row.field_order = field_order(block, row)
        await db.flush()
        db.expire(row)
        items = await _present(db, workspace_id)
        result = BuiltinClassOut.model_validate(
            next(item for item in items if item["key"] == block.key)
        )
        await uow.commit()
        return result
