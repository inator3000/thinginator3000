"""Explicit HTTP catalog for Thinginator application failures."""

from __future__ import annotations

from inator_backend_kit.errors import ErrorKind
from inator_backend_kit.http_errors import ApplicationErrorHttpSpec, application_error_http_spec

from app.application import errors

# The application's own failure codes and the HTTP answer of each.
APPLICATION_ERROR_CATALOG: dict[str, ApplicationErrorHttpSpec] = {
    errors.THING_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.PARENT_NOT_FOUND: application_error_http_spec(ErrorKind.NOT_FOUND),
    errors.MOVE_CYCLE: application_error_http_spec(ErrorKind.CONFLICT),
    errors.HAS_CHILDREN: application_error_http_spec(ErrorKind.CONFLICT),
    errors.FILTER_CONFLICT: application_error_http_spec(ErrorKind.INVALID_INPUT),
}


__all__ = ["APPLICATION_ERROR_CATALOG"]
