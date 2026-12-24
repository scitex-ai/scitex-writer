#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/integration/test_compile_steps_know_the_config_file.py

"""The name of the settings file reaches the later steps of a compile.

Each step is a script of its own that loads the settings again. The second
loading returns early, so the name must come from the first one. It did only on
a machine with GNU parallel; elsewhere the PDF step read a file named "".
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
LATER_STEP = 'source "$1" manuscript >/dev/null; printf %s "$CONFIG_FILE"'
FIRST_STEP = f'source "$1" manuscript >/dev/null; bash -c \'{LATER_STEP}\' later "$1"'


@pytest.fixture
def without_parallel(tmp_path) -> dict:
    """An environment with every program of this machine except GNU parallel."""
    programs = tmp_path / "bin"
    programs.mkdir()
    for folder in filter(os.path.isdir, os.environ["PATH"].split(os.pathsep)):
        for program in Path(folder).iterdir():
            link = programs / program.name
            if program.name != "parallel" and not link.is_symlink():
                link.symlink_to(program)
    if shutil.which("yq", path=str(programs)) is None:
        pytest.skip("needs yq")
    env = {k: v for k, v in os.environ.items() if k not in ("CONFIG_LOADED", "CONFIG_FILE", "BASH_ENV")}
    return env | {"PATH": str(programs), "SCITEX_WRITER_LOG_DIR": str(tmp_path)}


def test_a_later_step_knows_the_config_file_without_gnu_parallel(without_parallel):
    # Arrange
    loader = ROOT / "config" / "load_config.sh"
    # Act
    done = subprocess.run(
        ["bash", "-c", FIRST_STEP, "first", str(loader)],
        env=without_parallel, cwd=ROOT, capture_output=True, text=True,
    )
    # Assert
    assert done.stdout == str(ROOT / "config" / "config_manuscript.yaml"), done.stderr[-2000:]
