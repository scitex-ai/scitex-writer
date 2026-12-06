#!/usr/bin/env python3
"""Compile smoke for the "Provenance marks" banner with scitex-clew's own data.

clew_rendered.tex is produced by scitex-clew itself
(``scitex_clew.render_manuscript_tex``, the renderer behind ``clew export-tex``)
for three claims -- two verified, one failed -- and compiled together with the
writer's ``clew_presentation.tex`` by a real ``pdflatex``. Proves, in the
writer's LaTeX image:

* the style compiles on its l3kernel (``\\tl_put_right:Nv`` was undefined in the
  TeX Live 2021 image; every marker with a source link hit it);
* the box shows Clew's explanation, not the "wording pending" marker;
* the badge counts the unverified claim;
* each status line carries Clew's wording (``clew@meaning@<status>``);
* Clew's own links (badge, claim marks) draw no link border, while a link the
  author wrote keeps the document's default border.

Runs ``pdflatex`` from PATH, else inside the writer's texlive SIF
(``$STXW_TEXLIVE_APPTAINER_SIF`` or ``~/.scitex/writer/containers/texlive.sif``)
via apptainer; skipped when neither exists.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"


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
    if shutil.which("pdflatex") and shutil.which("pdftotext"):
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


_FEED = {
    "palette": {
        "verified": "2da44e",
        "suspect": "d29922",
        "failed": "cf222e",
        "exception": "8250df",
    },
    "attestation": {"version": "0.44.0", "counts": {"total": 3, "verified": 2}},
    "claims": [
        {"claim_id": "n_patients", "status": "verified", "claim_value": "15",
         "link": "results/cohort_n.csv"},
        {"claim_id": "auc", "status": "verified", "claim_value": "0.81",
         "link": "results/auc_by_patient.csv"},
        {"claim_id": "p_value", "status": "failed", "claim_value": "$p = 0.003$",
         "link": "results/stats_test.json"},
    ],
}  # fmt: skip

_DOC = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{hyperref}
\IfFileExists{pdfcomment.sty}{\usepackage{pdfcomment}}{}
\input{clew_presentation.tex}
\input{clew_rendered.tex}
\clewpresmarkerstrue
\clewpresbadgetrue
\clewpresintrotrue
\begin{document}
\clewIntro
We analysed \clewval{n_patients} patients; the mean AUC was \clewval{auc}
and the effect was significant (\clewval{p_value}).
See \href{https://example.org/}{the author's own link}.
\end{document}
"""


@pytest.fixture
def compiled(tmp_path):
    clew = pytest.importorskip("scitex_clew")
    if not hasattr(clew, "export_manuscript_tex"):
        pytest.skip("scitex-clew < 0.44 has no export_manuscript_tex")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    runner = _runner(tmp_path)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, tmp_path / "clew_presentation.tex")
    (tmp_path / "clew_rendered.tex").write_text(render_manuscript_tex(_FEED))
    (tmp_path / "doc.tex").write_text(_DOC)
    latex = subprocess.run(
        [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=180,
    )
    text = ""
    if latex.returncode == 0:
        text = subprocess.run(
            [*runner, "pdftotext", "-layout", "doc.pdf", "-"],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
        ).stdout
    return latex, " ".join(text.split()), tmp_path / "doc.pdf"


def test_banner_compiles_in_writer_latex_image(compiled):
    # Arrange
    latex, _text, _pdf = compiled
    # Act
    log_tail = latex.stdout[-2000:]
    # Assert
    assert latex.returncode == 0, log_tail


def test_banner_shows_clew_explanation(compiled):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    has_explainer = "Underlined values in this manuscript" in text
    # Assert
    assert has_explainer and "wording pending" not in text


def test_badge_counts_the_unverified_claim(compiled):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    badge = "3 claims, 1 unverified"
    # Assert
    assert badge in text


def test_banner_heading_is_present(compiled):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    heading = "Provenance marks"
    # Assert
    assert heading in text


def _link_borders(pdf_path):
    """{uri-or-'internal': [border, ...]} for every /Link annotation."""
    pypdf = pytest.importorskip("pypdf")
    borders: dict[str, list] = {}
    for page in pypdf.PdfReader(str(pdf_path)).pages:
        for ref in page.get("/Annots") or []:
            annot = ref.get_object()
            if annot.get("/Subtype") != "/Link":
                continue
            action = annot.get("/A") or {}
            uri = str(action.get("/URI", "internal"))
            border = [float(x) for x in annot.get("/Border", [0, 0, 1])]
            borders.setdefault(uri, []).append(border)
    return borders


def test_status_lines_use_clews_wording(compiled):
    # Arrange
    legend = pytest.importorskip("scitex_clew._claim._legend")
    _latex, text, _pdf = compiled
    # Act
    missing = [m for m in legend.STATUS_MEANINGS.values() if m not in text]
    # Assert
    assert not missing


def test_badge_link_has_no_border(compiled):
    # Arrange
    _latex, _text, pdf = compiled
    # Act
    badge = _link_borders(pdf).get("https://github.com/ywatanabe1989/scitex-clew")
    # Assert
    assert badge and all(b[2] == 0 for b in badge)


def test_authors_link_keeps_its_border(compiled):
    # Arrange
    _latex, _text, pdf = compiled
    # Act
    own = _link_borders(pdf).get("https://example.org/")
    # Assert -- the scoped setting did not leak into the rest of the document
    assert own and all(b[2] > 0 for b in own)
