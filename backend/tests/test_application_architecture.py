"""Dependency direction of the application layer (docs: application-architecture
§ Dependency direction): it reaches storage, settings and HTTP only through
``app.ports`` and what the composition root injects."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from inator_backend_kit import (
    ImportBoundaryPolicy,
    assert_no_architecture_violations,
    find_import_boundary_violations,
)

BACKEND = Path(__file__).parents[1]


def test_application_imports_no_settings_infrastructure_or_http() -> None:
    policy = ImportBoundaryPolicy(
        package="app.application",
        forbidden_prefixes=(
            "fastapi",
            "starlette",
            "app.config",
            "app.infrastructure",
            "app.transport",
        ),
        allowed_application_prefixes=("app.application", "app.contracts", "app.ports"),
    )
    assert_no_architecture_violations(
        find_import_boundary_violations(BACKEND / "app" / "application", policy=policy)
    )


def test_every_application_module_imports_without_a_deployment_environment() -> None:
    script = (
        "import importlib, pkgutil, app.application as a\n"
        "for m in pkgutil.walk_packages(a.__path__, 'app.application.'):\n"
        "    importlib.import_module(m.name)\n"
    )
    environment = {"PATH": os.environ.get("PATH", ""), "PYTHON_DOTENV_DISABLED": "1"}
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
