"""The classes a workspace starts with (Desktop PC, Laptop, Server, Phone,
Display, Memory module, Drive), so a first Thing can be a Phone or a Server
without making the class first.

Only a workspace being created gets them, in the transaction that creates it
(``seed``): one that has any class of its own already, or exists from before,
is left as it is. ``THING_STARTER_CLASSES=0`` turns them off: the routes that
create a workspace read it (``app.config``) and say so here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.classes.commands import write_field
from app.contracts.classes import ClassFieldIn, FieldType
from db.models import ClassField, ThingClass


@dataclass(frozen=True, slots=True)
class _Field:
    name: str
    type: FieldType
    unit: str | None = None
    required: bool = False
    min: int = 0
    max: int | None = None
    # The starter classes a slot is for, by name.
    accepts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Class:
    name: str
    description: str
    fields: list[_Field] = field(default_factory=list)


ITEM, TEXT, NUMBER = FieldType.ITEM, FieldType.TEXT, FieldType.NUMBER
_RAM = ("Memory module",)
_DRIVES = ("Drive",)

# What a slot accepts comes first: a class is made after the ones it names.
STARTER_CLASSES: list[_Class] = [
    _Class(
        "Memory module",
        "RAM sticks",
        [
            _Field("Capacity", NUMBER, "GB", required=True),
            _Field("Speed", NUMBER, "MT/s"),
            _Field("Type", TEXT),
        ],
    ),
    _Class(
        "Drive",
        "SSDs and hard drives",
        [
            _Field("Capacity", NUMBER, "TB", required=True),
            _Field("Interface", TEXT),
            _Field("Form factor", TEXT),
        ],
    ),
    _Class(
        "Desktop PC",
        "A computer at a desk",
        [
            _Field("Motherboard", ITEM, min=1, max=1),
            _Field("CPU", ITEM, min=1, max=1),
            _Field("CPU cooler", ITEM, max=1),
            _Field("RAM", ITEM, min=1, accepts=_RAM),
            _Field("Storage", ITEM, min=1, accepts=_DRIVES),
            _Field("GPU", ITEM),
            _Field("PCIe cards", ITEM),
            _Field("PSU", ITEM, min=1, max=1),
            _Field("Case", ITEM, max=1),
            _Field("Case fans", ITEM),
            _Field("Hostname", TEXT),
        ],
    ),
    _Class(
        "Laptop",
        "Notebooks and their kit",
        [
            _Field("RAM", ITEM, accepts=_RAM),
            _Field("Storage", ITEM, min=1, accepts=_DRIVES),
            _Field("Charger", ITEM, max=1),
            _Field("Screen size", NUMBER, "″"),
            _Field("Hostname", TEXT),
        ],
    ),
    _Class(
        "Server",
        "Rack or tower machines",
        [
            _Field("Motherboard", ITEM, min=1, max=1),
            _Field("CPU", ITEM, min=1, max=2),
            _Field("CPU cooler", ITEM, max=2),
            _Field("RAM", ITEM, min=1, accepts=_RAM),
            _Field("PSU", ITEM, min=1),
            _Field("Storage", ITEM, min=1, accepts=_DRIVES),
            _Field("GPU", ITEM),
            _Field("Network cards", ITEM),
            _Field("Fans", ITEM),
            _Field("Case", ITEM, max=1),
            _Field("Form factor", TEXT),
            _Field("Rack units", NUMBER, "U"),
            _Field("Hostname", TEXT),
        ],
    ),
    _Class(
        "Phone",
        "Phones and tablets",
        [
            _Field("Storage", NUMBER, "GB", required=True),
            _Field("IMEI", TEXT),
            _Field("Case", ITEM, max=1),
            _Field("Screen protector", ITEM, max=1),
            _Field("Memory card", ITEM, max=1),
            _Field("Charger", ITEM, max=1),
        ],
    ),
    _Class(
        "Display",
        "Monitors and TVs",
        [
            _Field("Size", NUMBER, "″", required=True),
            _Field("Resolution", TEXT, required=True),
            _Field("Refresh rate", NUMBER, "Hz"),
            _Field("Panel", TEXT),
            _Field("Stand", ITEM, max=1),
        ],
    ),
]


def untouched(row: ThingClass, names: Mapping[UUID, str]) -> bool:
    """Whether ``row`` is a starter class nobody changed. ``names``: the
    workspace's classes by id."""

    template = next((item for item in STARTER_CLASSES if item.name == row.name), None)
    if template is None:
        return False
    if (row.description, row.name_template, row.counted, row.parent_id) != (
        template.description,
        None,
        False,
        None,
    ):
        return False
    here = [
        (
            _Field(
                item.name,
                FieldType(item.field_type),
                item.unit,
                item.required,
                item.min_count,
                item.max_count,
                tuple(names.get(class_id, "") for class_id in item.accepts_class_ids),
            ),
            item.default_value,
            item.follows_field_id or item.follows_column,
        )
        for item in row.fields
    ]
    return here == [(spec, None, None) for spec in template.fields]


async def seed(db: AsyncSession, workspace_id: UUID, *, enabled: bool) -> None:
    """The starter classes in the workspace being created, if ``enabled`` and
    it has no class yet."""

    if not enabled:
        return
    has_one = await db.scalar(
        select(ThingClass.id)
        .where(ThingClass.workspace_id == workspace_id, ThingClass.builtin_key.is_(None))
        .limit(1)
    )
    if has_one is not None:
        return
    made: dict[str, UUID] = {}
    for template in STARTER_CLASSES:
        cls = ThingClass(
            workspace_id=workspace_id, name=template.name, description=template.description
        )
        db.add(cls)
        await db.flush()
        for position, spec in enumerate(template.fields):
            item = ClassField(workspace_id=workspace_id, class_id=cls.id, accepts=[])
            write_field(
                item,
                ClassFieldIn(
                    name=spec.name,
                    type=spec.type,
                    unit=spec.unit,
                    required=spec.required,
                    min=spec.min,
                    max=spec.max,
                    accepts_class_ids=[made[name] for name in spec.accepts],
                ),
                position,
            )
            db.add(item)
        made[template.name] = cls.id
    await db.flush()
