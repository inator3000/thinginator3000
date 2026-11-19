"""Text a client writes into a query string: a search, a tag to filter by.

A NUL, which PostgreSQL refuses even as a bound parameter, or a lone
surrogate half answers 422 ``text_unstorable``, as in a request body (the
kit's ``storable_text``). Nothing else is refused: a tab pasted into the
search box reads as a space, and a default search stored with one keeps
opening the Things page.

FastAPI applies a parameter type's own metadata only when ``Query()`` stands
in the same ``Annotated``; as the default (``q: QueryText = Query()``) it is
dropped without a word, so write ``q: Annotated[QueryText | None, Query()] = None``.
"""

from __future__ import annotations

from typing import Annotated

from inator_backend_kit import storable_text

QueryText = Annotated[str, storable_text()]

__all__ = ["QueryText"]
