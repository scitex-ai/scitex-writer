#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_numbers_are_printed_as_written.py

r"""The template prints a number as the author wrote it.

The preamble held ``\sisetup{round-mode=figures,round-precision=3}``: ``12345``
patients became 12300 and the year 2024 became 2020, without a word.

Real compiles of the template (see test_wordcount_line_template_compile.py).
"""

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_wordcount_line_template_compile import (  # noqa: E402
    _page_text,
    _project,
)

_REPO_ROOT = Path(__file__).resolve().parents[3]

_TEXT = r"""
We selected \num{12345} patients. In the year \num{2024} we gave
\SI{1234.5}{\milli\gram} once (\num{0.04996} apart).

\begin{tabular}{S}
{Dose} \\
1234 \\
1236 \\
\end{tabular}
"""


def _printed(tmp_path: Path, preamble: str = "") -> str:
    project = _project(tmp_path, {})
    text = project / "01_manuscript/contents/introduction.tex"
    text.write_text(_TEXT, encoding="utf-8")
    if preamble:
        (project / "00_shared/preamble.tex").write_text(preamble, encoding="utf-8")
    # siunitx sets thin spaces between groups of digits
    return re.sub(r"\s", "", _page_text(project, "pdflatex"))


@pytest.fixture(scope="module")
def printed(tmp_path_factory):
    return _printed(tmp_path_factory.mktemp("as_written"))


@pytest.mark.parametrize(
    "words", ["selected12345patients", "year2024we", "gave1234.5mg", "(0.04996apart"]
)
def test_a_number_in_the_text_keeps_every_digit(printed, words):
    # Arrange
    text = printed
    # Act
    found = words in text
    # Assert
    assert found


def test_two_numbers_of_a_table_column_stay_different(printed):
    # Arrange
    text = printed
    # Act
    dose = text.split("Dose", 1)[-1]
    # Assert
    assert [number in dose for number in ("1234", "1236")] == [True, True]


def test_a_paper_that_asks_for_rounding_gets_it(tmp_path):
    # Arrange
    preamble = "\\sisetup{round-mode=figures,round-precision=3}\n"
    # Act
    text = _printed(tmp_path, preamble)
    # Assert
    assert "selected12300patients" in text


@pytest.mark.parametrize(
    "path",
    sorted(
        str(path.relative_to(_REPO_ROOT))
        for folder in ("00_shared", "01_manuscript", "02_supplementary", "03_revision")
        for path in (_REPO_ROOT / folder).rglob("*.tex")
        if path.is_file() and "siunitx" in path.read_text(encoding="utf-8", errors="replace")
    ),
)
def test_no_file_of_the_template_rounds(path):
    # Arrange
    text = (_REPO_ROOT / path).read_text(encoding="utf-8")
    # Act
    code = "\n".join(line for line in text.split("\n") if not line.startswith("%"))
    # Assert
    assert "round-mode=figures" not in code


# EOF
