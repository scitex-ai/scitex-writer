#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__user_preamble.py

r"""``00_shared/preamble.tex`` is put before ``\\begin{document}``, once."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _user_preamble import inject_user_preamble  # noqa: E402

_DOCUMENT = "\\documentclass{article}\n\\begin{document}\nText\n\\end{document}\n"


def _workspace(tmp_path, text):
    (tmp_path / "00_shared").mkdir()
    (tmp_path / "00_shared" / "preamble.tex").write_text(text)
    return tmp_path


def test_the_commands_stand_before_the_document(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path, r"\newcommand{\mice}{mice}")
    # Act
    document = inject_user_preamble(_DOCUMENT, workspace)
    # Assert
    assert document.index(r"\newcommand{\mice}") < document.index(r"\begin{document}")


def test_a_second_run_adds_nothing(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path, r"\newcommand{\mice}{mice}")
    once = inject_user_preamble(_DOCUMENT, workspace)
    # Act
    twice = inject_user_preamble(once, workspace)
    # Assert
    assert twice == once


def test_a_project_without_the_file_is_unchanged(tmp_path):
    # Arrange
    workspace = tmp_path
    # Act
    document = inject_user_preamble(_DOCUMENT, workspace)
    # Assert
    assert document == _DOCUMENT


# EOF
