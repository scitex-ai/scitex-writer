#!/usr/bin/env python3
"""The compiled .tex names the engine that ran, not a file beside the scripts.

scitex-writer#564: the header repeated the version of whatever pyproject.toml
lay next to the scripts. Real files and a real interpreter, no mocks.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "python"
sys.path.insert(0, str(SCRIPTS))

from _engine_version import engine_version  # noqa: E402

from scitex_writer._mcp.handlers._version_truth import stamp_version  # noqa: E402


@pytest.fixture
def old_workspace(tmp_path):
    """A workspace with its own scripts and the template's old version files."""
    scripts = tmp_path / "scripts" / "python"
    scripts.mkdir(parents=True)
    for name in ("_engine_version.py", "_tex_signature.py"):
        shutil.copy(SCRIPTS / name, scripts / name)
    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "scitex-writer"\nversion = "2.24.0"\n'
    )
    (tmp_path / "VERSION").write_text("2.24.0\n")
    return tmp_path


def _header(workspace, *flags):
    code = (
        f"import sys; sys.path.insert(0, {str(workspace / 'scripts/python')!r}); "
        "from _tex_signature import generate_signature; print(generate_signature())"
    )
    run = subprocess.run(
        [sys.executable, *flags, "-c", code],
        cwd=workspace,
        capture_output=True,
        text=True,
        check=True,
    )
    return run.stdout


def test_header_names_the_version_of_the_pdf_stamp(old_workspace):
    # Arrange
    expected = f"% SciTeX Writer {stamp_version()} (https://scitex.ai)"
    # Act
    header = _header(old_workspace)
    # Assert
    assert expected in header


def test_header_says_unknown_without_an_installed_writer(old_workspace):
    # Arrange
    no_packages = ("-I", "-S")
    # Act
    header = _header(old_workspace, *no_packages)
    # Assert
    assert "% SciTeX Writer unknown (https://scitex.ai)" in header


def test_engine_version_is_the_version_of_the_pdf_stamp():
    # Arrange
    expected = stamp_version()
    # Act
    version = engine_version()
    # Assert
    assert version == expected


# EOF
