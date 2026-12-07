#!/usr/bin/env python3
"""``\\clewval`` / ``\\clewmark`` record their PDF position like ``\\vclaim``.

A Live Paper reader boxes a claim through ``<pdf>-anchors.json``, which
``emit_claim_anchors.py`` builds from position records in the ``.aux``. Only
``\\vclaim`` wrote them, so a manuscript written with ``\\clewval`` (the
provenance-marked value) had marks in the PDF but no claim box in the Live
Paper. This compiles both macros with the generated recorder
(``claims_rendered.tex``), the writer's ``clew_presentation.tex`` and Clew's own
``clew_rendered.tex``, then checks each claim's box holds exactly its text.

Runs ``pdflatex`` from PATH, else inside the writer's texlive SIF via
apptainer; skipped when neither exists.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"
sys.path.insert(0, str(_REPO / "scripts" / "python"))

from emit_claim_anchors import anchors_path_for, main  # noqa: E402

_FEED = {
    "palette": {
        "verified": "2da44e",
        "suspect": "d29922",
        "failed": "cf222e",
        "exception": "8250df",
    },
    "attestation": {"version": "0.46.0", "counts": {"total": 2, "verified": 1}},
    "claims": [
        {"claim_id": "n_train", "status": "verified", "claim_value": "5000"},
        {"claim_id": "svc_accuracy", "status": "failed", "claim_value": "0.9612"},
    ],
}  # fmt: skip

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
We trained on \clewval{n_train} images.

The accuracy was \clewval{svc_accuracy}, as \clewmark{n_train}{stated above}.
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


def _claims_tex():
    from scitex_writer._mcp.handlers._claim_render import claims_rendered_tex

    claims = {
        "n_train": {"type": "value", "value": {"value": 5_000}},
        "svc_accuracy": {"type": "value", "value": {"value": 0.9612}},
    }
    return claims_rendered_tex(claims, "test")


@pytest.fixture
def compiled(tmp_path):
    """Compile the document; return (pdf, anchors payload)."""
    clew = pytest.importorskip("scitex_clew")
    if not hasattr(clew, "export_manuscript_tex"):
        pytest.skip("scitex-clew < 0.44 has no export_manuscript_tex")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    work = tmp_path
    runner = _runner(work)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, work / "clew_presentation.tex")
    (work / "claims_rendered.tex").write_text(_claims_tex(), encoding="utf-8")
    (work / "clew_rendered.tex").write_text(render_manuscript_tex(_FEED))
    (work / "doc.tex").write_text(_DOC)
    latex = subprocess.run(
        [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=work,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert latex.returncode == 0, latex.stdout[-2_000:]
    pdf = work / "doc.pdf"
    main(["--aux", str(work / "doc.aux"), "--pdf", str(pdf)])
    import json

    return pdf, json.loads(anchors_path_for(pdf).read_text())


def _text_in(pdf, rect):
    """Text under one anchor box, read by an independent PDF library.

    A character belongs to the box when its CENTRE lies inside it.
    ``page.get_textbox`` also returns characters that merely TOUCH the box:
    an exact box ends where the next glyph begins (the comma after a value
    starts at the value's right edge), so the comma came back with the value
    although the box held only the value.
    """
    pymupdf = pytest.importorskip("pymupdf")
    with pymupdf.open(str(pdf)) as doc:
        page = doc[rect["page"] - 1]
        x0, y0, x1, y1 = rect["bbox"]
        height = page.rect.height
        box = pymupdf.Rect(x0, height - y1, x1, height - y0)
        chars = [
            ch["c"]
            for block in page.get_text("rawdict", clip=box)["blocks"]
            for line in block.get("lines", [])
            for span in line["spans"]
            for ch in span["chars"]
            if box.contains(
                pymupdf.Rect(ch["bbox"]).tl / 2 + pymupdf.Rect(ch["bbox"]).br / 2
            )
        ]
    return " ".join("".join(chars).split())


def test_every_clewval_claim_is_anchored(compiled):
    # Arrange
    _pdf, payload = compiled
    # Act
    ids = sorted(payload["anchors"])
    # Assert
    assert ids == ["n_train", "svc_accuracy"]


def test_clewval_box_holds_only_the_value(compiled):
    # Arrange
    pdf, payload = compiled
    # Act
    text = _text_in(pdf, payload["anchors"]["svc_accuracy"]["rects"][0])
    # Assert: the value and no neighbouring word ("was", "as"). The wavy
    # underline is drawn with font glyphs that text extraction reads as ':'.
    assert text.replace(":", "").split() == ["0.9612"]


def test_clewmark_is_an_occurrence_of_its_claim(compiled):
    # Arrange
    _pdf, payload = compiled
    # Act
    count = len(payload["anchors"]["n_train"]["occurrences"])
    # Assert
    assert count == 2


# EOF
