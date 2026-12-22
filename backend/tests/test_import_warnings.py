"""What an import could not take is told, up to a number of lines: a broken
export of thousands of Things does not grow its result without end."""

from __future__ import annotations

from app.application.imports.run_state import MAX_RUN_WARNINGS, RunProgress


def test_an_import_keeps_a_limited_number_of_warnings() -> None:
    progress = RunProgress(
        session_factory=None, job_id=None, lease=None, result={}, done=0, total=0
    )
    for number in range(MAX_RUN_WARNINGS + 5):
        progress.warn("file_skipped", f"file {number}")
    kept = progress.result["warnings"]
    assert len(kept) == MAX_RUN_WARNINGS
    assert kept[0]["message"] == "file 0", "the first ones: they say what is wrong"
