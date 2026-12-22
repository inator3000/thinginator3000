"""Publishing a release (.github/workflows/release.yml) moves ``latest`` to the
newest ``vX.Y.Z`` tag, whatever other tags start with a v. The workflow's own
step runs here on a scratch repository.

The suite inside the backend image has no repository root, so there the
module is skipped.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

WORKFLOW = Path(__file__).resolve().parents[2] / ".github" / "workflows" / "release.yml"

pytestmark = pytest.mark.skipif(
    not WORKFLOW.is_file() or shutil.which("git") is None,
    reason="no repository root (the backend image)",
)


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "app"
    (root / "backend").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "main")
    for version in ("1.9.0", "1.10.0-rc.1", "1.10.0"):
        (root / "backend" / "pyproject.toml").write_text(f'[project]\nversion = "{version}"\n')
        _git(root, "add", "-A")
        _git(root, "commit", "-q", "-m", version)
        _git(root, "tag", f"v{version}")
    for other in ("vfoo", "v2-notes", "v2", "v99", "v1.11", "v3.0.0-rc.1"):
        _git(root, "tag", other)
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return root


def _git(root: Path, *args: str) -> None:
    identity = {
        f"GIT_{who}_{what}": "test@example.com"
        for who in ("AUTHOR", "COMMITTER")
        for what in ("NAME", "EMAIL")
    }
    subprocess.run(["git", *args], cwd=root, check=True, env={**os.environ, **identity})


def _script() -> str:
    """What the workflow's ``release`` step runs."""

    found = re.search(
        r"^ +id: release\n.*?^( +)run: \|\n((?:\1  [^\n]*\n|\n)+)",
        WORKFLOW.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    )
    assert found, "release.yml has no step with the id release"
    return textwrap.dedent(found[2])


@pytest.mark.parametrize(
    ("tag", "latest"), [("v1.10.0", "true"), ("v1.9.0", "false"), ("v1.10.0-rc.1", "false")]
)
def test_latest_moves_only_for_the_newest_final_version(
    repository: Path, tmp_path: Path, tag: str, latest: str
) -> None:
    script = _script()
    _git(repository, "checkout", "-q", tag)
    output = tmp_path / "output"
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=repository,
        env={
            **os.environ,
            "IMAGE": "image",
            "RELEASE_REF": f"refs/tags/{tag}",
            "GITHUB_OUTPUT": str(output),
        },
        check=False,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    lines = output.read_text().splitlines()
    assert f"latest={latest}" in lines
    assert ("image:latest" in lines) is (latest == "true")
