#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/develop/test_package_files_ship.py

"""Every tracked file under ``src/scitex_writer`` ships in the wheel.

Hatch leaves out files that ``.gitignore`` matches, even when git tracks them.
The repository ignores data and image files everywhere (``**/*.csv``,
``**/*.png``), so the article example's ``indicators.csv`` and
``production.png`` were tracked but missing from the 2.53.0 wheel: the release
identity check stopped the publish ("whole wheel public source membership
differs"), and an installed package would have carried a broken example.
A package file that must ship needs a ``!`` exception in ``.gitignore``.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(
    shutil.which("git") is None or not (ROOT / ".git").exists(),
    reason="needs a git checkout",
)
def test_no_tracked_package_file_is_gitignored():
    # Arrange
    command = ["git", "-C", str(ROOT), "ls-files", "-ci", "--exclude-standard"]
    # Act
    ignored = subprocess.run(
        [*command, "--", "src/scitex_writer"],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    ).stdout.split()
    # Assert
    assert ignored == []


# EOF
