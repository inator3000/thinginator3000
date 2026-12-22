"""The access log without what opens things.

A public list's link and an invite's are secrets in the address itself: who
reads the log could open the list or join the workspace. The log keeps the
route and drops the secret (``/l/***``); the kit's filter drops every query
string (a sign-on's code, a search).
"""

from __future__ import annotations

import logging
import re

from inator_backend_kit.access_log import (
    UVICORN_ACCESS_LOGGER,
    install_query_string_free_access_log,
)

# The part of a path after one of these is a secret, up to the next ``/``.
# ``/api/invites/settings`` and ``/api/invites/by-id/…`` name none.
_SECRET = re.compile(
    r"^(/l/|/join/|/api/public/lists/|/api/workspace-invites/"
    r"|/api/invites/(?!settings$|by-id/))[^/?]+"
)
# uvicorn logs (client, method, path, HTTP version, status).
_PATH = 2


class SecretFreeAccessLog(logging.Filter):
    """Masks the secret of an access record's path."""

    def filter(self, record: logging.LogRecord) -> bool:
        arguments = record.args
        if isinstance(arguments, tuple) and len(arguments) > _PATH:
            path = arguments[_PATH]
            if isinstance(path, str):
                masked = _SECRET.sub(r"\1***", path)
                record.args = (*arguments[:_PATH], masked, *arguments[_PATH + 1 :])
        return True


def install() -> None:
    """Once, where uvicorn loads the app."""

    install_query_string_free_access_log()
    logging.getLogger(UVICORN_ACCESS_LOGGER).addFilter(SecretFreeAccessLog())


__all__ = ["SecretFreeAccessLog", "install"]
