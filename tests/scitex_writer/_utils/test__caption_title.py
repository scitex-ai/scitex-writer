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

import subprocess
import sys
from pathlib import Path

import pytest

from scitex_writer._utils._caption_title import caption_title, plain_bookmark_text
from scitex_writer._utils._csv_table import caption_title as csv_caption_title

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


# EOF
