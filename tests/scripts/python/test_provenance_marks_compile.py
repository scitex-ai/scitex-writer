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
* the box ends with Clew's small attribution line, linked to its project page,
  and an older Clew that supplies none compiles without it;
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


#: What a scitex-clew 0.46 export looked like: no \clewAttributionText.
_OLDER_CLEW_RENDERED = r"""\makeatletter
\def\clew@total{1}
\def\clew@verified{1}
\def\clew@allverified{1}
\def\clew@version{0.46.0}
\def\clewExplainerBody{Underlined values in this manuscript are claims.}
\@namedef{clew@meaning@verified}{matches its source.}
\@namedef{clew@meaning@suspect}{not confirmed.}
\@namedef{clew@meaning@failed}{differs from its source.}
\@namedef{clew@meaning@exception}{a hand-declared step.}
\@namedef{clew@val@npatients}{15}
\@namedef{clew@hex@npatients}{2DA44E}
\@namedef{clew@status@npatients}{verified}
\@namedef{clew@val@auc}{0.81}
\@namedef{clew@hex@auc}{2DA44E}
\@namedef{clew@status@auc}{verified}
\@namedef{clew@val@pvalue}{$p = 0.003$}
\@namedef{clew@hex@pvalue}{2DA44E}
\@namedef{clew@status@pvalue}{verified}
\makeatother
"""


@pytest.fixture
def compiled(tmp_path):
    clew = pytest.importorskip("scitex_clew")
    if not hasattr(clew, "export_manuscript_tex"):
        pytest.skip("scitex-clew < 0.44 has no export_manuscript_tex")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    return _compile(tmp_path, render_manuscript_tex(_FEED))


@pytest.fixture
def compiled_with_mark(tmp_path):
    """The box compiled with Clew's mark placed beside clew_rendered.tex (>= 0.49)."""
    legend = pytest.importorskip("scitex_clew._claim._legend")
    if not hasattr(legend, "ICON_PDF"):
        pytest.skip("scitex-clew < 0.49 supplies no mark")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    shutil.copy(legend.ICON_PDF, tmp_path / legend.ICON_PDF.name)
    rendered = render_manuscript_tex(_FEED, icon_file=legend.ICON_PDF.name)
    return _compile(tmp_path, rendered)


def _form_xobjects(pdf_path):
    """Number of embedded vector graphics (Form XObjects) on page 1."""
    pypdf = pytest.importorskip("pypdf")
    page = pypdf.PdfReader(str(pdf_path)).pages[0]
    xobjects = (page.get("/Resources") or {}).get("/XObject") or {}
    return sum(
        1 for ref in xobjects.values() if ref.get_object().get("/Subtype") == "/Form"
    )


def test_mark_is_embedded_as_vector_graphics(compiled_with_mark):
    # Arrange
    latex, _text, pdf = compiled_with_mark
    # Act
    forms = _form_xobjects(pdf) if latex.returncode == 0 else 0
    # Assert
    assert forms == 1, latex.stdout[-2000:]


def test_without_a_placed_mark_no_graphic_is_embedded(compiled):
    # Arrange
    _latex, _text, pdf = compiled
    # Act
    forms = _form_xobjects(pdf)
    # Assert
    assert forms == 0


@pytest.fixture
def compiled_older_clew(tmp_path):
    """The box compiled from a Clew export that predates the attribution."""
    return _compile(tmp_path, _OLDER_CLEW_RENDERED)


@pytest.fixture
def clew_legend():
    """Clew's legend module, when it supplies the attribution line (>= 0.47)."""
    legend = pytest.importorskip("scitex_clew._claim._legend")
    if not hasattr(legend, "attribution_text"):
        pytest.skip("scitex-clew < 0.47 supplies no attribution line")
    return legend


def _compile(tmp_path, rendered: str, doc: str = _DOC):
    """(pdflatex result, page text, pdf path) of ``_DOC`` with ``rendered``."""
    runner = _runner(tmp_path)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, tmp_path / "clew_presentation.tex")
    (tmp_path / "clew_rendered.tex").write_text(rendered)
    (tmp_path / "doc.tex").write_text(doc)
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
    # Clew owns the wording: "Underlined values", since 0.68.0 "Underlined values and sentences".
    has_explainer = "Underlined values" in text and "claims registered with" in text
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


def test_box_shows_clews_attribution_line(compiled, clew_legend):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    line = clew_legend.attribution_text(_FEED["attestation"]["version"])
    # Assert
    assert line in text


def test_attribution_links_to_clews_project_page(compiled, clew_legend):
    # Arrange
    _latex, _text, pdf = compiled
    # Act -- the badge and the attribution both link there, both borderless
    links = _link_borders(pdf).get(clew_legend.PROJECT_URL) or []
    # Assert
    assert len(links) >= 2 and all(b[2] == 0 for b in links)


def test_older_clew_export_still_compiles(compiled_older_clew):
    # Arrange
    latex, _text, _pdf = compiled_older_clew
    # Act
    log_tail = latex.stdout[-2000:]
    # Assert
    assert latex.returncode == 0, log_tail


def test_older_clew_export_draws_no_attribution_line(compiled_older_clew):
    # Arrange
    _latex, text, _pdf = compiled_older_clew
    # Act
    has_line = "provided by" in text
    # Assert
    assert "Provenance marks" in text and not has_line


def test_older_clew_export_warns_nothing_about_attribution(compiled_older_clew):
    # Arrange
    latex, _text, _pdf = compiled_older_clew
    # Act
    mentions = "ttribution" in latex.stdout
    # Assert
    assert not mentions


def test_badge_link_has_no_border(compiled):
    # Arrange
    _latex, _text, pdf = compiled
    # Act
    badge = _link_borders(pdf).get("https://github.com/scitex-ai/scitex-clew")
    # Assert
    assert badge and all(b[2] == 0 for b in badge)


def test_authors_link_keeps_its_border(compiled):
    # Arrange
    _latex, _text, pdf = compiled
    # Act
    own = _link_borders(pdf).get("https://example.org/")
    # Assert -- the scoped setting did not leak into the rest of the document
    assert own and all(b[2] > 0 for b in own)


@pytest.fixture
def compiled_with_citations(tmp_path):
    """The box compiled from a feed with citation claims (scitex-clew 0.50 and later)."""
    legend = pytest.importorskip("scitex_clew._claim._legend")
    if not hasattr(legend, "citation_summary_text"):
        pytest.skip("this scitex-clew supplies no citation line")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    feed = dict(_FEED)
    feed["attestation"] = dict(
        _FEED["attestation"],
        citation_counts={"total": 12, "checked": 10, "failed": 0},
    )
    return _compile(tmp_path, render_manuscript_tex(feed))


def test_box_counts_citations_on_their_own_line(compiled_with_citations):
    # Arrange
    _latex, text, _pdf = compiled_with_citations
    # Act
    found = "12 citations, 10 checked against their source." in text
    # Assert
    assert found, text


def test_box_without_citations_draws_no_citation_line(compiled):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    found = "checked against their source" in text
    # Assert
    assert not found


@pytest.fixture
def short_address():
    """The address Clew prints in the credit line; older versions have none."""
    legend = pytest.importorskip("scitex_clew._claim._legend")
    if not hasattr(legend, "PROJECT_ADDRESS"):
        pytest.skip("this scitex-clew supplies no short address")
    return legend.PROJECT_ADDRESS


def test_attribution_line_shows_the_short_address(compiled, short_address):
    # Arrange
    _latex, text, _pdf = compiled
    # Act
    found = short_address in text
    # Assert
    assert found, text


@pytest.fixture
def unmarked_text(tmp_path):
    """Page text with the box and the badge on, but the marks off."""
    doc = _DOC.replace(r"\clewpresmarkerstrue", r"\clewpresmarkersfalse")
    latex, text, _pdf = _compile(tmp_path, _OLDER_CLEW_RENDERED, doc)
    assert latex.returncode == 0, latex.stdout[-2000:]
    return text


def test_no_legend_is_printed_when_the_marks_are_off(unmarked_text):
    # Arrange
    legend = "Underlined values"
    # Act
    printed = legend in unmarked_text
    # Assert
    assert not printed


def test_badge_is_printed_when_the_marks_are_off(unmarked_text):
    # Arrange
    badge = "Clew Verified"
    # Act
    printed = badge in unmarked_text
    # Assert
    assert printed


def test_value_is_printed_when_the_marks_are_off(unmarked_text):
    # Arrange
    sentence = "We analysed 15 patients"
    # Act
    printed = sentence in unmarked_text
    # Assert
    assert printed


def _with_counts(total, verified, exceptions=None):
    """A clew export with these counts; without ``exceptions`` as from scitex-clew 0.68.0."""
    counts = f"\\def\\clew@total{{{total}}}\n\\def\\clew@verified{{{verified}}}\n\\def\\clew@allverified{{0}}\n"
    if exceptions is not None:
        counts += f"\\def\\clew@exceptions{{{exceptions}}}\n"
    start = _OLDER_CLEW_RENDERED.index(r"\def\clew@total")
    end = _OLDER_CLEW_RENDERED.index(r"\def\clew@version")
    return _OLDER_CLEW_RENDERED[:start] + counts + _OLDER_CLEW_RENDERED[end:]


def test_badge_names_declared_exceptions_when_nothing_else_is_open(tmp_path):
    # Arrange
    rendered = _with_counts(451, 428, 23)
    # Act
    _latex, text, _pdf = _compile(tmp_path, rendered)
    # Assert
    assert "451 claims, 23 declared exceptions" in text and "unverified" not in text


def test_badge_names_open_claims_first_and_exceptions_after_them(tmp_path):
    # Arrange
    rendered = _with_counts(5, 2, 1)
    # Act
    _latex, text, _pdf = _compile(tmp_path, rendered)
    # Assert
    assert "5 claims, 2 unverified, 1 declared exception " in text


def test_badge_of_a_clew_without_the_count_is_unchanged(tmp_path):
    # Arrange
    rendered = _with_counts(5, 2)
    # Act
    _latex, text, _pdf = _compile(tmp_path, rendered)
    # Assert
    assert "5 claims, 3 unverified" in text and "exceptions" not in text
