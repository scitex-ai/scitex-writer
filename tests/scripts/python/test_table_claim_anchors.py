#!/usr/bin/env python3
"""Claim boxes of values in a table fitted to the line width sit on their cells.

Tables are typeset inside ``\\resizebox`` (scaled down to the line width when
wider). ``\\pdfsavepos`` ignores that scaling, so every ``\\clewval`` /
``\\vclaim`` in such a table was recorded where the UNSCALED table would have
put it: Live Paper boxes shifted up and right of their cells, a whole column
in the right margin. The recorder now notes each scaled box (reference point,
scale, the marks inside) and ``emit_claim_anchors.py`` maps those marks into
it. This compiles a real table (several columns, mixed alignment, caption
below) and checks every claim box holds exactly its value.

Runs ``pdflatex`` from PATH, else inside the writer's texlive SIF via
apptainer; the compile tests are skipped when neither exists.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"
_NOCLAIM = _REPO / "00_shared" / "latex_styles" / "noclaim.tex"
sys.path.insert(0, str(_REPO / "scripts" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from emit_claim_anchors import anchors_path_for, main, parse_aux  # noqa: E402
from test_clewval_anchors import _runner, _text_in  # noqa: E402

#: claim id -> printed value; 3 rows x 4 claim columns.
_VALUES = {f"r{r}c{c}": f"{r}{c}.{c}{r}{c}" for r in range(1, 4) for c in range(1, 5)}

_FEED = {
    "palette": {"verified": "2da44e", "suspect": "d29922", "failed": "cf222e", "exception": "8250df"},
    "attestation": {"version": "0.46.0", "counts": {"total": len(_VALUES), "verified": len(_VALUES)}},
    "claims": [
        {"claim_id": cid, "status": "verified", "claim_value": value}
        for cid, value in _VALUES.items()
    ],
}  # fmt: skip


def _table() -> str:
    rows = "\n".join(
        f"\\noclaim{{Row {r}}} with a long label & "
        + " & ".join(f"\\clewval{{r{r}c{c}}}" for c in range(1, 5))
        + r" \\"
        for r in range(1, 4)
    )
    return (
        "\\begin{table}[h]\n\\centering\n"
        "\\resizebox{\\ifdim\\width>\\linewidth\\linewidth\\else\\width\\fi}{!}{%\n"
        "\\begin{tabular}{lrclr}\n\\hline\n"
        "A header wide enough to force scaling down the whole table & A & B & C & D \\\\\n"
        "\\hline\n" + rows + "\n\\hline\n\\end{tabular}}\n"
        "\\caption{A table scaled to the line width.}\n\\end{table}\n"
    )


_DOC = (
    r"""\documentclass{article}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{hyperref}
\IfFileExists{pdfcomment.sty}{\usepackage{pdfcomment}}{}
\input{noclaim.tex}
\input{claims_rendered.tex}
\input{clew_presentation.tex}
\input{clew_rendered.tex}
\clewpresmarkerstrue
\begin{document}
Running text before the table.

"""
    + _table()
    + "\\end{document}\n"
)


def _as_the_writer(doc: str) -> str:
    """The same table boxed once more, as a table made from a CSV is."""
    doc = doc.replace("\\begin{tabular}", "\\sbox0{%\n\\begin{tabular}")
    return doc.replace("\\end{tabular}}", "\\end{tabular}%\n}\\box0\n}")


@pytest.fixture(params=[str, _as_the_writer], ids=["plain", "from-csv"])
def compiled(tmp_path, request):
    """Compile the document; return (pdf, anchors payload)."""
    clew = pytest.importorskip("scitex_clew")
    if not hasattr(clew, "export_manuscript_tex"):
        pytest.skip("scitex-clew < 0.44 has no export_manuscript_tex")
    from scitex_clew._claim._manuscript_tex import render_manuscript_tex

    from scitex_writer._mcp.handlers._claim_render import claims_rendered_tex

    runner = _runner(tmp_path)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, tmp_path / "clew_presentation.tex")
    shutil.copy(_NOCLAIM, tmp_path / "noclaim.tex")
    claims = {
        cid: {"type": "value", "value": {"value": v}} for cid, v in _VALUES.items()
    }
    (tmp_path / "claims_rendered.tex").write_text(
        claims_rendered_tex(claims, "test"), encoding="utf-8"
    )
    (tmp_path / "clew_rendered.tex").write_text(render_manuscript_tex(_FEED))
    (tmp_path / "doc.tex").write_text(request.param(_DOC))
    for _ in range(2):  # the second pass reads the first's .aux, as latexmk does
        latex = subprocess.run(
            [
                *runner,
                "pdflatex",
                "-interaction=nonstopmode",
                "-halt-on-error",
                "doc.tex",
            ],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=180,
        )
        assert latex.returncode == 0, latex.stdout[-2_000:]
    pdf = tmp_path / "doc.pdf"
    main(["--aux", str(tmp_path / "doc.aux"), "--pdf", str(pdf)])
    return pdf, json.loads(anchors_path_for(pdf).read_text())


def test_every_table_claim_is_anchored(compiled):
    # Arrange
    _pdf, payload = compiled
    # Act
    ids = sorted(cid for cid in payload["anchors"] if cid in _VALUES)
    # Assert
    assert ids == sorted(_VALUES)


def test_each_table_claim_box_holds_exactly_its_cell_value(compiled):
    # Arrange
    pdf, payload = compiled
    # Act
    seen = {
        cid: _text_in(pdf, payload["anchors"][cid]["rects"][0]).replace(":", "")
        for cid in _VALUES
    }
    # Assert: the wavy underline glyphs read as ':' and are dropped
    assert seen == _VALUES


def test_each_noclaim_region_in_the_table_holds_its_row_label(compiled):
    # Arrange: \\noclaim regions are numbered on their own counter
    pdf, payload = compiled
    # Act
    seen = sorted(_text_in(pdf, region) for region in payload["noclaim"])
    # Assert
    assert seen == ["Row 1", "Row 2", "Row 3"]


def test_marks_inside_a_scaled_box_are_mapped_into_it():
    # Arrange: a box at (100, 500) bp scaled by 0.5, holding mark 1 only
    sp = 65536 * 72.27 / 72
    aux = (
        "\\v@claimscale{0}{1}{1}{%d}{%d}{0.5}{0.5}\n"
        "\\v@claimpos{a}{1s}{1}{%d}{%d}{0.0pt}{345.0pt}{8.4pt}{3.6pt}\n"
        "\\v@claimpos{b}{2s}{1}{%d}{%d}{0.0pt}{345.0pt}{8.4pt}{3.6pt}\n"
    ) % tuple(int(v * sp) for v in (100, 500, 300, 520, 300, 520))
    # Act
    records = parse_aux(aux)
    # Assert: a is pulled toward the origin by half; b (outside) is untouched
    assert (
        round(records[("a", 1)]["s"]["x"], 1),
        round(records[("a", 1)]["s"]["y"], 1),
        round(records[("b", 2)]["s"]["x"], 1),
    ) == (200.0, 510.0, 300.0)


# EOF
