"""An option the engine does not know is an error, never a finished compile."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PARTS = (
    "config",
    "00_shared",
    "01_manuscript",
    "02_supplementary",
    "03_revision",
)


@pytest.mark.skipif(
    shutil.which("yq") is None, reason="the engine reads its configuration with yq"
)
@pytest.mark.parametrize("kind", ["manuscript", "supplementary", "revision"])
def test_unknown_option_ends_with_an_error(tmp_path, kind):
    # Arrange
    for part in PARTS:
        shutil.copytree(ROOT / part, tmp_path / part, symlinks=True)
    environment = {
        name: value
        for name, value in os.environ.items()
        if not name.startswith(("SCITEX_WRITER_", "PROJECT_ROOT"))
    }
    environment["SCITEX_WRITER_PROJECT_ROOT"] = str(tmp_path)
    # Act
    done = subprocess.run(
        ["bash", str(ROOT / f"scripts/shell/compile_{kind}.sh"), "--no-such-option"],
        cwd=tmp_path,
        env=environment,
        capture_output=True,
        text=True,
        timeout=60,
    )
    # Assert
    said = done.stdout + done.stderr  # the engine writes both into its log
    assert (done.returncode, "Unknown option: --no-such-option" in said) == (2, True)
