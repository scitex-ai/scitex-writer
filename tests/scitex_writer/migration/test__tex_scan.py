#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__tex_scan.py

"""Commands and arguments are found where LaTeX would see them."""

from scitex_writer.migration._tex_scan import commands, environments, mask, plain


def _arguments(text: str, name: str) -> list:
    return [text[slice(*c.argument)] for c in commands(mask(text), [name])]


def test_braces_inside_an_argument_are_kept():
    # Arrange
    text = r"\title{The {GABA} system in \emph{Mus musculus}}"
    # Act
    found = _arguments(text, "title")
    # Assert
    assert found == [r"The {GABA} system in \emph{Mus musculus}"]


def test_the_short_form_is_not_the_argument():
    # Arrange
    text = r"\section[Short]{The long heading}"
    # Act
    found = _arguments(text, "section")
    # Assert
    assert found == ["The long heading"]


def test_a_command_behind_a_percent_sign_is_not_found():
    # Arrange
    text = "5\\% of \\section{A}\n% \\section{B}\n"
    # Act
    found = _arguments(text, "section")
    # Assert
    assert found == ["A"]


def test_a_command_in_verbatim_text_is_not_found():
    # Arrange
    text = "\\begin{verbatim}\n\\section{A}\n\\end{verbatim}\\section{B}"
    # Act
    found = _arguments(text, "section")
    # Assert
    assert found == ["B"]


def test_masking_keeps_every_offset():
    # Arrange
    text = "a % b\n\\begin{verbatim}\nc\n\\end{verbatim} d"
    # Act
    masked = mask(text)
    # Assert
    assert (len(masked), masked.index("d")) == (len(text), len(text) - 1)


def test_an_environment_that_never_ends_is_not_found():
    # Arrange
    text = r"\begin{abstract} no end"
    # Act
    found = list(environments(text, ["abstract"]))
    # Assert
    assert found == []


def test_a_heading_is_shown_without_its_commands():
    # Arrange
    heading = r"\textbf{Data \& code}~availability \label{sec:data}"
    # Act
    shown = plain(heading)
    # Assert
    assert shown == "Data & code availability"


# EOF
