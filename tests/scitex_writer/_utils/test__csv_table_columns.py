#!/usr/bin/env python3
# File: tests/scitex_writer/_utils/test__csv_table_columns.py

"""Numbers stand on the right, and no number reads as one with its neighbour."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._utils._csv_table import is_number_column, render_csv_table

_CHECK = Path(__file__).resolve().parents[3] / "scripts/python/check_overflow.py"
_DOCUMENT = r"""\documentclass{article}
\usepackage{booktabs,graphicx,caption,hyperref}\usepackage[table]{xcolor}
\begin{document}
%s
\end{document}
"""
needs_tex = pytest.mark.skipif(
    shutil.which("pdflatex") is None or shutil.which("pdftotext") is None,
    reason="needs pdflatex and pdftotext",
)


@pytest.mark.parametrize(
    "cells",
    [
        ["<0.001", "0.04", "≤ 0.05"],
        ["1,234,567", "20"],
        ["\u22121.96", "2.1", "-3"],
        ["12.50%", "-4.0 %"],
        ["3.0E-10", "6.02e23", ".12"],
        ["7.0 ± 1.1", "10±2", "3 +/- 1"],
        ["1", "N/A", "NA", "\u2013", "-", ""],
        [r"\clewval{n_seizures}", r"\vclaim[2]{auc}", r"\num{1497}", "12"],
        [r"\clewval{share}\%", r"<\num{0.001}"],
    ],
)
def test_the_forms_people_write_are_numbers(cells):
    # Arrange
    column = cells
    # Act
    answer = is_number_column(column)
    # Assert
    assert answer is True


@pytest.mark.parametrize(
    "cell", ["007", "12-14", "1,23,4", "3 mice", "2024-01-15", "v1.2", "1.2.3", "<", "%", r"\textbf{1}", r"\clewval{a} mice"]
)
def test_a_name_with_digits_is_text(cell):
    # Arrange
    column = ["1", cell]
    # Act
    answer = is_number_column(column)
    # Assert
    assert answer is False


def _table(tmp_path, header, *rows):
    csv_file = tmp_path / "01_demo.csv"
    csv_file.write_text("\n".join([header, *rows]) + "\n", encoding="utf-8")
    return render_csv_table(csv_file)


def _compiled(tmp_path, tex):
    (tmp_path / "doc.tex").write_text(_DOCUMENT % tex, encoding="utf-8")
    subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=tmp_path, capture_output=True, check=True,
    )  # fmt: skip


def _gaps(tmp_path, header, row, words):
    """The room on the page, in points, between each two of these words."""
    other = ",".join("1" if c.replace(".", "").isdigit() else "y" for c in row.split(","))
    _compiled(tmp_path, _table(tmp_path, header, row, other))
    subprocess.run(["pdftotext", "-bbox", "doc.pdf"], cwd=tmp_path, check=True)
    place = {
        text: (float(start), float(end))
        for start, end, text in re.findall(
            r'xMin="([\d.]+)".*?xMax="([\d.]+)".*?>([^<]+)</word>',
            (tmp_path / "doc.html").read_text(encoding="utf-8"),
        )
    }
    return [round(place[b][0] - place[a][1]) for a, b in zip(words, words[1:])]


@needs_tex
def test_a_wide_table_has_most_room_after_a_number(tmp_path):
    # Arrange
    header, row = "A,B,C,D,E,F,G,H,I", "aaa,24,512.30,xx7,5,first,8,9,3"
    # Act
    gaps = _gaps(tmp_path, header, row, ["24", "512.30", "xx7"])
    # Assert
    assert gaps == [8, 16]


@needs_tex
def test_a_table_of_four_columns_keeps_its_room(tmp_path):
    # Arrange
    header, row = "A,B,C,D", "aaa,24,512.30,xx7"
    # Act
    gaps = _gaps(tmp_path, header, row, ["24", "512.30", "xx7"])
    # Assert
    assert gaps == [12, 12]


def _checked(tmp_path, tex):
    """What check-overflow says after a real compile of this table."""
    logs = tmp_path / "01_manuscript" / "logs"
    logs.mkdir(parents=True)
    _compiled(tmp_path, tex)
    shutil.copy(tmp_path / "doc.log", logs / "manuscript.log")
    done = subprocess.run(
        [sys.executable, str(_CHECK), str(tmp_path)], capture_output=True, text=True
    )
    return done.stdout


@needs_tex
def test_a_table_with_tiny_letters_is_named(tmp_path):
    # Arrange
    tex = _table(tmp_path, "a,b,c,d,e,f,g,h,i", ",".join(["0.123456789012345"] * 9))
    # Act
    said = _checked(tmp_path, tex)
    # Assert
    assert re.search(r"table 01_demo: its letters are [1-5]\.\dpt on the page", said)


@needs_tex
def test_a_table_that_fits_is_not_named(tmp_path):
    # Arrange
    tex = _table(tmp_path, "a,b", "0.123456789012345,1")
    # Act
    said = _checked(tmp_path, tex)
    # Assert
    assert "its letters" not in said


# EOF
