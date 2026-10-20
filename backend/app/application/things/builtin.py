"""The built-in classes, Details and Purchase & warranty: columns of the Thing.

They behave like classes a Thing carries, with fields nobody can delete: a
Thing shows either block or not (``details_shown``, ``purchase_shown``).
Removing one clears its columns and hides it; adding it back shows it empty.
A request that writes a value into a hidden block shows it again: the value
would otherwise sit where nobody sees it.
"""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from inator_backend_kit.context import OperationContext
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.application import errors
from app.application.things import presenters
from app.application.things.history import event
from app.application.things.queries import get_owned_thing
from app.contracts.things import BuiltinBlock, BuiltinClassesOut, ThingOut
from app.ports.persistence import UnitOfWorkFactory
from db.models import Thing, utc_now


@dataclass(frozen=True)
class Field:
    column: str
    name: str
    type: str


@dataclass(frozen=True)
class Block:
    key: BuiltinBlock
    name: str
    flag: str
    fields: tuple[Field, ...]
    # The value each column goes back to when the block is removed.
    empty: dict

    def values(self, thing: Thing) -> dict:
        return {column: getattr(thing, column) for column in self.empty}

    def recorded(self, values: dict) -> list[str]:
        """The columns of ``values`` that hold something."""

        return [column for column, empty in self.empty.items() if values.get(column) != empty]


DETAILS = Block(
    key=BuiltinBlock.DETAILS,
    name="Details",
    flag="details_shown",
    fields=(
        Field("manufacturer", "Manufacturer", "text"),
        Field("model", "Model", "text"),
        Field("serial_number", "Serial number", "text"),
        Field("quantity", "Quantity", "number"),
    ),
    empty={"manufacturer": None, "model": None, "serial_number": None, "quantity": 1},
)
PURCHASE = Block(
    key=BuiltinBlock.PURCHASE,
    name="Purchase & warranty",
    flag="purchase_shown",
    fields=(
        Field("purchased_at", "Bought on", "date"),
        Field("price", "Price", "money"),
        Field("vendor", "Shop", "text"),
        Field("warranty_until", "Warranty until", "date"),
    ),
    # The currency belongs to the price: it is not a value of its own.
    empty={
        "purchased_at": None,
        "price": None,
        "currency": None,
        "vendor": None,
        "warranty_until": None,
    },
)
BLOCKS = {block.key: block for block in (DETAILS, PURCHASE)}
BLOCK_BY_FLAG = {block.flag: block for block in (DETAILS, PURCHASE)}


def recorded_purchase(values: dict) -> bool:
    return bool(PURCHASE.recorded({**values, "currency": None}))


def shown_on_create(is_place: bool, values: dict) -> dict:
    """A new Thing shows both blocks; a new place shows Purchase only with a value in it."""

    return {"details_shown": True, "purchase_shown": not is_place or recorded_purchase(values)}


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
        setattr(thing, block.flag, True)
        events.append(
            event(
                workspace_id,
                thing.id,
                "builtin_added",
                {"block": block.key.value, "name": block.name, "reason": "values_set"},
            )
        )
    return events


async def _reloaded(db: AsyncSession, workspace_id: UUID, thing_id: UUID) -> ThingOut:
    thing = (
        await db.execute(
            select(Thing)
            .options(selectinload(Thing.tags))
            .where(Thing.id == thing_id, Thing.workspace_id == workspace_id)
            .execution_options(populate_existing=True)
        )
    ).scalar_one()
    return ThingOut.model_validate(await presenters.detail(db, workspace_id, thing))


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


def hide_block(workspace_id: UUID, thing: Thing, block: Block) -> list:
    """Clear the block's values (quantity back to 1) and hide it; its history
    entry, none if it is hidden already."""

    if not getattr(thing, block.flag):
        return []
    before = block.values(thing)
    cleared = block.recorded(before)
    changes = {column: {"from": before[column], "to": block.empty[column]} for column in cleared}
    for column, empty in block.empty.items():
        setattr(thing, column, empty)
    setattr(thing, block.flag, False)
    return [
        event(
            workspace_id,
            thing.id,
            "builtin_removed",
            {
                "block": block.key.value,
                "name": block.name,
                # The currency goes with the price: one value, as the page shows it.
                "dropped_values": len([column for column in cleared if column != "currency"]),
                "changes": changes,
            },
        )
    ]


def written_into(block: Block, written: dict) -> bool:
    """Whether ``written`` (a request's fields) names a column of the block."""

    return any(column in written for column in block.empty)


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
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        events = show_block(workspace_id, thing, BLOCKS[block_key])
        if events:
            db.add_all(events)
            thing.updated_at = utc_now()
            await db.flush()
        result = await _reloaded(db, workspace_id, thing.id)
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
        thing = await get_owned_thing(db, workspace_id, thing_id, for_update=True)
        events = hide_block(workspace_id, thing, BLOCKS[block_key])
        if not events:
            raise errors.builtin_not_shown()
        db.add_all(events)
        thing.updated_at = utc_now()
        await db.flush()
        result = await _reloaded(db, workspace_id, thing.id)
        await uow.commit()
        return result


async def builtin_classes(workspace: OperationContext, db: AsyncSession) -> BuiltinClassesOut:
    """The built-in classes and how many of the workspace's Things show each."""

    workspace_id = workspace.workspace_id
    counts = (
        await db.execute(
            select(
                func.count().filter(Thing.details_shown),
                func.count().filter(Thing.purchase_shown),
            ).where(Thing.workspace_id == workspace_id)
        )
    ).one()
    shown = dict(zip((DETAILS.key, PURCHASE.key), counts, strict=True))
    return BuiltinClassesOut.model_validate(
        {
            "items": [
                {
                    "key": block.key,
                    "name": block.name,
                    "fields": [
                        {"key": item.column, "name": item.name, "type": item.type}
                        for item in block.fields
                    ],
                    "things_count": shown[block.key],
                }
                for block in BLOCKS.values()
            ]
        }
    )
