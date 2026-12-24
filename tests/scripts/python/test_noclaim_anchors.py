#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: 00_shared/latex_styles/noclaim.tex and the "noclaim" list of
# scripts/python/emit_claim_anchors.py
r"""Text marked ``\noclaim{...}`` reaches the PDF anchors file as a region.

A claim-coverage reader cannot tell a prune level, a postcode or a quoted
literature statistic from a result. ``\noclaim{...}`` (inline) and the
``noclaimblock`` environment let the author say so; the writer marks its own
word-count line and the elsarticle author/affiliation block the same way. The
anchors file lists every such region under ``noclaim``.

No mocks: the parser runs on ``.aux`` text in the exact record format, and the
compile tests typeset a real elsarticle document with the shipped
``noclaim.tex`` and ``formatting.tex`` under pdflatex (from PATH, else the
writer's texlive SIF via apptainer; skipped when neither exists).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

from emit_claim_anchors import (  # noqa: E402
    SP_PER_BP,
    build_noclaim,
    main,
    parse_noclaim_aux,
)

_STYLES = ROOT_DIR / "00_shared" / "latex_styles"
_PT = 72 / 72.27


def _sp(bp):
    return round(bp * SP_PER_BP)


def _rec(tag, page, x, y, indent=0.0, width=345.0, ht=8.4, dp=3.6):
    return (
        f"\\v@noclaimpos{{{tag}}}{{{page}}}{{{_sp(x)}}}{{{_sp(y)}}}"
        f"{{{indent}pt}}{{{width}pt}}{{{ht}pt}}{{{dp}pt}}\n"
    )


# ---------------------------------------------------------------------------
# Parser: synthetic records
# ---------------------------------------------------------------------------


def test_inline_mark_on_one_line_is_boxed_from_start_to_end():
    # Arrange
    aux = _rec("1s", 2, 200.0, 500.0) + _rec("1e", 2, 230.0, 500.0)

    # Act
    regions = build_noclaim(parse_noclaim_aux(aux))

    # Assert
    assert regions == [
        {"page": 2, "bbox": [200.0, round(500 - 3.6 * _PT, 2), 230.0,
                             round(500 + 8.4 * _PT, 2)]}
    ]  # fmt: skip


def test_block_is_boxed_across_the_full_line_width():
    # Arrange
    aux = _rec("3bs", 1, 134.0, 600.0, ht=845.0, dp=0.0) + _rec(
        "3be", 1, 134.0, 560.0, ht=845.0, dp=0.0
    )

    # Act
    regions = build_noclaim(parse_noclaim_aux(aux))

    # Assert
    assert regions == [
        {"page": 1, "bbox": [134.0, 560.0, round(134 + 345 * _PT, 2), 600.0]}
    ]


def test_block_across_a_page_break_gets_one_box_per_page():
    # Arrange: the paper is 845pt tall (the ht field of a block mark)
    aux = _rec("1bs", 3, 134.0, 100.0, ht=845.0, dp=0.0) + _rec(
        "1be", 4, 134.0, 700.0, ht=845.0, dp=0.0
    )

    # Act
    regions = build_noclaim(parse_noclaim_aux(aux))

    # Assert
    right = round(134 + 345 * _PT, 2)
    assert regions == [
        {"page": 3, "bbox": [134.0, 0.0, right, 100.0]},
        {"page": 4, "bbox": [134.0, 700.0, right, round(845 * _PT, 2)]},
    ]


def test_a_mark_that_never_shipped_its_end_is_dropped():
    # Arrange
    aux = _rec("1s", 1, 200.0, 500.0) + _rec("2bs", 1, 134.0, 400.0)

    # Act
    regions = build_noclaim(parse_noclaim_aux(aux))

    # Assert
    assert regions == []


def test_claim_records_are_not_read_as_noclaim():
    # Arrange
    aux = (
        "\\v@claimpos{acc}{1s}{1}{100}{100}{0.0pt}{345.0pt}{8.4pt}{3.6pt}\n"
        "\\v@claimpos{acc}{1e}{1}{900}{100}{0.0pt}{345.0pt}{8.4pt}{3.6pt}\n"
    )

    # Act
    marked = parse_noclaim_aux(aux)

    # Assert
    assert marked == {}


# ---------------------------------------------------------------------------
# Compile: the shipped styles under pdflatex
# ---------------------------------------------------------------------------

_DOC = r"""\documentclass[preprint,12pt]{elsarticle}
\usepackage[T1]{fontenc}
\usepackage{lmodern}
\usepackage{lineno,xcolor,tcolorbox,siunitx,soul,refcount,hyperref}
\input{./00_shared/latex_styles/formatting}
\begin{document}
\begin{frontmatter}
\title{A test manuscript}
\author[1]{First Author}
\address[1]{Institute of Testing, 1234 Example Road, Postcode 3010, Country}
\begin{abstract}
We measured an accuracy of 87.5 on the held-out set.
\end{abstract}
\end{frontmatter}

\begin{wordcount}
\readwordcount{./missing_count.txt} words for the abstract
\end{wordcount}

The pruned graph has levels \noclaim{0, 1 or 2} and the cohort reached 42 subjects.
Prior work reported \noclaim{73\%} agreement between raters in a related study.
\end{document}
"""


def _texlive_sif():
    for candidate in (
        os.environ.get("STXW_TEXLIVE_APPTAINER_SIF"),
        str(Path.home() / ".scitex" / "writer" / "containers" / "texlive.sif"),
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def _runner(work: Path):
    if shutil.which("pdflatex"):
        return []
    sif = _texlive_sif()
    if sif and shutil.which("apptainer"):
        return ["apptainer", "exec", "--bind", f"{work}:{work}", "--pwd",
                str(work), sif]  # fmt: skip
    return None


def _compile(work: Path, marked: bool) -> Path:
    runner = _runner(work)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    if not shutil.which("pdftotext"):
        pytest.skip("poppler-utils not available")
    styles = work / "00_shared" / "latex_styles"
    styles.mkdir(parents=True)
    for name in ("formatting.tex", "title_scope.tex", "noclaim.tex", "sclaim.tex"):
        shutil.copy(_STYLES / name, styles / name)
    if not marked:
        # The same macros without position marks or the title-block patch.
        (styles / "noclaim.tex").write_text(
            "\\newcommand{\\noclaim}[1]{#1}\n"
            "\\newenvironment{noclaimblock}{\\par}{\\par}\n"
        )
    (work / "doc.tex").write_text(_DOC)
    for _ in range(2):
        subprocess.run(
            [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error",
             "doc.tex"],
            cwd=work, capture_output=True, text=True, timeout=180, check=True,
        )  # fmt: skip
    return work


def _words(work: Path) -> list:
    """``[(text, x0, y0, x1, y1)]`` in PDF points from the bottom-left corner."""
    subprocess.run(
        ["pdftotext", "-bbox", "doc.pdf", "words.html"], cwd=work, check=True
    )
    html = (work / "words.html").read_text(encoding="utf-8")
    height = float(re.search(r'<page width="[\d.]+" height="([\d.]+)"', html)[1])
    words = []
    for x0, top, x1, bottom, text in re.findall(
        r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)<',
        html,
    ):
        words.append(
            (text, float(x0), height - float(bottom), float(x1), height - float(top))
        )
    return words


def _inside(word, regions) -> bool:
    _text, x0, y0, x1, y1 = word
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return any(
        r["page"] == 1
        and r["bbox"][0] <= cx <= r["bbox"][2]
        and r["bbox"][1] <= cy <= r["bbox"][3]
        for r in regions
    )


@pytest.fixture(scope="module")
def marked(tmp_path_factory):
    work = _compile(tmp_path_factory.mktemp("noclaim_marked"), marked=True)
    out = work / "doc.pdf-anchors.json"
    assert main(["--aux", str(work / "doc.aux"), "--pdf", str(work / "doc.pdf"),
                 "--out", str(out), "--project-root", str(work)]) == 0  # fmt: skip
    return work, json.loads(out.read_text())["noclaim"], _words(work)


@pytest.fixture(scope="module")
def unmarked(tmp_path_factory):
    work = _compile(tmp_path_factory.mktemp("noclaim_unmarked"), marked=False)
    return _words(work)


@pytest.mark.parametrize("text", ["0,", "1", "2", "73%"])
def test_inline_noclaim_text_is_inside_a_region(marked, text):
    # Arrange
    _work, regions, words = marked

    # Act
    found = [w for w in words if w[0] == text and _inside(w, regions)]

    # Assert
    assert found, (text, regions)


@pytest.mark.parametrize("text", ["3010,", "1234", "Example"])
def test_author_affiliation_block_is_a_region(marked, text):
    # Arrange
    _work, regions, words = marked

    # Act
    found = [w for w in words if w[0] == text and _inside(w, regions)]

    # Assert
    assert found, (text, regions)


def test_word_count_line_is_a_region(marked):
    # Arrange
    _work, regions, words = marked

    # Act
    found = [w for w in words if w[0] == "abstract" and _inside(w, regions)]

    # Assert
    assert found, regions


@pytest.mark.parametrize("text", ["42", "87.5"])
def test_unmarked_results_stay_outside_every_region(marked, text):
    # Arrange
    _work, regions, words = marked

    # Act
    word = next(w for w in words if w[0] == text)

    # Assert
    assert not _inside(word, regions), (word, regions)


def test_marks_add_no_visual_change(marked, unmarked):
    # Arrange
    _work, _regions, words = marked

    # Act
    moved = [
        (a, b)
        for a, b in zip(words, unmarked)
        if a[0] != b[0] or any(abs(p - q) > 0.01 for p, q in zip(a[1:], b[1:]))
    ]

    # Assert
    assert len(words) == len(unmarked) and moved == []


# EOF
