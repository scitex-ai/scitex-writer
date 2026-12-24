#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__unwritten_caption.py

"""Captions the Writer wrote itself are not printed as the author's."""

from scitex_writer._ports.project_figures import _caption
from scitex_writer._utils._unwritten_caption import without_placeholder


def body(caption):
    return "\n".join(x for x in caption.splitlines() if not x.startswith("%"))


def test_a_project_figure_keeps_its_title_only():
    # Arrange
    caption = body(_caption("03_mice", "Mice", "figures/mice_1.png", None))
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == "\\caption{\\textbf{Mice.}}\n\\label{fig:03_mice}"


def test_a_project_figure_with_a_recipe_keeps_its_title_only():
    # Arrange
    caption = body(_caption("03_mice", "Mice", "a_1/mice.png", "a_1/mice.yaml"))
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == "\\caption{\\textbf{Mice.}}\n\\label{fig:03_mice}"


def test_a_generated_caption_says_nothing():
    # Arrange
    caption = (
        "\\caption{\\textbf{FIGURE TITLE HERE}\\\\\n\\smallskip\n"
        "FIGURE LEGEND HERE. Edit this caption at \\url{a/01_mice.tex}.\n}\n"
    )
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == "\\caption{}\n"


def test_a_legend_the_author_wrote_stays():
    # Arrange
    caption = "\\caption{\\textbf{Mice.}\\\\\n\\smallskip\nThey ran.\n}\n"
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == caption

# EOF
