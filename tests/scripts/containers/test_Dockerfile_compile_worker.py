#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/containers/Dockerfile.compile-worker

"""The compile-worker image holds every file its worker loads.

``_rest/_pool.py`` runs as a FILE in the image (no package on its path) and
loads ``../_compile/_confine.py`` from beside it. An image that copied only
``_pool.py`` started workers that exited at import with
``FileNotFoundError: /opt/_compile/_confine.py``.

This test rebuilds the image's file layout from the Dockerfile's own ``COPY``
lines in a temp dir and starts the worker the way the ``ENTRYPOINT`` does,
with a real interpreter. No Docker or TeX is needed.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
DOCKERFILE = REPO_ROOT / "scripts" / "containers" / "Dockerfile.compile-worker"


def _copies(text: str) -> list[tuple[str, str]]:
    return re.findall(r"^COPY\s+(\S+)\s+(\S+)\s*$", text, flags=re.MULTILINE)


def _entrypoint(text: str) -> list[str]:
    line = re.search(r"^ENTRYPOINT\s+(\[.*\])\s*$", text, flags=re.MULTILINE)
    return json.loads(line.group(1))


def _image_layout(root: Path, text: str) -> None:
    for src, dst in _copies(text):
        target = root / dst.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO_ROOT / src, target)


def test_the_image_copies_the_confined_runner_beside_the_worker():
    # Arrange
    text = DOCKERFILE.read_text(encoding="utf-8")
    # Act
    sources = {src for src, _ in _copies(text)}
    # Assert
    assert {
        "src/scitex_writer/_rest/_pool.py",
        "src/scitex_writer/_compile/_confine.py",
    } <= sources


def test_the_entrypoint_starts_the_worker_from_the_image_layout(tmp_path):
    # Arrange
    text = DOCKERFILE.read_text(encoding="utf-8")
    _image_layout(tmp_path, text)
    argv = _entrypoint(text)
    worker = tmp_path / argv[-1].lstrip("/")
    command = [sys.executable, *argv[1:-1], str(worker), "--help"]
    # Act
    done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    # Assert
    assert (done.returncode, "--spool" in done.stdout) == (0, True), done.stderr


# EOF
