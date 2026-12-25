#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__unwritten_caption.py

"""Captions the Writer wrote itself are not printed as the author's."""

from pathlib import Path

import pytest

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


CONTENTS = Path(__file__).resolve().parents[3] / "01_manuscript" / "contents"
SAMPLES = [
    "figures/caption_and_media/01_example_figure.tex",
    "figures/caption_and_media/02_another_example.tex",
    "tables/caption_and_media/01_example_table.tex",
]


@pytest.mark.parametrize("sample", SAMPLES)
def test_the_templates_caption_says_nothing(sample):
    # Arrange
    caption = body((CONTENTS / sample).read_text(encoding="utf-8"))
    # Act
    result = without_placeholder(caption).split("\n\\label")[0]
    # Assert
    assert result == "\\caption{}"


def test_a_written_title_stays_without_the_sample_legend():
    # Arrange
    sample = body((CONTENTS / SAMPLES[0]).read_text(encoding="utf-8"))
    caption = sample.replace("Replace with your figure title", "Mice")
    # Act
    result = without_placeholder(caption).split("\n\\label")[0]
    # Assert
    assert result == "\\caption{\\textbf{Mice.}}"


def test_a_written_legend_stays_without_the_sample_title():
    # Arrange
    caption = (
        "\\caption{\\textbf{Replace with your figure title.}\\\\\n"
        "\\smallskip\nThey ran.\n}"
    )
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == "\\caption{They ran.\n}"


def test_a_legend_the_author_wrote_stays():
    # Arrange
    caption = "\\caption{\\textbf{Mice.}\\\\\n\\smallskip\nThey ran.\n}\n"
    # Act
    result = without_placeholder(caption)
    # Assert
    assert result == caption

# EOF
