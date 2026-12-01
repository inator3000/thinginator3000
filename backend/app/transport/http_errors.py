"""Explicit HTTP catalog for Thinginator application failures."""

from __future__ import annotations

from inator_backend_kit.disk_space import INSUFFICIENT_STORAGE
from inator_backend_kit.errors import ErrorKind
from inator_backend_kit.http_error_responses import application_error_responses
from inator_backend_kit.http_errors import ApplicationErrorHttpSpec, application_error_http_spec

from app.application import errors


def _unprocessable() -> ApplicationErrorHttpSpec:
    # A well-formed request naming something that does not fit (a slot of a
    # class the parent lacks): 422, like the other validation failures.
    return application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=422)


def _retry_after(error) -> dict[str, str]:
    return {"Retry-After": str(error.params["retry_after_seconds"])}


def _definition_problems(error) -> list[dict]:
    # Each problem as FastAPI words a body that does not validate, so a
    # definition's searches and fields reach the client as its structure does.
    problems = getattr(error, "problems", None)
    if problems is None:
        return [{"type": "value_error", "loc": ["body"], "msg": error.message}]
    return [{"type": "value_error", "loc": ["body", *loc], "msg": msg} for loc, msg in problems]


def _busy() -> ApplicationErrorHttpSpec:
    # Waiting for a slot the process has one (or a few) of gave up: 503 with
    # the seconds to wait before trying again.
    return application_error_http_spec(ErrorKind.UNAVAILABLE, headers_renderer=_retry_after)


# The application's own failure codes and the HTTP answer of each.
APPLICATION_ERROR_CATALOG: dict[str, ApplicationErrorHttpSpec] = {
    errors.THING_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.PARENT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.EVENT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.MOVE_CYCLE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MOVE_QUANTITY: application_error_http_spec(ErrorKind.CONFLICT),
    errors.HAS_CHILDREN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.SUBTREE_CHANGED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_COUNT_CHANGED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_TOO_MANY: application_error_http_spec(ErrorKind.INVALID_INPUT),
    errors.BULK_LEFT_OUT_INSIDE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_EDIT_NAME_INVALID: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_EDIT_TAGS_TOO_MANY: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_EDIT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.BULK_EDIT_UNDONE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BULK_EDIT_CHANGED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.FILTER_CONFLICT: application_error_http_spec(ErrorKind.INVALID_INPUT),
    errors.SORT_CONFLICT: application_error_http_spec(ErrorKind.INVALID_INPUT),
    errors.QUERY_INVALID: _unprocessable(),
    errors.SORT_FIELD_INVALID: _unprocessable(),
    errors.FIELDS_INVALID: _unprocessable(),
    errors.CHILDREN_TOO_MANY: _unprocessable(),
    errors.COLUMNS_INVALID: _unprocessable(),
    errors.LIST_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.LIST_NOT_SHARED: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.LIST_SHARE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.LIST_NAME_TAKEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_NOT_STATIC: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_STATIC_FILTERS: _unprocessable(),
    errors.LIST_MANUAL_SORT: _unprocessable(),
    errors.LIST_ITEM_EXISTS: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_ITEM_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.LIST_ITEM_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.SCAN_ITEM_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.SCAN_ITEM_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_ORDER_STALE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LIST_RESERVATIONS_STATIC: _unprocessable(),
    errors.RESERVATION_FULL: application_error_http_spec(ErrorKind.CONFLICT),
    errors.RESERVATION_NOT_RESERVABLE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.RESERVATION_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.RESERVATION_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.RESERVATION_CODE_UNKNOWN: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.RESERVATION_CODES_LOCKED: application_error_http_spec(
        ErrorKind.UNAVAILABLE, status_code=429, headers_renderer=_retry_after
    ),
    errors.DASHBOARD_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.DASHBOARD_CARD_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.DASHBOARD_CARD_LIMIT: _unprocessable(),
    errors.DASHBOARD_FIELD_INVALID: _unprocessable(),
    errors.DASHBOARD_CARD_SHAPE: _unprocessable(),
    errors.DASHBOARD_LAYOUT_STALE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.DASHBOARD_LIMIT: _unprocessable(),
    errors.DASHBOARD_LAST_SHARED: _unprocessable(),
    errors.DASHBOARD_ORDER_STALE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.DASHBOARD_DEFINITION_STALE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.DASHBOARD_DEFINITION_INVALID: application_error_http_spec(
        ErrorKind.INVALID_INPUT, status_code=422, detail_renderer=_definition_problems
    ),
    errors.TAG_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.TAG_PARENT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.TAG_CYCLE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.TAG_TOO_DEEP: application_error_http_spec(ErrorKind.CONFLICT),
    errors.TAG_NAME_TAKEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.TAG_THINGS_CHANGED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LABEL_TEMPLATE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.LABEL_TEMPLATE_NAME_TAKEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LABEL_TEMPLATE_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.LABEL_TEMPLATE_INVALID: application_error_http_spec(
        ErrorKind.INVALID_INPUT, status_code=422, detail_renderer=_definition_problems
    ),
    errors.LABEL_TEMPLATE_DEFAULT_INVALID: _unprocessable(),
    errors.ASSET_ID_TAKEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.ASSET_IDS_MOVED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.CLASS_NAME_TAKEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_NAME_RESERVED: _unprocessable(),
    errors.CLASS_NAME_TEMPLATE_UNKNOWN: _unprocessable(),
    errors.CLASS_FIELD_UNKNOWN: _unprocessable(),
    errors.CLASS_FIELD_TYPE_IN_USE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_OPTION_IN_USE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_IN_USE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_USE_CHANGED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_STALE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.ACCEPTS_CLASS_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.CLASS_NOT_APPLIED: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.ARCHIVED_VALUE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.CLASS_PARENT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.CLASS_PARENT_LOOP: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_PARENT_TOO_DEEP: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_FIELD_INHERITED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_INHERITED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_PARENT_CHANGE_UNCONFIRMED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.ARCHIVED_VALUE_NO_FIELD: application_error_http_spec(ErrorKind.CONFLICT),
    errors.BUILTIN_NOT_SHOWN: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.BUILTIN_FIELD_LOCKED: _unprocessable(),
    errors.BUILTIN_FIELD_NAME_TAKEN: _unprocessable(),
    errors.BUILTIN_ORDER_INVALID: _unprocessable(),
    errors.FIELD_DEFAULT_INVALID: _unprocessable(),
    errors.FIELD_SOURCE_INVALID: _unprocessable(),
    errors.CLASS_FILE_OUTSIDE: _unprocessable(),
    errors.CLASS_FILE_REFERENCE: _unprocessable(),
    errors.CLASS_IMPORT_UNRESOLVED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.CLASS_EXPORT_TOO_MANY: _unprocessable(),
    errors.DEFAULT_CLASS_NOT_FOUND: _unprocessable(),
    errors.FIELD_NOT_APPLICABLE: _unprocessable(),
    errors.INVALID_NUMBER: _unprocessable(),
    errors.INVALID_URL: _unprocessable(),
    errors.INVALID_FIELD_VALUE: _unprocessable(),
    errors.SLOT_NOT_IN_CLASS: _unprocessable(),
    errors.SLOT_FULL: application_error_http_spec(ErrorKind.CONFLICT),
    errors.SLOT_MAX_BELOW_COUNT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MAINTENANCE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.MAINTENANCE_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.PURCHASE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.PURCHASE_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.PURCHASE_STOCK_FULL: application_error_http_spec(ErrorKind.CONFLICT),
    errors.PURCHASE_RECEIPT_NOT_FOUND: application_error_http_spec(ErrorKind.INVALID_INPUT),
    errors.MAINTENANCE_NOT_OPEN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MAINTENANCE_NOT_REPEATING: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MAINTENANCE_SERIES_OPEN_EXISTS: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MAINTENANCE_SERIES_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.MAINTENANCE_SERIES_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.MAINTENANCE_RULE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.MAINTENANCE_RULE_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.FILE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.FILE_MISSING: application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=422),
    errors.FILE_TOO_LARGE: application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=413),
    errors.FILE_UNSUPPORTED: application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=422),
    errors.FILE_LIMIT: application_error_http_spec(ErrorKind.CONFLICT),
    errors.FILE_UPLOADS_BUSY: _busy(),
    errors.PHOTO_ORDER_MISMATCH: application_error_http_spec(
        ErrorKind.INVALID_INPUT, status_code=422
    ),
    errors.IMPORT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.IMPORT_IN_PROGRESS: application_error_http_spec(ErrorKind.CONFLICT),
    errors.IMPORT_NOT_STARTABLE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.IMPORT_RUN_SETTINGS_FIXED: application_error_http_spec(ErrorKind.CONFLICT),
    errors.IMPORT_TOO_LARGE: application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=413),
    errors.IMPORT_INVALID_ARCHIVE: _unprocessable(),
    errors.IMPORT_UNSUPPORTED_VERSION: _unprocessable(),
    errors.IMPORT_ARCHIVE_TOO_LARGE: application_error_http_spec(
        ErrorKind.INVALID_INPUT, status_code=413
    ),
    errors.IMPORT_EXPORT_TOO_COMPLEX: application_error_http_spec(
        ErrorKind.INVALID_INPUT, status_code=413
    ),
    errors.IMPORT_BUSY: _busy(),
    errors.EXPORT_TOO_LARGE: application_error_http_spec(ErrorKind.INVALID_INPUT, status_code=413),
    errors.EXPORT_BUSY: _busy(),
    errors.WORKSPACE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.WORKSPACE_OWNER_REQUIRED: application_error_http_spec(ErrorKind.FORBIDDEN),
    errors.WORKSPACE_EDITOR_REQUIRED: application_error_http_spec(ErrorKind.FORBIDDEN),
    errors.WORKSPACE_PERSONAL: application_error_http_spec(ErrorKind.CONFLICT),
    errors.WORKSPACE_LAST_OWNER: application_error_http_spec(ErrorKind.CONFLICT),
    errors.WORKSPACE_CONFIRM_MISMATCH: _unprocessable(),
    errors.WORKSPACE_IMPORT_RUNNING: application_error_http_spec(ErrorKind.CONFLICT),
    errors.WORKSPACE_MEMBER_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.WORKSPACE_INVITE_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.WORKSPACE_ALREADY_MEMBER: application_error_http_spec(ErrorKind.CONFLICT),
    # The kit's DiskSpaceGuard raises it while the file store is below its reserve.
    INSUFFICIENT_STORAGE: application_error_http_spec(ErrorKind.INSUFFICIENT_STORAGE),
}


def error_responses(*codes: str) -> dict:
    """The OpenAPI ``responses`` of a route that can fail with ``codes``."""

    return application_error_responses(APPLICATION_ERROR_CATALOG, *codes)


__all__ = ["APPLICATION_ERROR_CATALOG", "error_responses"]
