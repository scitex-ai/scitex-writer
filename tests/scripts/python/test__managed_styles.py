#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: scripts/python/_managed_styles.py (+ its use by
# _expand_inputs.py, the flattener every compile runs)

r"""A stale project copy of a writer-managed style file never compiles.

``clew_presentation.tex`` is copied into a project when it is created, and a
pip upgrade does not refresh it. A copy vendored before the fix of
``\clewval`` inside ``\sclaim`` compiled without error and printed the wrong
number ("AUC rose from 0.74 to 0.74" for 0.68 -> 0.77). The flattener now
compiles the installed writer's copy instead and says which file is stale and
how to refresh it. Real files, the real flattener; no mocks.
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_ENGINE = _REPO / "scripts" / "python"
_WORKSPACE_DIRS = ("00_shared", "01_manuscript", "config")

#: What a stale copy carries: an old definition that prints a wrong value.
STALE_MACRO = "\\def\\clewStaleValueMacro{0.74}"


@pytest.fixture
def engine_path():
    """The engine's script directory importable, as when its scripts run."""
    sys.path.insert(0, str(_ENGINE))
    yield _ENGINE
    sys.path.remove(str(_ENGINE))


@pytest.fixture
def stale_project(tmp_path):
    """A project whose clew_presentation.tex is an outdated copy."""
    root = tmp_path / "project"
    root.mkdir()
    for name in _WORKSPACE_DIRS:
        shutil.copytree(_REPO / name, root / name, symlinks=True)
    styles = root / "00_shared" / "latex_styles"
    stale = styles / "clew_presentation.tex"
    stale.write_text(
        stale.read_text(encoding="utf-8") + "\n" + STALE_MACRO + "\n",
        encoding="utf-8",
    )
    yield root


def _flatten(project: Path) -> subprocess.CompletedProcess:
    """The flattener on the project's manuscript, as compile.sh runs it."""
    code = (
        "import sys; from pathlib import Path; "
        f"sys.path.insert(0, {str(_ENGINE)!r}); "
        "from _expand_inputs import expand_inputs; "
        "errors = []; "
        "print(expand_inputs(Path('01_manuscript/base.tex'), errors=errors)); "
        "sys.exit(1 if errors else 0)"
    )
    env = dict(os.environ)
    env["GIT_CEILING_DIRECTORIES"] = str(project.parent)
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=project,
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )


@pytest.fixture
def flattened(stale_project):
    proc = _flatten(stale_project)
    assert proc.returncode == 0, proc.stderr[-3000:]
    return proc


def test_a_stale_copy_is_not_compiled(flattened):
    # Arrange
    out = flattened.stdout
    # Act
    compiled_stale = STALE_MACRO in out
    # Assert
    assert not compiled_stale


def test_the_installed_copy_is_compiled_instead(flattened):
    # Arrange
    installed = (_REPO / "scripts" / "tex" / "clew_presentation.tex").read_text(
        encoding="utf-8"
    )
    # Act
    out = flattened.stdout
    # Assert
    assert installed.strip() in out


def test_the_stale_copy_is_reported_with_the_update_command(flattened):
    # Arrange
    err = flattened.stderr
    # Act
    reported = "clew_presentation.tex is an outdated copy" in err
    # Assert
    assert reported and "scitex-writer update-project --yes" in err, err


def test_a_current_copy_compiles_without_a_warning(tmp_path):
    # Arrange
    root = tmp_path / "project"
    root.mkdir()
    for name in _WORKSPACE_DIRS:
        shutil.copytree(_REPO / name, root / name, symlinks=True)
    # Act
    proc = _flatten(root)
    # Assert
    assert "outdated copy" not in proc.stderr, proc.stderr


def test_the_project_copy_is_not_edited(stale_project):
    # Arrange
    stale = stale_project / "00_shared" / "latex_styles" / "clew_presentation.tex"
    # Act
    _flatten(stale_project)
    # Assert
    assert STALE_MACRO in stale.read_text(encoding="utf-8")


def test_an_author_style_file_is_compiled_as_written(engine_path, tmp_path):
    # Arrange
    from _managed_styles import managed_content

    path = tmp_path / "latex_styles" / "formatting.tex"
    # Act
    content = managed_content(path, "% the author's own fonts\n")
    # Assert
    assert content == "% the author's own fonts\n"


def test_line_endings_alone_are_not_a_difference(engine_path, tmp_path):
    # Arrange
    from _engine_macros import engine_style_dir
    from _managed_styles import managed_content

    installed = (engine_style_dir() / "sclaim.tex").read_text(encoding="utf-8")
    crlf = installed.replace("\n", "\r\n")
    path = tmp_path / "latex_styles" / "sclaim.tex"
    # Act
    content = managed_content(path, crlf)
    # Assert
    assert content == crlf


def test_every_managed_file_ships_with_the_engine(engine_path):
    # Arrange
    from _engine_macros import engine_style_dir
    from _managed_styles import MANAGED_STYLES

    # Act
    missing = [f for f in MANAGED_STYLES if not (engine_style_dir() / f).is_file()]
    # Assert
    assert missing == []


# EOF
