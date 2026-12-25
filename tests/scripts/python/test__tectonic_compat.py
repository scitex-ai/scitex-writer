#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__tectonic_compat.py

"""The count line for tectonic, which cannot read the count files itself."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from _tectonic_compat import apply_tectonic_compat  # noqa: E402


@pytest.fixture
def counted(tmp_path):
    """``(folder, count line)`` as the template has it, 1234 counted."""
    (tmp_path / "imrd_count.txt").write_text("1234\n")
    noun = f"\\readwordcountnoun{{{tmp_path}/imrd_count.txt}}{{word}}{{words}}"
    line = f"\\scitexcountline{{{tmp_path}/line.txt}}{{%\n{noun} for main text}}"
    return tmp_path, line


def test_an_english_line_says_words(counted):
    # Arrange
    folder, line = counted
    # Act
    text = apply_tectonic_compat(line, folder / "base.tex")
    # Assert
    assert text.split() == ["%", "1,234~words", "for", "main", "text"]


def test_a_text_counted_in_characters_says_so(counted):
    # Arrange
    folder, line = counted
    (folder / "unit.txt").write_text("characters\n")
    # Act
    text = apply_tectonic_compat(line, folder / "base.tex")
    # Assert
    assert "1,234~characters for main text" in text


def test_a_japanese_line_takes_its_place(counted):
    # Arrange
    folder, line = counted
    (folder / "line.txt").write_text("本文 1,234 文字%\n", encoding="utf-8")
    # Act
    text = apply_tectonic_compat(f"a {line} b", folder / "base.tex")
    # Assert
    assert text == "a 本文 1,234 文字%\n b"


def test_the_definition_of_the_macro_stays(tmp_path):
    # Arrange
    definition = "\\newcommand{\\scitexcountline}[2]{#2}"
    # Act
    text = apply_tectonic_compat(definition, tmp_path / "base.tex")
    # Assert
    assert text == definition


# EOF
