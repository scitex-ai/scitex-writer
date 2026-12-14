#!/usr/bin/env python3
"""A sentence claim's PDF mark starts with the author mark.

A sentence is linked to its evidence by the author, not by a deterministic
check, so it may be green yet must look different from a checked value:
``\\vclaim`` puts Clew's ``\\clewAuthorMark`` (a small vector glyph) before the
status-coloured underline of every claim Clew tags ``clew@kind@<id> =
sentence``. A value claim keeps the plain underline.

This compiles one document with a sentence claim and one with only a value
claim (the generated ``claims_rendered.tex``, the writer's
``clew_presentation.tex`` and Clew's own ``clew_rendered.tex`` and author mark)
and counts the drawn glyphs. Runs ``pdflatex`` from PATH, else inside the
writer's texlive SIF via apptainer; skipped when neither exists.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"

_PALETTE = {
    "verified": "2da44e",
    "suspect": "d29922",
    "failed": "cf222e",
    "exception": "8250df",
}

_DOC = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{hyperref}
\IfFileExists{pdfcomment.sty}{\usepackage{pdfcomment}}{}
\input{claims_rendered.tex}
\input{clew_presentation.tex}
\input{clew_rendered.tex}
\clewpresmarkerstrue
\begin{document}
We ran \vclaim{n_runs} times. \vclaim{finding}
\end{document}
"""


def _texlive_sif() -> Path | None:
    for candidate in (
        os.environ.get("STXW_TEXLIVE_APPTAINER_SIF"),
        str(Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"),
    ):
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def _runner(work: Path):
    """argv prefix that runs a TeX tool in ``work``, or None."""
    if shutil.which("pdflatex"):
        return []
    sif = _texlive_sif()
    if sif is not None and shutil.which("apptainer"):
        return [
            "apptainer",
            "exec",
            "--bind",
            f"{work}:{work}",
            "--pwd",
            str(work),
            str(sif),
        ]
    return None


def _compile(work: Path, finding_kind: str | None) -> Path:
    clew = pytest.importorskip("scitex_clew")
    legend = pytest.importorskip("scitex_clew._claim._legend")
    if not hasattr(legend, "AUTHOR_ICON_PDF"):
        pytest.skip("scitex-clew < 0.50 has no author mark")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    from scitex_writer._mcp.handlers._claim_render import claims_rendered_tex

    runner = _runner(work)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    assert clew  # the package, imported for its assets
    finding = {"claim_id": "finding", "status": "verified", "claim_value": "x"}
    if finding_kind:
        finding["kind"] = finding_kind
    feed = {
        "palette": _PALETTE,
        "attestation": {"version": "0.50.0", "counts": {"total": 2, "verified": 2}},
        "claims": [
            {"claim_id": "n_runs", "status": "verified", "claim_value": "3"},
            finding,
        ],
    }
    claims = {
        "n_runs": {"type": "value", "value": {"value": 3}},
        "finding": {"type": "sentence", "value": {"text": "The runs agree."}},
    }
    shutil.copy(_STYLE, work / "clew_presentation.tex")
    shutil.copy(legend.AUTHOR_ICON_PDF, work / "author.pdf")
    (work / "claims_rendered.tex").write_text(claims_rendered_tex(claims, "test"))
    (work / "clew_rendered.tex").write_text(
        render_manuscript_tex(feed, author_icon_file="author.pdf")
    )
    (work / "doc.tex").write_text(_DOC)
    latex = subprocess.run(
        [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert latex.returncode == 0, latex.stdout[-2_000:]
    return work / "doc.pdf"


def _drawn_forms(pdf: Path) -> int:
    """Form XObjects drawn on page 1 (an included PDF glyph is one)."""
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(str(pdf)) as doc:
        return len(doc[0].get_xobjects())


def test_sentence_claim_draws_the_author_mark(tmp_path):
    # Arrange
    pdf = _compile(tmp_path, "sentence")
    # Act
    forms = _drawn_forms(pdf)
    # Assert
    assert forms == 1


def test_value_claims_draw_no_author_mark(tmp_path):
    # Arrange
    pdf = _compile(tmp_path, None)
    # Act
    forms = _drawn_forms(pdf)
    # Assert
    assert forms == 0


# EOF
