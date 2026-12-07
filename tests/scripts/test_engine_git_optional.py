#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/test_engine_git_optional.py

"""The installed compile engine runs without git, and asks clew the right project.

1. ``create-project --git-strategy none`` makes a workspace outside any git
   repository. Every engine script opened with
   ``GIT_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"``; under
   ``set -e`` that assignment ends the script with git's exit status 128, so
   the compile stopped after "Engine Selection" with no message at all. A
   missing repository is now a valid state (the project directory stands in),
   and a lint keeps the pattern from coming back.
2. The compile names clew's project explicitly. A ``child``-strategy workspace
   (``<proj>/.scitex/writer``) is its own git repository, so clew started
   inside it resolved the workspace as the project and saw none of the claims
   registered at ``<proj>``. The engine now exports
   ``SCITEX_SESSION_PROJECT_ROOT`` (clew's documented explicit-root variable)
   resolved from ``<proj>``, and runs the ``clew`` CLI beside the installed
   writer's interpreter rather than the first one on PATH.

Everything runs against the INSTALLED engine (``engine_root()``).
"""

from __future__ import annotations

import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer.workspace_layout import engine_root

_REPO = Path(__file__).resolve().parents[2]

#: ``VAR=$(git ...)`` / ``VAR="$(git ...)"`` / ``local VAR=$(git ...)``.
_GIT_CAPTURE = re.compile(r"""\b[A-Za-z_][A-Za-z0-9_]*="?\$\(\s*git\b""")


def _engine_shell_files() -> list[Path]:
    root = engine_root()
    files = [root / "compile.sh", root / "config" / "load_config.sh"]
    for pattern in ("*.sh", "*.src"):
        files += sorted((root / "scripts").rglob(pattern))
    return [f for f in files if f.is_file()]


def _unguarded_git_captures() -> list[str]:
    found = []
    for path in _engine_shell_files():
        for n, line in enumerate(path.read_text(errors="replace").splitlines(), 1):
            code = line.split("#", 1)[0] if line.lstrip().startswith("#") else line
            if _GIT_CAPTURE.search(code) and "||" not in code:
                found.append(f"{path.relative_to(engine_root())}:{n}: {line.strip()}")
    return found


def test_engine_scripts_have_shell_files_to_lint():
    # Arrange
    # Act
    files = _engine_shell_files()
    # Assert
    assert len(files) > 20


def test_no_engine_script_captures_git_output_without_a_fallback():
    # Arrange
    # Act
    found = _unguarded_git_captures()
    # Assert
    assert found == [], (
        "Under `set -e` a failing `$(git ...)` ends the script with no message "
        "outside a git repository. Add `|| <fallback>` (or `|| true`):\n"
        + "\n".join(found)
    )


def _workspace(root: Path, *, own_git: bool) -> Path:
    """``<root>/.scitex/writer`` holding the template config (and maybe a .git)."""
    ws = root / ".scitex" / "writer"
    shutil.copytree(_REPO / "config", ws / "config")
    if own_git:
        subprocess.run(["git", "init", "-q", str(ws)], check=True, capture_output=True)
    return ws


def _source_load_config(ws: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    """Source the installed load_config.sh under ``set -e`` in ``ws``."""
    if shutil.which("yq") is None:
        pytest.skip("the engine needs yq on PATH to read its YAML config")
    script = (
        "set -e\n"
        f'source "{engine_root()}/config/load_config.sh" manuscript\n'
        'printf "GIT_ROOT=%s\\n" "$GIT_ROOT"\n'
        'printf "CLEW_ROOT=%s\\n" "${SCITEX_SESSION_PROJECT_ROOT:-}"\n'
        'printf "CLEW_BIN=%s\\n" "${SCITEX_WRITER_CLEW_BIN:-}"\n'
    )
    env = {
        k: v
        for k, v in os.environ.items()
        if k not in ("SCITEX_SESSION_PROJECT_ROOT", "SCITEX_WRITER_CLEW_BIN")
    }
    env.update(
        SCITEX_WRITER_PROJECT_ROOT=str(ws),
        SCITEX_WRITER_PYTHON=sys.executable,
        SCITEX_WRITER_LOG_DIR=str(tmp_path),
        # Never let the temp dir resolve into an enclosing repository.
        GIT_CEILING_DIRECTORIES=str(tmp_path),
    )
    return subprocess.run(
        ["bash", "-c", script], cwd=ws, env=env, capture_output=True, text=True
    )


def _value(proc: subprocess.CompletedProcess, key: str) -> str:
    for line in proc.stdout.splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1]
    return f"<{key} not printed; exit {proc.returncode}: {proc.stderr[-500:]}>"


def test_engine_config_loads_under_set_e_outside_git(tmp_path):
    # Arrange
    ws = _workspace(tmp_path / "proj", own_git=False)
    # Act
    proc = _source_load_config(ws, tmp_path)
    # Assert
    assert _value(proc, "GIT_ROOT") == str(ws)


def test_child_workspace_names_the_outer_project_to_clew(tmp_path):
    # Arrange
    ws = _workspace(tmp_path / "proj", own_git=True)
    # Act
    proc = _source_load_config(ws, tmp_path)
    # Assert
    assert _value(proc, "CLEW_ROOT") == str((tmp_path / "proj").resolve())


@pytest.fixture
def clew_beside_interpreter() -> Path:
    beside = Path(sys.executable).parent / "clew"
    if not beside.exists():
        pytest.skip("no clew CLI installed beside this interpreter")
    return beside


def test_engine_runs_the_clew_beside_the_installed_interpreter(
    tmp_path, clew_beside_interpreter
):
    # Arrange
    beside = clew_beside_interpreter
    ws = _workspace(tmp_path / "proj", own_git=True)
    # Act
    proc = _source_load_config(ws, tmp_path)
    # Assert
    assert _value(proc, "CLEW_BIN") == str(beside)


def _clew_project_root_module():
    path = engine_root() / "scripts" / "python" / "clew_project_root.py"
    spec = importlib.util.spec_from_file_location("clew_project_root", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_clew_search_starts_at_the_project_of_a_workspace():
    # Arrange
    module = _clew_project_root_module()
    # Act
    start = module.clew_start(Path("/p/.scitex/writer"))
    # Assert
    assert start == Path("/p")


def test_clew_search_starts_at_a_standalone_writer_project_itself():
    # Arrange
    module = _clew_project_root_module()
    # Act
    start = module.clew_start(Path("/p/paper"))
    # Assert
    assert start == Path("/p/paper")


# EOF
