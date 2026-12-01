"""Thinginator application failures with no HTTP dependency."""

from __future__ import annotations

from uuid import UUID

from inator_backend_kit.errors import (
    ApplicationError,
    ConflictError,
    ForbiddenError,
    InvalidInputError,
    NotFoundError,
    UnavailableError,
)

THING_NOT_FOUND = "thing.not_found"
PARENT_NOT_FOUND = "thing.parent_not_found"
MOVE_CYCLE = "thing.move_cycle"
MOVE_QUANTITY = "thing.move_quantity"
HAS_CHILDREN = "thing.has_children"
SUBTREE_CHANGED = "thing.subtree_changed"
FILTER_CONFLICT = "thing.filter_conflict"
SORT_CONFLICT = "thing.sort_conflict"
EVENT_NOT_FOUND = "thing.event_not_found"
QUERY_INVALID = "thing.query_invalid"
SORT_FIELD_INVALID = "thing.sort_field_invalid"
FIELDS_INVALID = "thing.fields_invalid"
CHILDREN_TOO_MANY = "thing.children_too_many"
COLUMNS_INVALID = "thing.columns_invalid"
BULK_COUNT_CHANGED = "thing.bulk_count_changed"
BULK_TOO_MANY = "thing.bulk_too_many"
BULK_LEFT_OUT_INSIDE = "thing.bulk_left_out_inside"
BULK_EDIT_NAME_INVALID = "thing.bulk_edit_name_invalid"
BULK_EDIT_TAGS_TOO_MANY = "thing.bulk_edit_tags_too_many"
BULK_EDIT_NOT_FOUND = "thing.bulk_edit_not_found"
BULK_EDIT_UNDONE = "thing.bulk_edit_undone"
BULK_EDIT_CHANGED = "thing.bulk_edit_changed"


def thing_not_found() -> NotFoundError:
    return NotFoundError(THING_NOT_FOUND, "Thing not found")


def parent_not_found() -> NotFoundError:
    # Another workspace's Thing answers like one that never existed.
    return NotFoundError(PARENT_NOT_FOUND, "Parent thing not found")


def event_not_found() -> NotFoundError:
    # Another Thing's entry answers like one that never existed.
    return NotFoundError(EVENT_NOT_FOUND, "History entry not found")


def move_cycle() -> ConflictError:
    return ConflictError(
        MOVE_CYCLE, "A thing cannot be moved into itself or into a thing inside it"
    )


def move_quantity(quantity: int) -> ConflictError:
    # Counted against the quantity read under the tree lock: a split of the
    # same Thing that landed first leaves fewer than the second one saw.
    return ConflictError(
        MOVE_QUANTITY,
        f"There are {quantity} of this thing now: move at most that many",
        params={"quantity": quantity},
    )


def subtree_changed(descendants_count: int) -> ConflictError:
    return ConflictError(
        SUBTREE_CHANGED,
        f"The thing holds {descendants_count} things now, not as many as were counted: "
        "look again before deleting them",
        params={"descendants_count": descendants_count},
    )


def bulk_count_changed(count: int, expected: int) -> ConflictError:
    # ``count``: how many the search finds now, less those left out.
    return ConflictError(
        BULK_COUNT_CHANGED,
        f"The search finds {count} {'thing' if count == 1 else 'things'} now, not {expected}: "
        "nothing was changed, look again and confirm",
        params={"count": count},
    )


def bulk_left_out_inside(left_out: str, holder: str) -> ConflictError:
    # Deleting a found Thing with all it holds would take one the user let go.
    return ConflictError(
        BULK_LEFT_OUT_INSIDE,
        f"{left_out} was left out, but it is inside {holder}, which would be deleted "
        "with all it holds: nothing was changed",
        params={"left_out": left_out, "holder": holder},
    )


def bulk_too_many(count: int, limit: int) -> InvalidInputError:
    return InvalidInputError(
        BULK_TOO_MANY,
        f"The search finds {count} things; at most {limit} can be changed at once: "
        "narrow the search",
        params={"count": count, "limit": limit},
    )


def bulk_edit_name_invalid(limit: int) -> ConflictError:
    # The name template, filled for this Thing, is empty or too long.
    return ConflictError(
        BULK_EDIT_NAME_INVALID,
        f"The new name would be empty or longer than {limit} characters",
        params={"limit": limit},
    )


def bulk_edit_tags_too_many(limit: int) -> ConflictError:
    return ConflictError(
        BULK_EDIT_TAGS_TOO_MANY,
        f"It would carry more than {limit} tags",
        params={"limit": limit},
    )


def bulk_edit_not_found() -> NotFoundError:
    return NotFoundError(BULK_EDIT_NOT_FOUND, "That edit is not one of this workspace's")


def bulk_edit_undone() -> ConflictError:
    return ConflictError(BULK_EDIT_UNDONE, "That edit is undone already")


def bulk_edit_changed(name: str) -> ConflictError:
    # A Thing of the edit holds something else now than the edit wrote.
    return ConflictError(
        BULK_EDIT_CHANGED,
        f"“{name}” was changed again since: nothing was put back, undo it by hand",
        params={"name": name},
    )


def bulk_failed(name: str, error: ApplicationError) -> ApplicationError:
    """One Thing's refusal, failing an action by search whole: its own code
    and kind, its name before its message."""

    failure = type(error)(error.code, f"“{name}”: {error.message}", params=error.params)
    return failure


def has_children(children_count: int) -> ConflictError:
    return ConflictError(
        HAS_CHILDREN,
        "The thing holds other things: say whether to move them to its parent "
        "or delete them with it",
        params={"children_count": children_count},
    )


def filter_conflict() -> InvalidInputError:
    return InvalidInputError(FILTER_CONFLICT, "Use either parent_id or top_level, not both")


def query_invalid(message: str, start: int, end: int) -> InvalidInputError:
    # ``start``/``end``: the span of ``q`` the message is about, in Unicode
    # code points, end exclusive.
    return InvalidInputError(QUERY_INVALID, message, params={"start": start, "end": end})


def tile_query_invalid(
    message: str, tile: int, part: str, start: int, end: int
) -> InvalidInputError:
    # A group's ``tile`` (its index in the tiles sent) and which of its
    # searches (``query`` or ``note_query``) the span is in.
    return InvalidInputError(
        QUERY_INVALID, message, params={"tile": tile, "part": part, "start": start, "end": end}
    )


def sort_conflict() -> InvalidInputError:
    return InvalidInputError(SORT_CONFLICT, "This sort has its direction built in")


def sort_field_invalid() -> InvalidInputError:
    return InvalidInputError(
        SORT_FIELD_INVALID,
        "sort=field takes sort_field, a class field as class.field; no other sort does",
    )


def fields_invalid(most: int) -> InvalidInputError:
    return InvalidInputError(
        FIELDS_INVALID,
        f"fields are class fields as class.field, at most {most}",
        params={"most": most},
    )


def children_too_many(most: int) -> InvalidInputError:
    return InvalidInputError(
        CHILDREN_TOO_MANY,
        f"the parents named times limit is at most {most}: ask fewer or a lower limit",
        params={"most": most},
    )


def columns_invalid(most: int) -> InvalidInputError:
    return InvalidInputError(
        COLUMNS_INVALID,
        f"columns are the table's columns (name, price…) or class fields as class.field,"
        f" at most {most}",
        params={"most": most},
    )


ASSET_ID_TAKEN = "thing.asset_id_taken"


ASSET_IDS_MOVED = "thing.asset_ids_moved"


def asset_ids_moved(asset_id: int | None, label: str | None) -> ConflictError:
    return ConflictError(
        ASSET_IDS_MOVED,
        f"The next free asset id is now {label or 'none'}",
        params={"asset_id": asset_id, "asset_label": label},
    )


def asset_id_taken(asset_id: int, label: str, thing_id: UUID, thing_name: str) -> ConflictError:
    return ConflictError(
        ASSET_ID_TAKEN,
        f"Asset {label} already belongs to {thing_name}",
        params={
            "asset_id": asset_id,
            "asset_label": label,
            "thing_id": str(thing_id),
            "thing_name": thing_name,
        },
    )


CLASS_NOT_FOUND = "class.not_found"
CLASS_NAME_TAKEN = "class.name_taken"
CLASS_NAME_RESERVED = "class.name_reserved"
CLASS_FIELD_UNKNOWN = "class.field_unknown"
CLASS_NAME_TEMPLATE_UNKNOWN = "class.name_template_unknown"
CLASS_FIELD_TYPE_IN_USE = "class.field_type_in_use"
CLASS_OPTION_IN_USE = "class.option_in_use"
CLASS_IN_USE = "class.in_use"
CLASS_USE_CHANGED = "class.use_changed"
CLASS_STALE = "class.stale"
ACCEPTS_CLASS_NOT_FOUND = "class.accepts_class_not_found"
CLASS_NOT_APPLIED = "thing.class_not_applied"
ARCHIVED_VALUE_NOT_FOUND = "thing.archived_value_not_found"
CLASS_PARENT_NOT_FOUND = "class.parent_not_found"
CLASS_PARENT_LOOP = "class.parent_loop"
CLASS_PARENT_TOO_DEEP = "class.parent_too_deep"
CLASS_FIELD_INHERITED = "class.field_inherited"
CLASS_INHERITED = "thing.class_inherited"
CLASS_PARENT_CHANGE_UNCONFIRMED = "class.parent_change_unconfirmed"
ARCHIVED_VALUE_NO_FIELD = "thing.archived_value_no_field"
BUILTIN_NOT_SHOWN = "thing.builtin_not_shown"
FIELD_NOT_APPLICABLE = "thing.field_not_applicable"
INVALID_NUMBER = "thing.invalid_number"
INVALID_URL = "thing.invalid_url"
INVALID_FIELD_VALUE = "thing.invalid_field_value"
SLOT_NOT_IN_CLASS = "thing.slot_not_in_class"
SLOT_FULL = "thing.slot_full"
SLOT_MAX_BELOW_COUNT = "thing.slot_max_below_count"
BUILTIN_FIELD_LOCKED = "class.builtin_field_locked"
BUILTIN_FIELD_NAME_TAKEN = "class.builtin_field_name_taken"
BUILTIN_ORDER_INVALID = "class.builtin_order_invalid"
FIELD_DEFAULT_INVALID = "class.field_default_invalid"
FIELD_SOURCE_INVALID = "class.field_source_invalid"
DEFAULT_CLASS_NOT_FOUND = "settings.default_class_not_found"
CLASS_FILE_OUTSIDE = "class.file_reference_outside"
CLASS_FILE_REFERENCE = "class.file_reference_invalid"
CLASS_IMPORT_UNRESOLVED = "class.import_unresolved"
CLASS_EXPORT_TOO_MANY = "class.export_too_many"


def class_not_found() -> NotFoundError:
    # Another workspace's class answers like one that never existed.
    return NotFoundError(CLASS_NOT_FOUND, "Class not found")


def class_name_taken(alike: str | None = None) -> ConflictError:
    if alike is None:
        return ConflictError(CLASS_NAME_TAKEN, "Another class already has this name")
    # Only case, spaces or punctuation apart: the search would read both as one.
    return ConflictError(
        CLASS_NAME_TAKEN,
        f'The search reads this name as "{alike}", another class: '
        "make them differ in more than case, spaces and punctuation",
        params={"name": alike},
    )


def class_name_reserved(section: str) -> InvalidInputError:
    return InvalidInputError(
        CLASS_NAME_RESERVED,
        f"Reserved for the built-in {section} section",
        params={"field": "name"},
    )


def class_name_template_unknown(tokens: list[str]) -> InvalidInputError:
    named = ", ".join("{" + token + "}" for token in tokens)
    return InvalidInputError(
        CLASS_NAME_TEMPLATE_UNKNOWN,
        f"The name template names what this class does not have: {named}",
        # As written, one ", " apart.
        params={"field": "name_template", "tokens": ", ".join(tokens)},
    )


def class_field_unknown() -> InvalidInputError:
    return InvalidInputError(CLASS_FIELD_UNKNOWN, "A field id is not a field of this class")


# How a refusal names a type: "is not a date".
TYPE_WORDS = {
    "text": "text",
    "number": "a number",
    "url": "an http:// or https:// address",
    "date": "a date such as 2026-11-29",
    "choice": "one of its options",
    "boolean": "yes or no",
}


def class_field_type_in_use(
    field: str,
    values_count: int,
    slotted_count: int,
    unconverted_count: int | None = None,
    field_type: str | None = None,
) -> ConflictError:
    """A slot with Things in it (or a field with values becoming a slot), or a
    field holding values the new type cannot take (``unconverted_count`` of
    the ``values_count``; a type change keeps each value that reads as the new
    type). Those the save may archive instead (``archive_unconverted``), said
    by ``archivable``."""

    params = {"field": field, "values_count": values_count, "slotted_count": slotted_count}
    if unconverted_count is None or field_type is None:
        return ConflictError(
            CLASS_FIELD_TYPE_IN_USE,
            "The field's type cannot change while Things have values in it or sit in it",
            params=params,
        )
    return ConflictError(
        CLASS_FIELD_TYPE_IN_USE,
        f"{field} cannot become {TYPE_WORDS.get(field_type, field_type)}: "
        f"{unconverted_count} of {values_count} things hold a value that is not. "
        "Change or clear those values first, or keep them as archived values",
        params={
            **params,
            "unconverted_count": unconverted_count,
            "type": field_type,
            "archivable": True,
        },
    )


def class_option_in_use(
    field: str, option: str, values_count: int, unconverted_count: int | None = None
) -> ConflictError:
    """A choice field's option left out of its list while Things hold it:
    ``values_count`` of them hold ``option``; ``unconverted_count`` hold one
    of the options left out (what ``archive_unconverted`` archives)."""

    return ConflictError(
        CLASS_OPTION_IN_USE,
        f"{values_count} {'thing holds' if values_count == 1 else 'things hold'} "
        f"{option} in {field}: rename the option, change those things first, "
        "or keep their values as archived values",
        params={
            "field": field,
            "option": option,
            "values_count": values_count,
            "unconverted_count": values_count if unconverted_count is None else unconverted_count,
            "archivable": True,
        },
    )


def class_use_changed(things_count: int) -> ConflictError:
    return ConflictError(
        CLASS_USE_CHANGED,
        f"{things_count} things carry this class now, not as many as were counted: "
        "look again before deleting it",
        params={"things_count": things_count},
    )


def class_in_use(things_count: int) -> ConflictError:
    return ConflictError(
        CLASS_IN_USE,
        "Things carry this class: say detach=true to remove it from them",
        params={"things_count": things_count},
    )


def class_stale() -> ConflictError:
    # A save of a class (or built-in class) that changed after the editor read it.
    return ConflictError(
        CLASS_STALE, "The class changed meanwhile: it is not the one this was edited from"
    )


def accepts_class_not_found() -> NotFoundError:
    return NotFoundError(ACCEPTS_CLASS_NOT_FOUND, "The class a slot accepts was not found")


def class_not_applied() -> NotFoundError:
    return NotFoundError(CLASS_NOT_APPLIED, "The thing does not carry this class")


def class_parent_not_found() -> NotFoundError:
    return NotFoundError(CLASS_PARENT_NOT_FOUND, "The class it extends was not found")


def class_parent_loop() -> ConflictError:
    return ConflictError(
        CLASS_PARENT_LOOP, "A class cannot extend itself or a class that extends it"
    )


def class_parent_too_deep(most: int) -> ConflictError:
    return ConflictError(
        CLASS_PARENT_TOO_DEEP,
        f"At most {most} classes can extend one another in a row",
        params={"most": most},
    )


def class_field_inherited(field: str, other: str) -> ConflictError:
    # A Thing of both would show two fields of the name.
    return ConflictError(
        CLASS_FIELD_INHERITED,
        f"{other} has a field {field} too: a class and the classes it extends "
        "or that extend it name their fields apart",
        params={"field": field, "class": other},
    )


def class_parent_change_unconfirmed(things: int) -> ConflictError:
    # Each of them gains the fields of the new chain and loses (to its
    # archived values) those of the classes it no longer extends.
    return ConflictError(
        CLASS_PARENT_CHANGE_UNCONFIRMED,
        f"Changing the class it extends changes {things} "
        f"{'Thing' if things == 1 else 'Things'}: save again to confirm",
        params={"things": things},
    )


def class_inherited(name: str, via: str) -> ConflictError:
    return ConflictError(
        CLASS_INHERITED,
        f"{name} comes with {via}: remove {via} instead",
        params={"class": name, "via": via},
    )


def archived_value_not_found() -> NotFoundError:
    return NotFoundError(ARCHIVED_VALUE_NOT_FOUND, "Archived value not found")


def archived_value_no_field(field: str) -> ConflictError:
    # Restore needs a field of the Thing's classes of the value's name that reads it.
    return ConflictError(
        ARCHIVED_VALUE_NO_FIELD,
        f"The thing has no field {field} that can hold this value",
        params={"field": field},
    )


def builtin_not_shown() -> NotFoundError:
    return NotFoundError(BUILTIN_NOT_SHOWN, "The thing does not show this built-in class")


def builtin_field_locked(field: str) -> InvalidInputError:
    return InvalidInputError(
        BUILTIN_FIELD_LOCKED,
        "This built-in field cannot be hidden: quantity, price and currency drive totals and counts",
        params={"field": field},
    )


def builtin_field_name_taken(field: str) -> InvalidInputError:
    return InvalidInputError(
        BUILTIN_FIELD_NAME_TAKEN,
        "A built-in field of this class already has this name",
        params={"field": field},
    )


def builtin_order_invalid(expected: list) -> InvalidInputError:
    return InvalidInputError(
        BUILTIN_ORDER_INVALID,
        "The order must name each built-in field and each custom field once",
        params={"expected": ", ".join(str(entry) for entry in expected)},
    )


def field_default_invalid(field: str, reason: str) -> InvalidInputError:
    return InvalidInputError(
        FIELD_DEFAULT_INVALID,
        "A field's default value must be a value the field takes",
        params={"field": field, "reason": reason},
    )


def field_source_invalid(field: str, reason: str) -> InvalidInputError:
    """A field that follows (or copies from) what it cannot: itself, a field
    that follows another, a slot, another type, nothing there; or a choice
    field asked to follow one."""

    return InvalidInputError(
        FIELD_SOURCE_INVALID,
        "A field can follow a field or built-in field of its own type that follows nothing",
        params={"field": field, "reason": reason},
    )


def class_file_outside(field: str, reference: str, how: str) -> InvalidInputError:
    """A class file's field that refers to a class not in the file: the file
    would not hold together on its own."""

    what = {"follows": "follows", "extends": "extends"}.get(how, "accepts the class")
    return InvalidInputError(
        CLASS_FILE_OUTSIDE,
        f"{field} {what} {reference}, which is not in the file: export the classes it "
        "refers to together with it",
        params={"field": field, "reference": reference},
    )


def class_file_reference(field: str, reference: str, reason: str) -> InvalidInputError:
    return InvalidInputError(
        CLASS_FILE_REFERENCE,
        f"{field} follows {reference}: {reason}",
        params={"field": field, "reference": reference, "reason": reason},
    )


def class_import_changed(names: list[str]) -> ConflictError:
    # A class of a conflict saved after the preview: the choice was for the one shown.
    return ConflictError(
        CLASS_STALE,
        "These classes changed after the preview: look at the preview again",
        params={"classes": ", ".join(names)},
    )


def class_import_fields_changed(fields: list[str]) -> ConflictError:
    # Add chosen for a built-in class's field that cannot be added: the class
    # has one of its name now (or the preview never offered Add).
    return ConflictError(
        CLASS_STALE,
        "These fields cannot be added to the built-in classes now: look at the preview again",
        params={"fields": "; ".join(fields)},
    )


def class_export_too_many(count: int, most: int) -> InvalidInputError:
    return InvalidInputError(
        CLASS_EXPORT_TOO_MANY,
        f"These are {count} classes, and a file holds at most {most}: "
        "select fewer classes and export them in parts",
        params={"count": count, "most": most},
    )


def class_import_unresolved(names: list[str]) -> ConflictError:
    # Classes the preview did not show as conflicts: one was added meanwhile.
    return ConflictError(
        CLASS_IMPORT_UNRESOLVED,
        "This workspace has classes of these keys now, and the import does not say "
        "what to do with them: look at the preview again",
        params={"classes": ", ".join(names)},
    )


def default_class_not_found() -> InvalidInputError:
    return InvalidInputError(
        DEFAULT_CLASS_NOT_FOUND, "A default class must be a class of the workspace"
    )


def field_not_applicable() -> InvalidInputError:
    return InvalidInputError(
        FIELD_NOT_APPLICABLE,
        "The field is not a text or number field of a class the thing carries",
    )


# The field by name, for the words, and by id (``field_id``, as the request
# sent it), so a form shows the error at that field.
def invalid_number(field: str, field_id: UUID) -> InvalidInputError:
    return InvalidInputError(
        INVALID_NUMBER,
        "The value of a number field must be a number",
        params={"field": field, "field_id": str(field_id)},
    )


def number_too_fine(field: str, field_id: UUID, decimals: int) -> InvalidInputError:
    """A number with more decimals than a number field keeps: refused, not
    rounded away (``0.0000001`` would be stored as ``0``)."""

    return InvalidInputError(
        INVALID_NUMBER,
        f"A number field keeps at most {decimals} decimals",
        params={"field": field, "field_id": str(field_id), "decimals": decimals},
    )


def invalid_field_value(field: str, field_id: UUID, field_type: str) -> InvalidInputError:
    """A value a date, choice or yes/no field cannot hold."""

    return InvalidInputError(
        INVALID_FIELD_VALUE,
        f"The value of {field} must be {TYPE_WORDS.get(field_type, field_type)}",
        params={"field": field, "field_id": str(field_id), "type": field_type},
    )


def invalid_url(field: str, field_id: UUID) -> InvalidInputError:
    return InvalidInputError(
        INVALID_URL,
        "The value of a link field must be an http:// or https:// address",
        params={"field": field, "field_id": str(field_id)},
    )


def slot_not_in_class() -> InvalidInputError:
    return InvalidInputError(
        SLOT_NOT_IN_CLASS, "The slot is not an item field of a class the parent carries"
    )


def slot_full(max_count: int) -> ConflictError:
    return ConflictError(SLOT_FULL, "The slot is full", params={"max": max_count})


def slot_max_below_count(field: str, max_count: int, count: int) -> ConflictError:
    return ConflictError(
        SLOT_MAX_BELOW_COUNT,
        "A thing already holds more in this slot than the new maximum",
        params={"field": field, "max": max_count, "count": count},
    )


MAINTENANCE_NOT_FOUND = "maintenance.not_found"
MAINTENANCE_LIMIT = "maintenance.limit_reached"


def maintenance_not_found() -> NotFoundError:
    # Another Thing's entry answers like one that never existed.
    return NotFoundError(MAINTENANCE_NOT_FOUND, "Maintenance entry not found")


def maintenance_limit(limit: int) -> ConflictError:
    return ConflictError(
        MAINTENANCE_LIMIT,
        f"A thing holds at most {limit} maintenance entries",
        params={"limit": limit},
    )


MAINTENANCE_NOT_OPEN = "maintenance.not_open"
MAINTENANCE_NOT_REPEATING = "maintenance.not_repeating"
MAINTENANCE_SERIES_OPEN_EXISTS = "maintenance.series_open_exists"
MAINTENANCE_SERIES_NOT_FOUND = "maintenance.series_not_found"
MAINTENANCE_SERIES_LIMIT = "maintenance.series_limit_reached"


def maintenance_not_open() -> ConflictError:
    # Done or skipped already: a second Mark done plans no second next one.
    return ConflictError(MAINTENANCE_NOT_OPEN, "This maintenance entry is done or skipped already")


def maintenance_not_repeating() -> ConflictError:
    return ConflictError(MAINTENANCE_NOT_REPEATING, "Only a repeating entry can be skipped")


def maintenance_series_open_exists() -> ConflictError:
    # Un-doing a done occurrence while the next one it planned is still open.
    return ConflictError(
        MAINTENANCE_SERIES_OPEN_EXISTS,
        "This series already has an open entry; delete it first",
    )


def maintenance_series_not_found() -> NotFoundError:
    return NotFoundError(MAINTENANCE_SERIES_NOT_FOUND, "Maintenance series not found")


def maintenance_series_limit(limit: int) -> ConflictError:
    return ConflictError(
        MAINTENANCE_SERIES_LIMIT,
        f"A thing holds at most {limit} repeating maintenance series",
        params={"limit": limit},
    )


MAINTENANCE_RULE_NOT_FOUND = "maintenance.rule_not_found"
MAINTENANCE_RULE_LIMIT = "maintenance.rule_limit_reached"


def maintenance_rule_not_found() -> NotFoundError:
    return NotFoundError(MAINTENANCE_RULE_NOT_FOUND, "Maintenance rule not found")


def maintenance_rule_limit(limit: int) -> ConflictError:
    return ConflictError(
        MAINTENANCE_RULE_LIMIT,
        f"A workspace holds at most {limit} maintenance rules",
        params={"limit": limit},
    )


PURCHASE_NOT_FOUND = "purchase.not_found"
PURCHASE_LIMIT = "purchase.limit_reached"
PURCHASE_STOCK_FULL = "purchase.stock_full"
PURCHASE_RECEIPT_NOT_FOUND = "purchase.receipt_not_found"


def purchase_not_found() -> NotFoundError:
    # Another Thing's purchase answers like one that never existed.
    return NotFoundError(PURCHASE_NOT_FOUND, "Purchase not found")


def purchase_limit(limit: int) -> ConflictError:
    return ConflictError(
        PURCHASE_LIMIT, f"A thing holds at most {limit} purchases", params={"limit": limit}
    )


def purchase_stock_full(quantity: int, limit: int) -> ConflictError:
    return ConflictError(
        PURCHASE_STOCK_FULL,
        f"There are {quantity} of this thing: adding this purchase would pass {limit}",
        params={"quantity": quantity, "limit": limit},
    )


def purchase_receipt_not_found() -> InvalidInputError:
    # A receipt is one of the Thing's own documents, never another Thing's.
    return InvalidInputError(
        PURCHASE_RECEIPT_NOT_FOUND, "The receipt must be one of this thing's documents"
    )


FILE_NOT_FOUND = "file.not_found"
FILE_MISSING = "file.missing"
FILE_TOO_LARGE = "file.too_large"
FILE_UNSUPPORTED = "file.unsupported_type"
FILE_LIMIT = "file.limit_reached"
FILE_UPLOADS_BUSY = "file.uploads_busy"
PHOTO_ORDER_MISMATCH = "file.photo_order_mismatch"


def file_not_found() -> NotFoundError:
    return NotFoundError(FILE_NOT_FOUND, "File not found")


def file_missing() -> InvalidInputError:
    return InvalidInputError(FILE_MISSING, "Send the file as the multipart field 'file'")


def file_uploads_busy(retry_after_seconds: int) -> UnavailableError:
    # Every upload slot of the process stayed taken; the body was not read.
    return UnavailableError(
        FILE_UPLOADS_BUSY,
        "The server is busy with other uploads; try again in a few seconds",
        params={"retry_after_seconds": retry_after_seconds},
    )


def file_too_large(max_bytes: int) -> InvalidInputError:
    return InvalidInputError(
        FILE_TOO_LARGE, "The file is larger than allowed", params={"max_bytes": max_bytes}
    )


def unsupported_file() -> InvalidInputError:
    return InvalidInputError(
        FILE_UNSUPPORTED,
        "Photos must be JPEG, PNG, WebP or AVIF; documents PDF, one of those images or text",
    )


def file_limit(limit: int) -> ConflictError:
    return ConflictError(
        FILE_LIMIT,
        "This thing already has as many files of this kind as allowed",
        params={"limit": limit},
    )


def photo_order_mismatch() -> InvalidInputError:
    return InvalidInputError(PHOTO_ORDER_MISMATCH, "List every photo of the thing exactly once")


IMPORT_NOT_FOUND = "import.not_found"
IMPORT_IN_PROGRESS = "import.in_progress"
IMPORT_NOT_STARTABLE = "import.not_startable"
IMPORT_RUN_SETTINGS_FIXED = "import.run_settings_fixed"
IMPORT_TOO_LARGE = "import.too_large"
IMPORT_INVALID_ARCHIVE = "import.invalid_archive"
IMPORT_UNSUPPORTED_VERSION = "import.unsupported_version"
IMPORT_ARCHIVE_TOO_LARGE = "import.archive_too_large"
IMPORT_EXPORT_TOO_COMPLEX = "import.export_too_complex"
IMPORT_BUSY = "import.busy"


EXPORT_TOO_LARGE = "export.too_large"
EXPORT_BUSY = "export.busy"


def export_too_large(max_json_bytes: int) -> InvalidInputError:
    # Its JSON is held in memory until it is compressed, before anything is sent.
    return InvalidInputError(
        EXPORT_TOO_LARGE,
        "This export holds more than the server prepares at once: export a part of it "
        "(a place with what it holds, or the Things picked), or raise "
        "THING_EXPORT_MAX_JSON_BYTES on the server",
        params={"max_json_bytes": max_json_bytes, "limit": "THING_EXPORT_MAX_JSON_BYTES"},
    )


def export_busy(retry_after_seconds: int) -> UnavailableError:
    return UnavailableError(
        EXPORT_BUSY,
        "Another export is being prepared right now; try again in a minute",
        params={"retry_after_seconds": retry_after_seconds},
    )


def import_not_found() -> NotFoundError:
    # Another workspace's import answers like one that never existed.
    return NotFoundError(IMPORT_NOT_FOUND, "Import not found")


def import_in_progress() -> ConflictError:
    return ConflictError(
        IMPORT_IN_PROGRESS, "An import is already running in this workspace; wait for it to finish"
    )


def import_not_startable(status: str) -> ConflictError:
    return ConflictError(
        IMPORT_NOT_STARTABLE,
        "This import cannot be started now",
        params={"status": status},
    )


def import_run_settings_fixed(
    currency: str, tags: list[str], destination_id: UUID | None
) -> ConflictError:
    # Things it imported already carry them: the rest must match.
    return ConflictError(
        IMPORT_RUN_SETTINGS_FIXED,
        "An import that already imported things keeps the currency, tags, destination "
        "and choices for classes and fields it started with",
        params={
            "currency": currency,
            "tags": ", ".join(tags),
            "destination_id": str(destination_id) if destination_id else "",
        },
    )


def _in_parts(what: str, limit: str) -> str:
    # What the owner can do about a limit of this server's: a smaller export, or a higher limit.
    return (
        f"The export {what} than one import here takes: import it in parts (export a place "
        f"with what it holds, or the Things picked, one at a time), or raise {limit} on the server"
    )


def import_too_large(max_bytes: int) -> InvalidInputError:
    limit = "THING_IMPORT_MAX_BYTES"
    return InvalidInputError(
        IMPORT_TOO_LARGE,
        _in_parts("is larger", limit),
        params={"max_bytes": max_bytes, "limit": limit},
    )


def import_invalid_archive(
    reason: str, expected: str = "a Homebox collection export"
) -> InvalidInputError:
    return InvalidInputError(
        IMPORT_INVALID_ARCHIVE,
        f"This is not {expected}",
        params={"reason": reason},
    )


def import_unsupported_version(version: int, supported: int) -> InvalidInputError:
    return InvalidInputError(
        IMPORT_UNSUPPORTED_VERSION,
        "This export comes from a newer Thinginator; update this one to import it",
        params={"version": version, "supported_version": supported},
    )


def import_archive_too_large(
    max_entries: int, max_uncompressed_bytes: int, *, entries: bool
) -> InvalidInputError:
    """``entries``: it holds too many files; else it unpacks to too many bytes."""

    limit = "THING_IMPORT_MAX_ENTRIES" if entries else "THING_IMPORT_MAX_UNCOMPRESSED_BYTES"
    return InvalidInputError(
        IMPORT_ARCHIVE_TOO_LARGE,
        _in_parts("holds more files" if entries else "unpacks to more bytes", limit),
        params={
            "max_entries": max_entries,
            "max_uncompressed_bytes": max_uncompressed_bytes,
            "limit": limit,
        },
    )


def import_export_too_complex(
    max_json_bytes: int, max_json_containers: int, max_things: int, *, limit: str
) -> InvalidInputError:
    """``limit``: the setting it passed, ``THING_IMPORT_MAX_JSON_BYTES``,
    ``THING_IMPORT_MAX_JSON_CONTAINERS`` or ``THING_IMPORT_MAX_THINGS``."""

    return InvalidInputError(
        IMPORT_EXPORT_TOO_COMPLEX,
        _in_parts(
            "holds more things" if limit == "THING_IMPORT_MAX_THINGS" else "holds more data",
            limit,
        ),
        params={
            "max_json_bytes": max_json_bytes,
            "max_json_containers": max_json_containers,
            "max_things": max_things,
            "limit": limit,
        },
    )


def import_busy(retry_after_seconds: int) -> UnavailableError:
    # Another export (any workspace's) is being read; the upload is discarded.
    return UnavailableError(
        IMPORT_BUSY,
        "Another export is being read right now; upload this one again in a minute",
        params={"retry_after_seconds": retry_after_seconds},
    )


WORKSPACE_NOT_FOUND = "workspace.not_found"
WORKSPACE_OWNER_REQUIRED = "workspace.owner_required"
WORKSPACE_EDITOR_REQUIRED = "workspace.editor_required"
WORKSPACE_PERSONAL = "workspace.personal"
WORKSPACE_LAST_OWNER = "workspace.last_owner"
WORKSPACE_CONFIRM_MISMATCH = "workspace.confirm_mismatch"
WORKSPACE_IMPORT_RUNNING = "workspace.import_running"
WORKSPACE_MEMBER_NOT_FOUND = "workspace.member_not_found"
WORKSPACE_INVITE_NOT_FOUND = "workspace.invite_not_found"
WORKSPACE_ALREADY_MEMBER = "workspace.already_member"


def workspace_not_found() -> NotFoundError:
    # A workspace the user is not a member of answers like one that never existed.
    return NotFoundError(WORKSPACE_NOT_FOUND, "Workspace not found")


def workspace_owner_required() -> ForbiddenError:
    return ForbiddenError(WORKSPACE_OWNER_REQUIRED, "Only an owner of the workspace can do this")


def workspace_editor_required() -> ForbiddenError:
    return ForbiddenError(
        WORKSPACE_EDITOR_REQUIRED, "Only an owner or an editor of the workspace can do this"
    )


def workspace_personal() -> ConflictError:
    return ConflictError(
        WORKSPACE_PERSONAL,
        "A personal workspace stays with its owner: it cannot be deleted or left",
    )


def workspace_last_owner() -> ConflictError:
    return ConflictError(
        WORKSPACE_LAST_OWNER,
        "The workspace needs an owner: make someone else an owner first",
    )


def workspace_confirm_mismatch() -> InvalidInputError:
    return InvalidInputError(
        WORKSPACE_CONFIRM_MISMATCH, "Type the workspace's name exactly to delete it"
    )


def workspace_import_running() -> ConflictError:
    return ConflictError(
        WORKSPACE_IMPORT_RUNNING,
        "An import is queued or running in this workspace; wait for it to finish",
    )


def workspace_member_not_found() -> NotFoundError:
    return NotFoundError(WORKSPACE_MEMBER_NOT_FOUND, "Member not found")


def workspace_invite_not_found() -> NotFoundError:
    # Used, revoked, expired or never made: the same answer, so a code tells nothing.
    return NotFoundError(WORKSPACE_INVITE_NOT_FOUND, "Invite not found or no longer valid")


def workspace_already_member() -> ConflictError:
    return ConflictError(WORKSPACE_ALREADY_MEMBER, "You are already a member of this workspace")


LIST_NOT_FOUND = "list.not_found"
LIST_NOT_SHARED = "list.not_shared"
LIST_SHARE_NOT_FOUND = "list_share.not_found"
LIST_NAME_TAKEN = "list.name_taken"
LIST_LIMIT = "list.limit"
LIST_NOT_STATIC = "list.not_static"
LIST_STATIC_FILTERS = "list.static_filters"
LIST_MANUAL_SORT = "list.manual_sort"
LIST_ITEM_EXISTS = "list.item_exists"
LIST_ITEM_NOT_FOUND = "list.item_not_found"
LIST_ITEM_LIMIT = "list.item_limit"
LIST_ORDER_STALE = "list.order_stale"
LIST_RESERVATIONS_STATIC = "list.reservations_static"
RESERVATION_FULL = "reservation.full"
RESERVATION_NOT_RESERVABLE = "reservation.not_reservable"
RESERVATION_LIMIT = "reservation.limit"
RESERVATION_NOT_FOUND = "reservation.not_found"
RESERVATION_CODE_UNKNOWN = "reservation.code_unknown"
RESERVATION_CODES_LOCKED = "reservation.codes_locked"


def list_not_found() -> NotFoundError:
    # Another workspace's list answers like one that never existed.
    return NotFoundError(LIST_NOT_FOUND, "List not found")


def list_not_shared() -> NotFoundError:
    return NotFoundError(LIST_NOT_SHARED, "The list has no public link")


def list_share_not_found() -> NotFoundError:
    # Malformed, replaced, turned off or its list deleted: the same answer every time.
    return NotFoundError(LIST_SHARE_NOT_FOUND, "This link does not open a list")


def list_name_taken() -> ConflictError:
    return ConflictError(LIST_NAME_TAKEN, "Another list already has this name")


def list_limit(most: int) -> ConflictError:
    return ConflictError(
        LIST_LIMIT, f"A workspace keeps at most {most} lists", params={"most": most}
    )


def list_not_static() -> ConflictError:
    return ConflictError(
        LIST_NOT_STATIC, "A dynamic list holds what its search finds; Things are put in static ones"
    )


def list_static_filters() -> InvalidInputError:
    return InvalidInputError(
        LIST_STATIC_FILTERS, "A static list holds the Things put in it: it has no search or filters"
    )


def list_manual_sort() -> InvalidInputError:
    return InvalidInputError(
        LIST_MANUAL_SORT, "Only a static list has an order of its own to sort by"
    )


def list_item_exists() -> ConflictError:
    return ConflictError(LIST_ITEM_EXISTS, "This Thing is in the list already")


def list_item_not_found() -> NotFoundError:
    return NotFoundError(LIST_ITEM_NOT_FOUND, "This Thing is not in the list")


def list_item_limit(most: int) -> ConflictError:
    return ConflictError(
        LIST_ITEM_LIMIT, f"A list holds at most {most} Things", params={"most": most}
    )


def list_order_stale() -> ConflictError:
    # The order sent names other Things than the list holds now.
    return ConflictError(
        LIST_ORDER_STALE, "The list changed meanwhile: its Things are not the ones in this order"
    )


def list_reservations_static() -> InvalidInputError:
    return InvalidInputError(
        LIST_RESERVATIONS_STATIC,
        "Only a static list takes reservations: a dynamic one's Things come and go",
    )


def reservation_full(left: int) -> ConflictError:
    return ConflictError(
        RESERVATION_FULL,
        "Someone else reserved this meanwhile: fewer are left than asked for",
        params={"left": left},
    )


def reservation_not_reservable() -> ConflictError:
    return ConflictError(RESERVATION_NOT_RESERVABLE, "This Thing cannot be reserved")


def reservation_limit(most: int) -> ConflictError:
    return ConflictError(
        RESERVATION_LIMIT,
        f"One visitor reserves at most {most} Things of a list",
        params={"most": most},
    )


def reservation_not_found() -> NotFoundError:
    # Another list's reservation answers like one that never existed.
    return NotFoundError(RESERVATION_NOT_FOUND, "Reservation not found")


def reservation_codes_locked(retry_after_seconds: int) -> UnavailableError:
    # Too many codes that matched nothing on this list, from anyone: a minute's pause.
    return UnavailableError(
        RESERVATION_CODES_LOCKED,
        "Too many codes tried on this list; try again in a minute",
        params={"retry_after_seconds": retry_after_seconds},
    )


def reservation_code_unknown() -> NotFoundError:
    # A code that never reserved here and one whose reservations are gone read the same.
    return NotFoundError(RESERVATION_CODE_UNKNOWN, "No reservations for this code")


DASHBOARD_NOT_FOUND = "dashboard.not_found"
DASHBOARD_CARD_NOT_FOUND = "dashboard.card_not_found"
DASHBOARD_CARD_LIMIT = "dashboard.card_limit"
DASHBOARD_FIELD_INVALID = "dashboard.field_invalid"
DASHBOARD_CARD_SHAPE = "dashboard.card_shape"
DASHBOARD_LAYOUT_STALE = "dashboard.layout_stale"
DASHBOARD_LIMIT = "dashboard.limit"
DASHBOARD_LAST_SHARED = "dashboard.last_shared"
DASHBOARD_ORDER_STALE = "dashboard.order_stale"
DASHBOARD_DEFINITION_INVALID = "dashboard.definition_invalid"
DASHBOARD_DEFINITION_STALE = "dashboard.definition_stale"


class DashboardDefinitionInvalid(InvalidInputError):
    """What in a dashboard definition does not hold, each with where it is in
    what was given (``("definition", "cards", 2, "query")``), all of them at once."""

    def __init__(self, problems: list[tuple[tuple[str | int, ...], str]]) -> None:
        super().__init__(
            DASHBOARD_DEFINITION_INVALID,
            "The dashboard definition does not hold",
            params={"problems": len(problems)},
        )
        self.problems = tuple(problems)


def dashboard_not_found() -> NotFoundError:
    # Another workspace's dashboard and another member's own read as none.
    return NotFoundError(DASHBOARD_NOT_FOUND, "Dashboard not found")


def dashboard_card_not_found() -> NotFoundError:
    # Another workspace's card answers like one that never existed.
    return NotFoundError(DASHBOARD_CARD_NOT_FOUND, "Dashboard card not found")


def dashboard_card_limit(most: int) -> InvalidInputError:
    return InvalidInputError(
        DASHBOARD_CARD_LIMIT,
        f"A dashboard holds at most {most} cards",
        params={"most": most},
    )


def dashboard_field_invalid() -> InvalidInputError:
    return InvalidInputError(
        DASHBOARD_FIELD_INVALID,
        "A card adds up, averages or ranks by price or a number field (class.field)",
    )


def dashboard_card_shape(message: str) -> InvalidInputError:
    return InvalidInputError(DASHBOARD_CARD_SHAPE, message)


def dashboard_limit(most: int) -> InvalidInputError:
    return InvalidInputError(
        DASHBOARD_LIMIT,
        f"At most {most} shared dashboards, and {most} of a member's own",
        params={"most": most},
    )


def dashboard_last_shared() -> InvalidInputError:
    return InvalidInputError(
        DASHBOARD_LAST_SHARED, "A workspace keeps one shared dashboard at least"
    )


def dashboard_order_stale() -> ConflictError:
    # The order sent names other dashboards than the shared ones, or the member's own.
    return ConflictError(
        DASHBOARD_ORDER_STALE,
        "The dashboards changed meanwhile: they are not the ones in this order",
    )


def dashboard_definition_stale() -> ConflictError:
    # Edit JSON's Save of a page that changed after the editor read it.
    return ConflictError(
        DASHBOARD_DEFINITION_STALE,
        "The dashboard changed meanwhile: it is not the one this was edited from",
    )


def dashboard_layout_stale() -> ConflictError:
    # The order sent names other cards than the dashboard has now.
    return ConflictError(
        DASHBOARD_LAYOUT_STALE,
        "The dashboard changed meanwhile: its cards are not the ones in this order",
    )


# Scan several, kept on the server (scan_session.py).
SCAN_ITEM_NOT_FOUND = "scan.item_not_found"
SCAN_ITEM_LIMIT = "scan.item_limit"


def scan_item_not_found() -> NotFoundError:
    return NotFoundError(SCAN_ITEM_NOT_FOUND, "This Thing is not in the scanned selection")


def scan_item_limit(most: int) -> ConflictError:
    return ConflictError(
        SCAN_ITEM_LIMIT,
        f"A scanned selection holds at most {most} Things",
        params={"most": most},
    )


LABEL_TEMPLATE_NOT_FOUND = "label_template.not_found"
LABEL_TEMPLATE_NAME_TAKEN = "label_template.name_taken"
LABEL_TEMPLATE_LIMIT = "label_template.limit"
LABEL_TEMPLATE_INVALID = "label_template.invalid"
LABEL_TEMPLATE_DEFAULT_INVALID = "label_template.default_invalid"


class LabelTemplateInvalid(InvalidInputError):
    """What in a label template's definition does not hold, each with where it
    is in what was given (``("definition", "items", 2, "x")``), all at once."""

    def __init__(self, problems: list[tuple[tuple[str | int, ...], str]]) -> None:
        super().__init__(
            LABEL_TEMPLATE_INVALID,
            "The label template does not hold",
            params={"problems": len(problems)},
        )
        self.problems = tuple(problems)


def label_template_not_found() -> NotFoundError:
    # Another workspace's template answers like one that never existed.
    return NotFoundError(LABEL_TEMPLATE_NOT_FOUND, "Label template not found")


def label_template_name_taken() -> ConflictError:
    return ConflictError(LABEL_TEMPLATE_NAME_TAKEN, "Another label template already has this name")


def label_template_limit(most: int) -> ConflictError:
    return ConflictError(
        LABEL_TEMPLATE_LIMIT,
        f"A workspace holds at most {most} label templates",
        params={"most": most},
    )


def label_template_default_invalid(message: str) -> InvalidInputError:
    return InvalidInputError(LABEL_TEMPLATE_DEFAULT_INVALID, message)


TAG_NOT_FOUND = "tag.not_found"
TAG_PARENT_NOT_FOUND = "tag.parent_not_found"
TAG_CYCLE = "tag.cycle"
TAG_TOO_DEEP = "tag.too_deep"
TAG_NAME_TAKEN = "tag.name_taken"
TAG_THINGS_CHANGED = "tag.things_changed"


def tag_not_found() -> NotFoundError:
    # Another workspace's tag answers like one that never existed.
    return NotFoundError(TAG_NOT_FOUND, "Tag not found")


def tag_parent_not_found() -> NotFoundError:
    return NotFoundError(TAG_PARENT_NOT_FOUND, "Parent tag not found")


def tag_cycle() -> ConflictError:
    return ConflictError(TAG_CYCLE, "A tag cannot go under itself or under a tag below it")


def tag_name_taken(name: str) -> ConflictError:
    return ConflictError(TAG_NAME_TAKEN, f"There is a tag “{name}” already", params={"name": name})


def tag_things_changed(things_count: int) -> ConflictError:
    return ConflictError(
        TAG_THINGS_CHANGED,
        f"{things_count} {'thing has' if things_count == 1 else 'things have'} the tag now, "
        "not as many as were counted: look again before deleting it",
        params={"things_count": things_count},
    )


def tag_too_deep(most: int) -> ConflictError:
    return ConflictError(
        TAG_TOO_DEEP,
        f"Tags go at most {most} levels deep",
        params={"most": most},
    )
