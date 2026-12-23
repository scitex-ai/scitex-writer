#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_shell_compile_asset_failure.py

"""A compile that stops while preparing figures or tables says why.

The scripts run under ``set -e``, so a failing figure or table job ended before
it wrote its exit code. The script then died reading that missing file and the
user saw only "failed without a recognisable LaTeX error". Here the project has
no ``config/`` folder, which makes both jobs fail before any LaTeX runs.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[2]


def _tex_available() -> bool:
    """The engine checks for its LaTeX tools before it prepares any figure."""
    if shutil.which("pdflatex"):
        return True
    sif = os.environ.get("STXW_TEXLIVE_APPTAINER_SIF") or str(
        Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"
    )
    return Path(sif).is_file() and shutil.which("apptainer") is not None


pytestmark = [
    pytest.mark.skipif(not _tex_available(), reason="no TeX (pdflatex or SIF)"),
    pytest.mark.skipif(shutil.which("yq") is None, reason="the engine needs yq"),
]


@pytest.fixture
def failed_compile(tmp_path):
    """Run the shell engine on a project without its ``config/`` folder."""
    project = tmp_path / "proj"
    for name in ("00_shared", "01_manuscript"):
        shutil.copytree(_REPO / name, project / name, symlinks=True)
    env = dict(os.environ)
    env["GIT_CEILING_DIRECTORIES"] = str(tmp_path)
    env["SCITEX_WRITER_PROJECT_ROOT"] = str(project)
    env["SCITEX_WRITER_ENGINE_ROOT"] = str(_REPO)
    env["SCITEX_WRITER_PYTHON"] = sys.executable
    env["SCITEX_WRITER_CLAIMS_STORE"] = "unavailable"
    env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}"
    yield subprocess.run(
        ["bash", str(_REPO / "compile.sh"), "manuscript"],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=600,
    )


def test_compile_names_the_jobs_that_failed(failed_compile):
    # Arrange
    output = failed_compile.stdout + failed_compile.stderr
    # Act
    named = "Asset processing failed (fig=1, tbl=1, wrd=0)" in output
    # Assert
    assert named, output[-3000:]


def test_compile_prints_the_reason_of_the_failed_job(failed_compile):
    # Arrange
    output = failed_compile.stdout + failed_compile.stderr
    # Act
    explained = "Config not found" in output
    # Assert
    assert explained, output[-3000:]


# EOF
