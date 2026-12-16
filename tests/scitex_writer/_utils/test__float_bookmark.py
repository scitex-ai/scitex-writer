#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__float_bookmark.py

r"""The outline names a float by the number LaTeX prints, not its file prefix.

Figure files are numbered by the author (``05_throughput``), LaTeX numbers the
floats in order of appearance. The bookmark used the file prefix, so the PDF
outline said "Figure 05" over a caption that printed "Figure 3", and in a
supplement "Figure 03" over "Figure S1". The real compile below typesets the
floats the pipeline emits, with hyperref, and reads the outline back. Real
files, no mocks; skipped when pdflatex is unavailable.
"""

import shutil
import subprocess

import pytest
from PIL import Image

from scitex_writer._mcp.handlers import _figures_tex
from scitex_writer._utils._caption_title import float_bookmark
from scitex_writer._utils._csv_table import render_csv_table

pypdf = pytest.importorskip("pypdf")

DOCUMENT = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{booktabs}
\usepackage{caption}
\usepackage{hyperref}
%s
\begin{document}
%s
\end{document}
"""


def _figure(tmp_path, number, name):
    image = tmp_path / f"{number}_{name}.jpg"
    Image.new("RGB", (40, 30), (200, 30, 30)).save(image, "JPEG")
    caption = f"\\caption{{\\textbf{{{name.title()} figure.}} body}}"
    lines = _figures_tex.figure_float(
        number,
        f"{number}_{name}",
        image,
        caption,
        None,
        f"{name.title()} figure",
        "0.3\\textheight",
    )
    return "\n".join(lines)


def _compile_outline(tmp_path, preamble, body):
    (tmp_path / "main.tex").write_text(DOCUMENT % (preamble, body), encoding="utf-8")
    # Two passes: hyperref writes the outline on the first, reads it on the second.
    for _ in range(2):
        result = subprocess.run(
            ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=120,
        )
    assert (tmp_path / "main.pdf").exists(), result.stdout[-2000:]
    return [item.title for item in pypdf.PdfReader(tmp_path / "main.pdf").outline]


def test_float_bookmark_steps_the_float_counter():
    # Arrange
    counter = "table"
    # Act
    lines = float_bookmark(counter, "Counts", "table_02_counts")
    # Assert
    assert "\\xdef\\scitexbookmarknum{\\thetable}" in lines[0]


def test_float_bookmark_names_the_counter_value_not_the_file_prefix():
    # Arrange
    counter = "table"
    # Act
    lines = float_bookmark(counter, "Counts", "table_02_counts")
    # Assert
    assert (
        lines[1]
        == "\\pdfbookmark[2]{Table \\scitexbookmarknum{} --- Counts}{table_02_counts}"
    )


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not available")
def test_outline_uses_printed_figure_and_table_numbers(tmp_path):
    # Arrange: sparse file numbers 05, 08 and a table file numbered 02
    csv_file = tmp_path / "02_counts.csv"
    csv_file.write_text("a,b\n1,2\n", encoding="utf-8")
    table = render_csv_table(csv_file, caption="\\caption{\\textbf{Counts.} body}")
    body = "\n".join(
        [_figure(tmp_path, "05", "alpha"), _figure(tmp_path, "08", "beta"), table]
    )
    # Act
    outline = _compile_outline(tmp_path, "", body)
    # Assert
    assert outline == [
        "Figure 1 — Alpha figure",
        "Figure 2 — Beta figure",
        "Table 1 — Counts",
    ]


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not available")
def test_outline_follows_a_supplementary_prefix(tmp_path):
    # Arrange
    preamble = "\\renewcommand{\\thefigure}{S\\arabic{figure}}"
    body = _figure(tmp_path, "03", "gamma")
    # Act
    outline = _compile_outline(tmp_path, preamble, body)
    # Assert
    assert outline == ["Figure S1 — Gamma figure"]


# EOF
