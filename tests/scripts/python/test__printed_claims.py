#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__printed_claims.py

"""The badge counts the claims a reader can see, not all that are registered."""

import re
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _printed_claims import count_printed_claims  # noqa: E402

STATUS = {
    "n_a": "verified",
    "n_b": "verified",
    "bad": "failed",
    "hand": "exception",
    "fig:one": "failed",
    "two": "verified",
}


def document(text, preamble="", markers=True):
    lines = [
        r"\def\clew@total{6}",
        r"\def\clew@verified{3}",
        r"\def\clew@exceptions{1}",
        r"\def\clew@allverified{0}",
    ]
    for claim_id, status in STATUS.items():
        key = re.sub("[^a-zA-Z0-9]", "", claim_id)
        lines.append(rf"\@namedef{{clew@status@{key}}}{{{status}}}")
    lines += [r"\clewpresmarkerstrue"] if markers else []
    return "\n".join([*lines, preamble, r"\begin{document}", text, r"\end{document}"])


def counts(content, runtime=""):
    """(total, verified, exceptions, allverified) of the result."""
    result = count_printed_claims(content, runtime)
    names = ("total", "verified", "exceptions", "allverified")
    return tuple(int(re.search(rf"clew@{n}\{{(\d+)\}}", result)[1]) for n in names)


def figure(label="", file="x"):
    return rf"\begin{{figure}}\includegraphics[width=1cm]{{a/{file}.pdf}}{label}\end{{figure}}"


@pytest.mark.parametrize(
    "text, expected",
    [
        # Two printed and checked; the failing one is not on the page.
        (r"\vclaim{n_a} and \clewval{n_b}", (2, 2, 0, 1)),
        # A failing claim on the page shows.
        (r"\vclaim{n_a} and \vclaim{bad}", (2, 1, 0, 0)),
        (r"\vclaim{n_a}, again \vclaim[plain]{n_a}", (1, 1, 0, 1)),
        (r"\vclaim{n_a} \clewmark{hand}{x}", (2, 1, 1, 0)),
        (r"\sclaim{n_a}{n_b}{We saw \vclaim{bad}.}", (2, 1, 0, 0)),
        # Clew knows no such claim, or its id is not in the source.
        (r"\vclaim{n_a} \vclaim{unknown}", (2, 1, 0, 0)),
        (r"\vclaim{n_a} \vclaim{\which}", (2, 1, 0, 0)),
        (r"\vclaim{n_a} \clewfig{unknown}", (1, 1, 0, 1)),
        # Not printed.
        (r"\vclaim{n_a} % \vclaim{bad}", (1, 1, 0, 1)),
        (r"\vclaim{n_a} \iffalse \vclaim{bad} \fi", (1, 1, 0, 1)),
        (r"\vclaim{n_a} \verb|\vclaim{bad}|", (1, 1, 0, 1)),
        ("We ran.", (0, 0, 0, 0)),
        # A figure with a coloured bar: by its label, else by its file.
        (r"\vclaim{n_a}" + figure(r"\label{fig:one}", "two"), (2, 1, 0, 0)),
        (r"\vclaim{n_a}" + figure(file="two"), (2, 2, 0, 1)),
        (r"\vclaim{n_a}" + figure(), (1, 1, 0, 1)),
    ],
)
def test_the_counts_are_of_the_printed_claims(text, expected):
    # Arrange
    content = document(text)
    # Act
    result = counts(content)
    # Assert
    assert result == expected


@pytest.mark.parametrize(
    "preamble, text, expected",
    [
        (r"\newcommand{\auc}{\vclaim{bad}}", r"\vclaim{n_a}", (1, 1, 0, 1)),
        (r"\newcommand{\auc}{\vclaim{bad}}", r"\vclaim{n_a} \auc", (2, 1, 0, 0)),
        (r"\newcommand{\val}[1]{\vclaim{#1}}", r"\val{n_a} \val{bad}", (2, 1, 0, 0)),
        (r"\newcommand{\val}[2][bad]{\vclaim{#1}#2}", r"\val{x}", (1, 0, 0, 0)),
        (r"\def\val#1{\vclaim{#1}}", r"\val{n_a}", (1, 1, 0, 1)),
        (
            r"\NewDocumentCommand{\val}{m}{\vclaim{#1}}\newcommand\auc{\val{bad}}",
            r"\auc",
            (1, 0, 0, 0),
        ),
    ],
)
def test_macros_of_the_author_are_followed(preamble, text, expected):
    # Arrange
    content = document(text, preamble)
    # Act
    result = counts(content)
    # Assert
    assert result == expected


def test_a_claim_in_a_file_read_while_typesetting_counts():
    # Arrange
    content = document(r"\vclaim{n_a}")
    # Act
    result = counts(content, r"\vclaim{bad}")
    # Assert
    assert result == (2, 1, 0, 0)


def test_a_figure_without_a_bar_is_not_counted():
    # Arrange
    content = document(r"\vclaim{n_a}" + figure(r"\label{fig:one}"), markers=False)
    # Act
    result = counts(content)
    # Assert
    assert result == (1, 1, 0, 1)


def test_an_older_clew_without_exceptions_gets_the_count():
    # Arrange
    content = document(r"\clewmark{hand}{x}")
    content = content.replace("\\def\\clew@exceptions{1}\n", "")
    # Act
    result = counts(content)
    # Assert
    assert result == (1, 0, 1, 0)


def test_the_lines_stay_where_they_are():
    # Arrange
    content = document(r"\vclaim{n_a}")
    # Act
    result = count_printed_claims(content)
    # Assert
    assert result.count("\n") == content.count("\n")


def test_a_document_without_clew_is_unchanged():
    # Arrange
    content = "\\begin{document}\nWe ran.\n\\end{document}\n"
    # Act
    result = count_printed_claims(content)
    # Assert
    assert result == content


# EOF
