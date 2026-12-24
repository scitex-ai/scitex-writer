#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_sclaim_neutral_mark.py

"""A sentence resting on verified evidence is not drawn as "verified".

Clew checks the values a sentence rests on; the authors answer for what it
concludes. Real pdflatex on the real macros, no claim store; the colours are
read from the uncompressed PDF page.
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO_ROOT = Path(__file__).resolve().parents[3]
_STYLES = _REPO_ROOT / "00_shared/latex_styles"
GREEN = b"0.17647 0.64314 0.30588"
GREY = b"0.43137 0.46667 0.50587"
RED = b"0.81177 0.13333 0.18039"

pytestmark = pytest.mark.skipif(
    shutil.which("pdflatex") is None, reason="pdflatex not available"
)

_DOC = r"""\documentclass{article}
\pdfcompresslevel=0
\pdfobjcompresslevel=0
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{hyperref}
\usepackage{pdfcomment}
\input{clew_presentation.tex}
\input{sclaim.tex}
\makeatletter
\@namedef{clew@val@auc}{0.91}
\@namedef{clew@hex@auc}{2DA44E}
\@namedef{clew@status@auc}{verified}
\@namedef{clew@hex@good}{2DA44E}
\@namedef{clew@status@good}{verified}
\@namedef{clew@hex@bad}{CF222E}
\@namedef{clew@status@bad}{failed}
\makeatother
\clewpresmarkerstrue
\begin{document}
BODY
\end{document}
"""


def _pdf(tmp_path: Path, body: str) -> bytes:
    for name in ("clew_presentation.tex", "sclaim.tex"):
        shutil.copy(_STYLES / name, tmp_path / name)
    (tmp_path / "doc.tex").write_text(_DOC.replace("BODY", body), encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", os.defpath), "HOME": str(tmp_path)}
    subprocess.run(
        ["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=str(tmp_path),
        capture_output=True,
        check=True,
        env=env,
    )
    return (tmp_path / "doc.pdf").read_bytes()


def test_sentence_on_verified_evidence_is_not_green(tmp_path):
    # Arrange
    body = r"\sclaim{good}{auc}{Hence the effect is robust.}"
    # Act
    pdf = _pdf(tmp_path, body)
    # Assert
    assert GREEN not in pdf


def test_sentence_on_verified_evidence_is_neutral(tmp_path):
    # Arrange
    body = r"\sclaim{good}{auc}{Hence the effect is robust.}"
    # Act
    pdf = _pdf(tmp_path, body)
    # Assert
    assert GREY in pdf


def test_sentence_on_failed_evidence_keeps_the_failed_colour(tmp_path):
    # Arrange
    body = r"\sclaim{bad}{auc}{Hence the effect is robust.}"
    # Act
    pdf = _pdf(tmp_path, body)
    # Assert
    assert RED in pdf


def test_value_after_a_sentence_is_still_green(tmp_path):
    # Arrange
    body = r"\sclaim{good}{auc}{Hence it is robust.} The AUC is \clewval{auc}."
    # Act
    pdf = _pdf(tmp_path, body)
    # Assert
    assert GREEN in pdf


def test_sentence_tooltip_names_the_authors(tmp_path):
    # Arrange
    pymupdf = pytest.importorskip("pymupdf")
    body = r"\sclaim{good}{auc}{Hence the effect is robust.}"
    # Act
    _pdf(tmp_path, body)
    with pymupdf.open(str(tmp_path / "doc.pdf")) as doc:
        tips = [doc.xref_get_key(x, "TU")[1] for x in range(1, doc.xref_length())]
    # Assert
    assert any("up to the authors" in tip for tip in tips), tips


# EOF
