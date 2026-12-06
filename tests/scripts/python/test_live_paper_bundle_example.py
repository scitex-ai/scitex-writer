#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# End-to-end: a small example project -> PDF -> Live Paper bundle -> contract.
#
# One figrecipe figure and two citations are compiled with the real recorder
# the flattener injects; emit_claim_anchors.py and emit_citation_verification.py
# write their sidecars beside the PDF; the bundle is assembled the way
# scitex-clew's export_live_paper_bundle lays it out; scitex-live-paper loads
# and validates it. The figure claim is the record a Clew export writes for a
# figure claim registered under the figure id (register_figure_claims.py).
#
# Skipped without pdflatex/bibtex, figrecipe or scitex-live-paper. No mocks:
# real TeX, real figrecipe output, scitex-scholar's deterministic offline mode.

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from _figure_anchors import inject_recorder  # noqa: E402
from emit_citation_verification import emit as emit_citations  # noqa: E402
from emit_claim_anchors import emit as emit_anchors  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (shutil.which("pdflatex") and shutil.which("bibtex")),
    reason="pdflatex/bibtex not installed",
)

_TEX = r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{hyperref}
\begin{document}
Transformers \cite{Real2020} beat fungal gradient descent \cite{Bogus2099}.
\begin{figure}[h]
  \centering
  \includegraphics[width=0.6\linewidth]{scripts/out/accuracy}
  \caption{Accuracy.}
  \label{fig:accuracy}
\end{figure}
\bibliographystyle{plain}
\bibliography{refs}
\end{document}
"""

_BIB = """@article{Real2020,
  title = {Attention is all you need},
  author = {Vaswani, Ashish},
  journal = {NeurIPS},
  year = {2017},
  doi = {10.48550/arXiv.1706.03762}
}
@article{Bogus2099,
  title = {Quantum telepathic gradient descent in fungal networks},
  author = {Nobody, A.},
  journal = {Journal of Things That Do Not Exist},
  year = {2099}
}
"""


def _run(cmd, cwd):
    subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, timeout=300)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """The example project compiled, with both sidecars beside its PDF."""
    fr = pytest.importorskip("figrecipe")
    yaml = pytest.importorskip("yaml")
    root = tmp_path_factory.mktemp("example")
    (root / "scripts" / "out").mkdir(parents=True)
    fig, ax = fr.subplots()
    ax.plot([1, 2, 3], [0.7, 0.8, 0.9])
    fr.save(
        fig, root / "scripts" / "out" / "accuracy.png", validate=False, verbose=False
    )
    figure_id = yaml.safe_load(
        (root / "scripts" / "out" / "accuracy.yaml").read_text()
    )["id"]
    (root / "refs.bib").write_text(_BIB, encoding="utf-8")
    (root / "manuscript.tex").write_text(inject_recorder(_TEX), encoding="utf-8")
    latex = ["pdflatex", "-interaction=nonstopmode", "manuscript.tex"]
    for step in (latex, ["bibtex", "manuscript"], latex, latex):
        _run(step, root)
    pdf = root / "manuscript.pdf"
    anchors = emit_anchors(
        root / "manuscript.aux", pdf, root / "manuscript.pdf-anchors.json", root
    )
    citations = emit_citations(
        root, pdf, tex=[str(root / "manuscript.tex")], offline=True, use_cache=False
    )
    return root, figure_id, anchors, citations


@pytest.fixture(scope="module")
def bundle(built):
    """The bundle directory, laid out like scitex-clew's export_live_paper_bundle."""
    root, figure_id, _anchors, _citations = built
    out = root / "bundle"
    (out / "figz").mkdir(parents=True)
    shutil.copyfile(root / "manuscript.pdf", out / "manuscript.pdf")
    shutil.copyfile(root / "manuscript.pdf-anchors.json", out / "pdf-anchors.json")
    shutil.copyfile(
        root / "manuscript.pdf-citation-verification.json",
        out / "citation-verification.json",
    )
    shutil.copyfile(
        root / "scripts" / "out" / "accuracy.png", out / "figz" / "accuracy.png"
    )
    claim = {
        "claim_id": figure_id,
        "file_path": "manuscript.tex",
        "claim_type": "figure",
        "claim_value": "\\ref{fig:accuracy}",
        "source_file": "scripts/out/accuracy.png",
        "status": "registered",
        "figure_id": "accuracy",
        "figure_path": "scripts/out/accuracy.png",
    }
    (out / "claims.json").write_text(
        json.dumps({"schema_version": "1.6", "claims": [claim]})
    )
    return out


def test_figure_is_anchored_under_its_figrecipe_id(built):
    # Arrange
    _root, figure_id, anchors, _citations = built
    # Act
    figure = anchors["figures"].get(figure_id, {})
    # Assert
    assert (figure.get("page"), anchors["anchors"][figure_id]["kind"]) == (1, "figure")


def test_figure_box_lies_on_the_page(built):
    # Arrange
    _root, figure_id, anchors, _citations = built
    # Act
    x0, y0, x1, y1 = anchors["figures"][figure_id]["bbox"]
    # Assert
    assert 0 < x0 < x1 < 612 and 0 < y0 < y1 < 792


def test_every_citation_has_a_verdict(built):
    # Arrange
    _root, _figure_id, _anchors, citations = built
    # Act
    keys = set(citations["citations"])
    # Assert
    assert keys == {"Real2020", "Bogus2099"}


def test_live_paper_frames_the_figure_claim(built, bundle):
    # Arrange
    live = pytest.importorskip("scitex_live_paper.bundle")
    _root, figure_id, anchors, _citations = built
    # Act
    claim = live.load(bundle).claims[0]
    # Assert
    assert claim.extras["anchor"]["bbox"] == anchors["figures"][figure_id]["bbox"]


def test_live_paper_reads_every_citation_verdict(bundle):
    # Arrange
    citations = pytest.importorskip("scitex_live_paper.evidence.citations")
    report = json.loads((bundle / "citation-verification.json").read_text())
    # Act
    entries = citations.citation_entries(report["citations"])
    # Assert
    assert set(entries) == {"Real2020", "Bogus2099"}


def test_bundle_validates_against_the_contract(bundle):
    # Arrange
    pytest.importorskip("scitex_live_paper", minversion="0.5.13")
    from scitex_live_paper._cli.validate import _validate_bundle
    from scitex_live_paper.bundle import load

    # Act
    issues = _validate_bundle(load(bundle))
    # Assert
    assert issues == []
