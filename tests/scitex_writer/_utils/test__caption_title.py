#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_utils/test__caption_title.py

r"""Bookmark titles are read by brace balancing and emitted as plain text.

Dog-food 2026-12-06: ``\textbf{Inference runs on one H100 (\texttt{node\_q}).}``
was cut at the first ``}``, the ``\pdfbookmark`` argument was unbalanced, and
LaTeX died with "Runaway argument ... File ended while scanning use of
\pdfbookmark" -- no PDF.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from scitex_writer._mcp.handlers import _figures_tex
from scitex_writer._utils._caption_title import (
    caption_title,
    float_bookmark,
    plain_bookmark_text,
)
from scitex_writer._utils._csv_table import caption_title as csv_caption_title
from scitex_writer._utils._csv_table import render_csv_table

ROOT_DIR = Path(__file__).resolve().parents[3]
_NESTED = (
    r"\caption{\textbf{Inference runs on one H100 (\texttt{node\_q}).}"
    r"\\ Throughput per request.}"
)


def _balanced(text: str) -> bool:
    depth = 0
    i = 0
    while i < len(text):
        if text[i] == "\\":
            i += 2
            continue
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth < 0:
            return False
        i += 1
    return depth == 0


class TestCaptionTitle:
    def test_nested_command_in_the_title_is_read_whole(self):
        # Arrange
        # Act
        title = caption_title(_NESTED)
        # Assert
        assert title == r"Inference runs on one H100 (node\_q)"

    def test_bookmark_text_is_brace_balanced(self):
        # Arrange
        # Act
        title = caption_title(_NESTED)
        # Assert
        assert _balanced(rf"\pdfbookmark[2]{{Table 2 --- {title}}}{{table_02}}")

    def test_caption_without_textbf_uses_text_up_to_first_period(self):
        # Arrange
        caption = r"\caption{Mean \emph{runtime} per node. Bars: SD.}"
        # Act
        title = caption_title(caption)
        # Assert
        assert title == "Mean runtime per node"

    def test_caption_without_any_title_gives_empty_string(self):
        # Arrange
        # Act
        title = caption_title(r"\caption{no period here}")
        # Assert
        assert title == ""

    def test_table_renderer_uses_the_same_reader(self):
        # Arrange
        # Act
        title = csv_caption_title(_NESTED)
        # Assert
        assert title == caption_title(_NESTED)

    @pytest.mark.parametrize(
        "tex, expected",
        [
            (r"A $p<0.05$ effect", "A p<0.05 effect"),
            (r"100\% of runs", r"100\% of runs"),
            (r"Line\\break~here", "Line break here"),
            (r"One \method{}, its parts", r"One \method{}, its parts"),
            (r"\textbf{Two \method{}s} in \emph{one}", r"Two \method{}s in one"),
        ],
    )
    def test_plain_bookmark_text(self, tex, expected):
        # Arrange
        # Act
        text = plain_bookmark_text(tex)
        # Assert
        assert text == expected


class TestShellHelper:
    def test_cli_prints_the_balanced_title(self, tmp_path):
        # Arrange
        caption = tmp_path / "02_runs.tex"
        caption.write_text("%% comment {\n" + _NESTED + "\n")
        script = ROOT_DIR / "scripts" / "python" / "caption_title.py"
        # Act
        out = subprocess.run(
            [sys.executable, str(script), str(caption)],
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout.strip()
        # Assert
        assert out == r"Inference runs on one H100 (node\_q)"


# ---------------------------------------------------------------------------
# float_bookmark: the outline names a float by the number LaTeX prints.
#
# Figure files are numbered by the author (``05_throughput``), LaTeX numbers the
# floats in order of appearance. The bookmark used the file prefix, so the PDF
# outline said "Figure 05" over a caption that printed "Figure 3", and in a
# supplement "Figure 03" over "Figure S1". The real compiles below typeset the
# floats the pipeline emits, with hyperref, and read the outline back. Real
# files, no mocks; skipped when pdflatex is unavailable.
# ---------------------------------------------------------------------------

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
    pypdf = pytest.importorskip("pypdf")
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


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not available")
def test_outline_shows_the_words_of_the_authors_own_command(tmp_path):
    # Arrange
    title = caption_title(r"\caption{\textbf{One \method{}, its \texttt{parts}.} body}")
    lines = float_bookmark("figure", title, "one")
    body = "\n".join([*lines, r"\begin{figure}x\caption{y}\end{figure}", "Text."])
    # Act
    outline = _compile_outline(tmp_path, r"\newcommand{\method}{claim graph}", body)
    # Assert
    assert outline == ["Figure 1 \u2014 One claim graph, its parts"]


# EOF
