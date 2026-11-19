"""Text a client writes into a query string: a search, a tag to filter by.

It is held to the character policy of request bodies (the kit's
``storable_text``, one line): a NUL, which PostgreSQL refuses even as a bound
parameter, a lone surrogate half, a line break or another control character
answers 422 ``text_unstorable`` / ``text_not_single_line``, as in a saved
list's search.

FastAPI applies a parameter type's own metadata only when ``Query()`` stands
in the same ``Annotated``; as the default (``q: QueryText = Query()``) it is
dropped without a word, so write ``q: Annotated[QueryText | None, Query()] = None``.
"""

from __future__ import annotations

from typing import Annotated

from inator_backend_kit import storable_text

QueryText = Annotated[str, storable_text(single_line=True)]

__all__ = ["QueryText"]
