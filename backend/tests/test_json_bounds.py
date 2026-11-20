"""The longest JSON a request model accepts, as a body cap is sized from it."""

from __future__ import annotations

import json
from typing import Annotated, Literal
from uuid import UUID

import pytest
from inator_backend_kit import StrictRequestModel
from pydantic import BaseModel, Field

from app.contracts.json_bounds import max_json_length


class Tile(StrictRequestModel):
    label: Annotated[str, Field(max_length=4)]
    tone: Literal["brand", "ok"] | None = None


class Card(StrictRequestModel):
    id: UUID | None = None
    top: Annotated[int, Field(ge=-50, le=1000)]
    hidden: bool = False
    tiles: Annotated[list[Tile], Field(max_length=3)]


def test_the_longest_json_is_the_model_at_every_limit() -> None:
    longest = Card(
        id=UUID(int=0),
        top=1000,
        hidden=False,
        tiles=[Tile(label="abcd", tone="brand")] * 3,
    )
    written = json.dumps(longest.model_dump(mode="json"), separators=(",", ":"))

    assert max_json_length(Card) == len(written)
    # Nothing the model takes is longer.
    shorter = Card(top=-50, tiles=[Tile(label="a")])
    assert len(json.dumps(shorter.model_dump(mode="json"), separators=(",", ":"))) < len(written)


class Loose(BaseModel):
    name: Annotated[str, Field(max_length=4)]


class Unbounded(StrictRequestModel):
    names: list[Annotated[str, Field(max_length=4)]]


class Endless(StrictRequestModel):
    name: str


@pytest.mark.parametrize("model", [Loose, Unbounded, Endless])
def test_a_model_without_a_bound_has_no_longest_json(model) -> None:
    with pytest.raises(ValueError):
        max_json_length(model)
