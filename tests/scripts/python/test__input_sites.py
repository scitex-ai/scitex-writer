#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__input_sites.py

r"""The flattener never inlines a file inside a brace group (macro argument).

Real files under ``tmp_path`` and the real ``expand_inputs``; no mocks.
"""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts" / "python"))
from _input_sites import brace_depth, collapse_guarded_inputs  # noqa: E402
from compile_tex_structure import expand_inputs  # noqa: E402

GUARDED = (
    "\\IfFileExists{../../00_shared/claims_rendered.tex}{%\n"
    "  \\input{../../00_shared/claims_rendered.tex}%\n"
    "}{}\n"
)


@pytest.fixture()
def in_project(tmp_path):
    """A minimal project; cwd is its root, as for a real compile."""
    styles = tmp_path / "00_shared" / "latex_styles"
    styles.mkdir(parents=True)
    (tmp_path / "00_shared" / "claims_rendered.tex").write_text(
        "\\makeatletter\n\\def\\v@claim@x#1{#1}\n\\makeatother\n", encoding="utf-8"
    )
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        yield tmp_path
    finally:
        os.chdir(cwd)


def test_collapse_turns_legacy_guard_into_plain_input():
    # Arrange
    text = GUARDED
    # Act
    out = collapse_guarded_inputs(text)
    # Assert
    assert out == "\\input{../../00_shared/claims_rendered.tex}\n"


def test_collapse_handles_single_line_guard():
    # Arrange
    text = "\\IfFileExists{a.tex}{\\input{a.tex}}{}"
    # Act
    out = collapse_guarded_inputs(text)
    # Assert
    assert out == "\\input{a.tex}"


def test_collapse_keeps_guard_with_other_body_or_else_branch():
    # Arrange
    text = "\\IfFileExists{a.tex}{\\input{b.tex}}{}\\IfFileExists{c.tex}{\\input{c.tex}}{x}"
    # Act
    out = collapse_guarded_inputs(text)
    # Assert
    assert out == text


def test_brace_depth_ignores_comments_and_escaped_braces():
    # Arrange
    text = "\\foo{ \\{ % } }\n"
    # Act
    depth = brace_depth(text)
    # Assert
    assert depth == 1


def test_legacy_guarded_claims_are_inlined_at_top_level(in_project):
    # Arrange
    packages = in_project / "00_shared" / "latex_styles" / "packages.tex"
    packages.write_text(GUARDED, encoding="utf-8")
    # Act
    out = expand_inputs(packages)
    # Assert
    assert "\\IfFileExists" not in out and "\\def\\v@claim@x#1{#1}" in out


def test_input_inside_an_open_group_is_kept_not_inlined(in_project):
    # Arrange
    packages = in_project / "00_shared" / "latex_styles" / "packages.tex"
    packages.write_text(
        "\\AtBeginDocument{%\n  \\input{../../00_shared/claims_rendered.tex}%\n}\n",
        encoding="utf-8",
    )
    # Act
    out = expand_inputs(packages)
    # Assert
    assert "\\input{00_shared/claims_rendered.tex}" in out and "v@claim" not in out


def test_input_inside_a_macro_body_keeps_its_parameter(in_project):
    # Arrange
    packages = in_project / "00_shared" / "latex_styles" / "packages.tex"
    packages.write_text(
        "\\newcommand{\\fig}[1]{%\n  \\input{\\figdir/#1}%\n}\n", encoding="utf-8"
    )
    # Act
    out = expand_inputs(packages)
    # Assert
    assert "\\input{\\figdir/#1}%" in out


def test_top_level_input_is_still_inlined(in_project):
    # Arrange
    packages = in_project / "00_shared" / "latex_styles" / "packages.tex"
    packages.write_text(
        "\\input{../../00_shared/claims_rendered.tex}\n", encoding="utf-8"
    )
    # Act
    out = expand_inputs(packages)
    # Assert
    assert "\\def\\v@claim@x#1{#1}" in out


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__)]))

# EOF
