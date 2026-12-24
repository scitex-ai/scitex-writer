#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/stamp_version.py (+ write_version_stamp)

"""Every compile path refreshes the version stamp through ONE function.

``make compile`` runs the shell engine (``compile_*.sh``), which never rewrote
``00_shared/scitex_writer_version.tex``: only the Python/CLI/MCP path did. A
PDF built by one release therefore kept the version of whatever last ran
``update-project``. Real files, no mocks.
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._mcp.handlers._version_truth import (
    VERSION_STAMP_FILE,
    stamp_version,
)

_REPO = Path(__file__).resolve().parents[3]
_SCRIPT = _REPO / "scripts" / "python" / "stamp_version.py"
_STALE = "\\def\\scitexwriterversion{0.0.1}\n"


def _workspace(tmp_path: Path) -> Path:
    workspace = tmp_path / "ws"
    (workspace / "00_shared").mkdir(parents=True)
    (workspace / VERSION_STAMP_FILE).write_text(_STALE, encoding="utf-8")
    return workspace


def test_script_replaces_a_stale_stamp_with_the_running_version(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path)
    # Act
    subprocess.run(
        [sys.executable, str(_SCRIPT), str(workspace)], check=True, capture_output=True
    )
    # Assert
    assert stamp_version() in (workspace / VERSION_STAMP_FILE).read_text()


def test_script_no_longer_names_the_stale_version(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path)
    # Act
    subprocess.run(
        [sys.executable, str(_SCRIPT), str(workspace)], check=True, capture_output=True
    )
    # Assert
    assert "0.0.1" not in (workspace / VERSION_STAMP_FILE).read_text()


def test_script_writes_what_the_python_compile_path_writes(tmp_path):
    # Arrange: the MCP/CLI/Python path (_compile._inject_version_stamp)
    from scitex_writer._mcp.handlers._compile import _inject_version_stamp

    by_script, by_python = _workspace(tmp_path / "a"), _workspace(tmp_path / "b")
    subprocess.run(
        [sys.executable, str(_SCRIPT), str(by_script)], check=True, capture_output=True
    )
    # Act
    _inject_version_stamp(by_python)
    # Assert
    assert (by_script / VERSION_STAMP_FILE).read_text() == (
        by_python / VERSION_STAMP_FILE
    ).read_text()


@pytest.mark.parametrize(
    "script",
    ["compile_manuscript.sh", "compile_supplementary.sh", "compile_revision.sh"],
)
def test_shell_engine_stamps_before_any_latex_runs(script):
    # Arrange: the stamp must be written before the compiled .tex is built
    text = (_REPO / "scripts" / "shell" / script).read_text(encoding="utf-8")
    # Act
    stamp = text.find("scripts/python/stamp_version.py")
    structure = text.find("compilation_structure_tex_to_compiled_tex.sh")
    # Assert
    assert 0 <= stamp < structure


# EOF
