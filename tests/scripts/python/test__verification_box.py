#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__verification_box.py

"""No verification box in a document that marks nothing."""

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _verification_box import drop_box_without_marks  # noqa: E402

TOGGLES = ("intro", "badge", "attest", "legendfirst")
PREAMBLE = "".join(f"\\clewpres{name}true\n" for name in TOGGLES)


def document(text):
    return f"{PREAMBLE}\\begin{{document}}\n{text}\n\\end{{document}}\n"


@pytest.mark.parametrize("toggle", TOGGLES)
def test_a_text_without_marks_gets_no_box(toggle):
    # Arrange
    text = document("We ran.")
    # Act
    result = drop_box_without_marks(text)
    # Assert
    assert f"\\clewpres{toggle}false\n" in result


@pytest.mark.parametrize(
    "mark", [r"\vclaim{n}", r"\clewval{n}", r"\clewfig{a}", r"\sclaim{s}{n}{We ran}"]
)
def test_a_text_with_a_mark_is_unchanged(mark):
    # Arrange
    text = document(f"We ran {mark}.")
    # Act
    result = drop_box_without_marks(text)
    # Assert
    assert result == text


def test_a_mark_in_a_comment_does_not_count():
    # Arrange
    text = document(r"We ran. % \vclaim{n}")
    # Act
    result = drop_box_without_marks(text)
    # Assert
    assert "introfalse" in result


def test_a_mark_read_while_typesetting_counts():
    # Arrange
    text = document("We ran.")
    # Act
    result = drop_box_without_marks(text, r"\vclaim{n}")
    # Assert
    assert result == text


def test_the_marks_beside_figures_stay_on():
    # Arrange
    text = "\\clewpresmarkerstrue\n" + document("We ran.")
    # Act
    result = drop_box_without_marks(text)
    # Assert
    assert "\\clewpresmarkerstrue\n" in result


# EOF
