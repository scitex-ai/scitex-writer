#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__paper_preamble.py

"""The commands a paper uses come along; its page layout does not."""

import pytest

from scitex_writer.migration._paper_preamble import read_preamble


def _read(text, styles=None):
    return read_preamble(text, (styles or {}).get)


@pytest.mark.parametrize(
    "definition",
    [
        r"\newcommand{\mice}[1]{#1 mice}",
        r"\def\unit#1{\,\mathrm{#1}}",
        r"\newtheorem{claim}{Claim}[section]",
        r"\definecolor{leaf}{RGB}{1,2,3}",
        r"\usepackage[ruled]{algorithm2e}",
    ],
)
def test_what_the_text_may_use_is_kept(definition):
    # Arrange
    preamble = "\\documentclass{article}\n" + definition + "\n"
    # Act
    kept = _read(preamble)
    # Assert
    assert definition in kept.tex


def test_a_package_the_writer_loads_is_not_loaded_again():
    # Arrange
    preamble = r"\usepackage{graphicx,amsmath}\usepackage[numbers]{natbib}"
    # Act
    kept = _read(preamble)
    # Assert
    assert (kept.tex, kept.left_out) == ("", [])


def test_numbers_are_not_rounded_by_the_template():
    # Arrange
    preamble = r"\usepackage[separate-uncertainty]{siunitx}"
    # Act
    kept = _read(preamble)
    # Assert
    assert kept.tex == r"\sisetup{round-mode=none,separate-uncertainty}"


def test_a_name_the_writer_has_is_defined_by_the_paper():
    # Arrange
    preamble = r"\newcommand{\ph}{pH}"
    # Act
    kept = _read(preamble)
    # Assert
    assert kept.tex == "\\let\\ph\\relax\n\\newcommand{\\ph}{pH}"


def test_page_layout_is_named_as_left_out():
    # Arrange
    preamble = r"\usepackage[margin=1in]{geometry}\setlength{\parindent}{0pt}"
    # Act
    kept = _read(preamble)
    # Assert
    assert kept.left_out == ["geometry", r"\setlength{\parindent}{0pt}"]


def test_the_commands_of_a_style_file_in_the_zip_are_read():
    # Arrange
    styles = {"mystyle": r"\ProvidesPackage{mystyle}\newcommand{\my@x}{x}"}
    # Act
    kept = _read(r"\usepackage{mystyle}", styles)
    # Assert
    assert r"\newcommand{\my@x}{x}" in kept.tex


# EOF
