"""A setting the app cannot use stops the start, and the error names it
(``docs/install/configuration.md``); a yes/no one reads the usual words."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest

_READ = "from app import config; print(config.THING_STARTER_CLASSES, config.THING_PHOTOS_MAX)"


def _start(**settings: str) -> subprocess.CompletedProcess[str]:
    """The settings read in a process of their own, as a start reads them."""

    environment = {
        name: value for name, value in os.environ.items() if not name.startswith("THING_")
    }
    return subprocess.run(
        [sys.executable, "-c", _READ],
        env=environment | settings,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("THING_STARTER_CLASSES", "maybe"),
        ("THING_PHOTOS_MAX", "-5"),
        ("THING_DOCUMENTS_MAX", "many"),
        ("THING_FILE_MAX_BYTES", "25MB"),
        ("THING_FILE_MAX_BYTES", "0"),
        ("THING_IMPORT_MAX_THINGS", "-1"),
        ("THING_EXPORT_RATE_PER_MINUTE", "0"),
        ("THING_PUBLIC_RESERVE_FAILED_CODES_PER_LIST_PER_MINUTE", "0"),
        ("THING_DEMO_RESET_MINUTES", "hourly"),
    ],
)
def test_a_value_the_app_cannot_use_stops_the_start_and_is_named(name: str, value: str) -> None:
    started = _start(**{name: value})
    assert started.returncode != 0
    assert name in started.stderr.splitlines()[-1]


@pytest.mark.parametrize(
    ("value", "on"), [("0", False), ("false", False), ("off", False), ("1", True), ("true", True)]
)
def test_starter_classes_are_turned_off_in_the_usual_words(value: str, on: bool) -> None:
    started = _start(THING_STARTER_CLASSES=value)
    assert started.stdout.split() == [str(on), "20"], started.stderr


def test_the_defaults_start() -> None:
    assert _start().stdout.split() == ["True", "20"]
