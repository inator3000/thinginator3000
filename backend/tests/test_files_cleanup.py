"""After a failed commit, stored bytes go only when the transaction is known
not to have committed (``files.cleanup.remove_unless_committed``)."""

from __future__ import annotations

import pytest
from inator_backend_kit import file_storage

from app.application.files.cleanup import remove_unless_committed

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def quick_checks(monkeypatch) -> None:
    monkeypatch.setattr(file_storage, "COMMIT_CHECK_SECONDS", 0.3)
    monkeypatch.setattr(file_storage, "COMMIT_CHECK_INTERVAL_SECONDS", 0.01)


def answers(*values):
    asked = []

    async def check():
        asked.append(len(asked))
        value = values[min(len(asked) - 1, len(values) - 1)]
        if isinstance(value, Exception):
            raise value
        return value

    return check, asked


async def removal(check) -> list[str]:
    removed: list[str] = []
    await remove_unless_committed(check, lambda: removed.append("bytes"))
    return removed


async def test_removes_when_the_transaction_did_not_commit() -> None:
    check, _ = answers(False)
    assert await removal(check) == ["bytes"]


async def test_keeps_when_the_transaction_committed() -> None:
    check, _ = answers(True)
    assert await removal(check) == []


async def test_asks_again_while_the_commit_is_still_being_applied() -> None:
    check, asked = answers(None, None, False)
    assert await removal(check) == ["bytes"]
    assert len(asked) == 3


async def test_keeps_when_the_answer_stays_unknown() -> None:
    check, asked = answers(None)
    assert await removal(check) == []
    assert len(asked) > 1


async def test_keeps_when_the_check_fails() -> None:
    check, _ = answers(RuntimeError("the database went away"))
    assert await removal(check) == []
