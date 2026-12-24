#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__figures_tex_bookmark.py

r"""A figure title holding a braced macro still gives a balanced \pdfbookmark.

The bookmark title was cut at the FIRST ``}`` after ``\textbf{``, so a title
such as ``\textbf{Title with \noclaim{1} inside.}`` became ``Title with
\noclaim{1`` and LaTeX aborted with "File ended while scanning use of
\pdfbookmark" -- no PDF. The real compile below typesets the float the figure
pipeline emits, with hyperref, through pdflatex. Real files, no mocks; skipped
when pdflatex is unavailable (as the other compile tests).
"""

import shutil
import subprocess

import pytest
from PIL import Image

from scitex_writer._mcp.handlers import _figures_tex

CAPTION = "\\caption{\\textbf{Title with \\noclaim{1} and \\clewval{n} inside.} rest}"

DOCUMENT = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{hyperref}
\newcommand{\noclaim}[1]{#1}
\newcommand{\clewval}[1]{42}
\begin{document}
%s
\end{document}
"""


def _float(tmp_path):
    caption_file = tmp_path / "01_overview.tex"
    caption_file.write_text(CAPTION + "\n", encoding="utf-8")
    image = tmp_path / "01_overview.jpg"
    Image.new("RGB", (40, 30), (200, 30, 30)).save(image, "JPEG")
    caption, footnote, title = _figures_tex.read_caption(caption_file, "01")
    lines = _figures_tex.figure_float(
        "01", "01_overview", image, caption, footnote, title, "0.78\\textheight"
    )
    return "\n".join(lines), title


def test_title_with_a_braced_macro_is_read_whole(tmp_path):
    # Arrange
    target = tmp_path
    # Act
    _, title = _float(target)
    # Assert: macro names dropped, their arguments kept, braces balanced
    assert title == "Title with 1 and n inside"


@pytest.mark.skipif(shutil.which("pdflatex") is None, reason="pdflatex not available")
def test_float_with_a_braced_macro_in_its_title_compiles(tmp_path):
    # Arrange
    body, _ = _float(tmp_path)
    (tmp_path / "main.tex").write_text(DOCUMENT % body, encoding="utf-8")
    # Act
    result = subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "main.tex"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=120,
    )
    # Assert
    assert (tmp_path / "main.pdf").exists(), result.stdout[-2000:]


# EOF
