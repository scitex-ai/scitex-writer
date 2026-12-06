#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: 00_shared/latex_styles/packages.tex (titlesec + elsarticle)
#
# Dog-food 2026-12-06: titlesec cannot read elsarticle's \paragraph, so the
# first \paragraph{...} raised "titlesec Error: No format for this command";
# latexmk stopped before bibtex and every citation came out undefined.

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
_PACKAGES = ROOT_DIR / "00_shared" / "latex_styles" / "packages.tex"
_TEXLIVE_SIF = Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"


def _format_lines():
    text = _PACKAGES.read_text()
    after = text[text.index(r"\usepackage{titlesec}") :]
    return [line for line in after.splitlines() if line.startswith(r"\title")]


def test_paragraph_and_subparagraph_get_a_titlesec_format():
    # Arrange
    # Act
    lines = _format_lines()
    # Assert
    assert {
        any(r"\titleformat{\paragraph}" in line for line in lines),
        any(r"\titleformat{\subparagraph}" in line for line in lines),
    } == {True}


def _pdflatex_cmd():
    if shutil.which("pdflatex"):
        return ["pdflatex"]
    if shutil.which("apptainer") and _TEXLIVE_SIF.exists():
        return ["apptainer", "exec", str(_TEXLIVE_SIF), "pdflatex"]
    return None


@pytest.mark.skipif(
    _pdflatex_cmd() is None, reason="no pdflatex (host or writer texlive container)"
)
def test_elsarticle_paragraph_compiles_with_the_template_formats(tmp_path):
    # Arrange
    cmd = _pdflatex_cmd()
    doc = tmp_path / "doc.tex"
    doc.write_text(
        "\\documentclass[preprint,review,12pt]{elsarticle}\n"
        "\\usepackage{titlesec}\n"
        + "\n".join(_format_lines())
        + "\n\\begin{document}\n\\section{System}\n"
        "\\paragraph{Target system.} Text.\n\\subparagraph{Sub.} More.\n"
        "\\end{document}\n"
    )
    # Act
    proc = subprocess.run(
        [*cmd, "-interaction=nonstopmode", "-halt-on-error", doc.name],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=180,
    )
    # Assert
    assert proc.returncode == 0, proc.stdout[-1500:]


# EOF
