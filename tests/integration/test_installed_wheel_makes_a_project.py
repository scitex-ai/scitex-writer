#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_installed_wheel_makes_a_project.py

"""The built wheel, installed, makes a whole project and asks nobody for it.

The suite runs on a checkout, where the template is at the repository root
anyway. Only the installed wheel shows whether the build put it in, and whether
the links and the right to run survive an installer.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._project import _template

pytest.importorskip("build", reason="the dev extra brings the builder")

ROOT = Path(__file__).resolve().parents[2]
MAKE = """
import sys
from pathlib import Path
import scitex_writer
from scitex_writer import Writer
assert Path(scitex_writer.__file__).is_relative_to(sys.argv[1]), scitex_writer.__file__
Writer(sys.argv[2], git_strategy="none")
"""


def _run(*command, **options) -> None:
    done = subprocess.run(
        [sys.executable, *map(str, command)], capture_output=True, text=True, **options
    )
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]


def _install(wheel: Path, site: Path) -> None:
    """The wheel alone, into *site*; by uv where this Python has no pip."""
    options = ("install", "--no-deps", "--no-index", "--target", site, wheel)
    if importlib.util.find_spec("pip"):
        return _run("-m", "pip", *options)
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs pip or uv")
    command = [uv, "pip", options[0], "--python", sys.executable, *options[1:]]
    done = subprocess.run([*map(str, command)], capture_output=True, text=True)
    assert done.returncode == 0, (done.stdout + done.stderr)[-3000:]


@pytest.fixture(scope="module")
def project(tmp_path_factory) -> Path:
    """A project made by the wheel: sdist, wheel, install, no network."""
    work = tmp_path_factory.mktemp("wheel")
    _run("-m", "build", "--outdir", work / "dist", ROOT)
    (wheel,) = (work / "dist").glob("*.whl")
    site = work / "site"
    _install(wheel, site)
    # The wheel first; what it needs may be on PYTHONPATH alone.
    path = os.pathsep.join(filter(None, [str(site), os.environ.get("PYTHONPATH")]))
    env = {**os.environ, "PYTHONPATH": path, "GIT_ALLOW_PROTOCOL": "none"}
    env |= {name: "http://127.0.0.1:9" for name in ("https_proxy", "HTTPS_PROXY")}
    env.pop("SCITEX_WRITER_TEMPLATE_URL", None)
    _run("-c", MAKE, site, work / "paper", env=env, cwd=work)
    return work / "paper"


def _expected() -> dict:
    """Path -> link target, or whether it may be run; the engine stays out."""
    return {
        entry.path: entry.target or entry.mode == _template.SCRIPT
        for entry in _template.template_entries()
        if entry.path != "config/load_config.sh"
    }


def test_the_project_has_every_template_file_link_and_mode(project):
    # Arrange
    expected = _expected()
    # Act
    made = {
        path: os.readlink(project / path)
        if (project / path).is_symlink()
        else os.access(project / path, os.X_OK)
        for path in expected
        if os.path.lexists(project / path)
    }
    # Assert
    assert made == expected


def test_the_files_are_those_of_the_repository(project):
    # Arrange: written anew for every project, see _workspace_files.py.
    own = {"00_shared/scitex_writer_version.tex"}
    paths = [path for path, link in _expected().items() if link in (True, False)]
    # Act
    different = [
        path
        for path in paths
        if (project / path).read_bytes() != (ROOT / path).read_bytes()
    ]
    # Assert
    assert set(different) <= own


# EOF
