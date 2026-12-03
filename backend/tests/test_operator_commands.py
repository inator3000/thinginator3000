"""Every operator command the README or docs/ tell people to run in the
container is in the runtime image (docs/install/backup-and-restore.md, «Checking the
files against the database»).

The runtime stage copies only the scripts it lists, so a new one that is not
listed answers ``No module named scripts.<name>`` to the operator restoring a
backup, and nothing else runs it from the image. The Dockerfile and the
docs are outside the backend test image; the checkout's run checks them.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

PRODUCT_ROOT = Path(__file__).resolve().parents[2]
DOCKERFILE = PRODUCT_ROOT / "Dockerfile.dev"
README = PRODUCT_ROOT / "README.md"


def _operator_docs() -> list[Path]:
    """README and the docs an operator reads, in every section of the docs site;
    the pre-1.0 history is not instructions."""
    docs_dir = PRODUCT_ROOT / "docs"
    skipped = {"history", "node_modules"}
    docs = sorted(
        doc
        for doc in docs_dir.rglob("*.md")
        if not skipped.intersection(doc.relative_to(docs_dir).parts)
    )
    return [README, *docs]


def _runtime_stage(dockerfile: str) -> str:
    start = re.search(r"^FROM .* AS runtime$", dockerfile, re.MULTILINE)
    assert start, "Dockerfile.dev has no runtime stage"
    rest = dockerfile[start.end() :]
    following = re.search(r"^FROM ", rest, re.MULTILINE)
    return rest[: following.start()] if following else rest


@pytest.mark.skipif(not DOCKERFILE.exists(), reason="outside the checkout (backend test image)")
def test_every_documented_container_command_ships_in_the_runtime_image() -> None:
    commands = {
        match.group(1)
        for doc in _operator_docs()
        for line in doc.read_text().splitlines()
        if line.startswith("docker compose ")
        for match in re.finditer(r"-m scripts\.(\w+)", line)
    }
    assert "files_reconcile" in commands
    shipped = set(re.findall(r"backend/scripts/(\w+)\.py", _runtime_stage(DOCKERFILE.read_text())))
    assert commands <= shipped, f"not copied into the runtime image: {sorted(commands - shipped)}"
