#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_clewval_inside_clewmark.py

"""A \\clewval inside a \\clewmark (or \\sclaim) sentence prints its OWN value.

With provenance marks on, the sentence's wavy underline (ulem) wraps every
word; a nested \\clewval used to open a second ulem group and print the value
of the LAST top-level \\clewval instead of its own -- a wrong number in the
manuscript with no warning. Real pdflatex on the real clew_presentation.tex,
no claim store; the PDF text is read back with pdftotext.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CLEW_PRESENTATION = _REPO_ROOT / "00_shared/latex_styles/clew_presentation.tex"

pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None or shutil.which("pdftotext") is None,
    reason="pdflatex / pdftotext not available",
)

_DOC = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{hyperref}
\input{clew_presentation.tex}
\makeatletter
\@namedef{clew@val@first}{111}
\@namedef{clew@hex@first}{2DA44E}
\@namedef{clew@val@inner}{222}
\@namedef{clew@hex@inner}{2DA44E}
\@namedef{clew@hex@sentence}{2DA44E}
\makeatother
\clewpresmarkerstrue
\begin{document}
Top \clewval{first}.

\clewmark{sentence}{The inner value is \clewval{inner} here.}
\end{document}
"""


def _compiled_text(tmp_path: Path) -> str:
    shutil.copy(_CLEW_PRESENTATION, tmp_path / "clew_presentation.tex")
    (tmp_path / "doc.tex").write_text(_DOC, encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(tmp_path)}
    subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    out = subprocess.run(
        ["pdftotext", "doc.pdf", "-"],
        cwd=str(tmp_path),
        capture_output=True,
        text=True,
        env=env,
    )
    return " ".join(out.stdout.split())


def test_nested_clewval_prints_its_own_value(tmp_path):
    # Arrange
    expected = "The inner value is 222 here."
    # Act
    text = _compiled_text(tmp_path)
    # Assert
    assert expected in text


def test_nested_clewval_does_not_print_the_previous_value(tmp_path):
    # Arrange
    wrong = "The inner value is 111 here."
    # Act
    text = _compiled_text(tmp_path)
    # Assert
    assert wrong not in text
