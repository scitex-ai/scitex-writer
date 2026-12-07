#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_clew_wave_extent_compile.py

r"""A claim's wavy underline stays under the claim's text.

ulem's ``\uwave`` widened every underlined stretch by half a wave period on
each side and laid the wave with page-aligned ``\leaders``, so under a value
like "687" the wave started late and ran about 2pt past the last digit, as if
it underlined the following space. ``clew_presentation.tex`` now draws the
marks with ``\clewUwave`` (centred ``\cleaders``, no widening).

A real compile, no mocks: ``clew_presentation.tex`` and a small manuscript
with several marked values are typeset by ``pdflatex``; ``pdftotext -bbox``
gives each value's glyph box and the page is rasterised with ``pdftoppm`` to
find where the green wave below each value starts and ends.

``pdflatex`` runs from PATH, else inside the writer's texlive SIF
(``$STXW_TEXLIVE_APPTAINER_SIF`` or ``~/.scitex/writer/containers/texlive.sif``)
via apptainer; skipped when neither exists.
"""

from __future__ import annotations

import html
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"
_DPI = 576
#: How far (pt) the wave may reach beyond its value's glyph box.
_TOLERANCE_PT = 0.3

_VALUES = {"a": "687", "b": "48", "c": "0.8973", "d": "5000", "e": "553.8"}

_DOC = r"""\documentclass{article}
\usepackage{xcolor}
\usepackage{hyperref}
\IfFileExists{pdfcomment.sty}{\usepackage{pdfcomment}}{}
\input{clew_presentation.tex}
\makeatletter
%(defs)s
\makeatother
\clewpresmarkerstrue
\pagestyle{empty}
\begin{document}
The two classifiers disagreed in correctness on a minority of test images:
\clewval{a} images were classified correctly only by the support-vector
machine, and \clewval{b} only by logistic regression. Accuracy reached
\clewval{c}, with \clewval{d} training images; $\chi^2 = $~\clewval{e}.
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
        return ["apptainer", "exec", "--bind", f"{work}:{work}", "--pwd",
                str(work), str(sif)]  # fmt: skip
    return None


def _definitions() -> str:
    lines = []
    for key, value in _VALUES.items():
        lines += [
            rf"\@namedef{{clew@val@{key}}}{{{value}}}",
            rf"\@namedef{{clew@hex@{key}}}{{2DA44E}}",
            rf"\@namedef{{clew@status@{key}}}{{verified}}",
        ]
    return "\n".join(lines)


def _word_boxes(work: Path) -> dict[str, tuple[float, float, float]]:
    """{word: (xMin, xMax, yMax)} in pt for each claim value on page 1."""
    subprocess.run(["pdftotext", "-bbox", "-f", "1", "-l", "1", "doc.pdf",
                    "bbox.html"], cwd=work, check=True)  # fmt: skip
    boxes = {}
    pattern = r'xMin="([\d.]+)" yMin="[\d.]+" xMax="([\d.]+)" yMax="([\d.]+)">([^<]+)<'
    text = (work / "bbox.html").read_text(encoding="utf-8")
    for x0, x1, y1, word in re.findall(pattern, text):
        word = html.unescape(word).rstrip(".,;")
        if word in _VALUES.values():
            boxes[word] = (float(x0), float(x1), float(y1))
    return boxes


def _raster(work: Path) -> tuple[int, int, bytes]:
    """(width, height, RGB bytes) of page 1 at ``_DPI``."""
    subprocess.run(["pdftoppm", "-r", str(_DPI), "-f", "1", "-l", "1",
                    "-singlefile", "doc.pdf", "page"], cwd=work, check=True)  # fmt: skip
    data = (work / "page.ppm").read_bytes()
    header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
    return int(header.group(1)), int(header.group(2)), data[header.end() :]


def _wave_span(raster, x0: float, x1: float, baseline: float):
    """(left, right) in pt of green pixels just below ``baseline``."""
    width, height, pixels = raster
    scale = _DPI / 72
    found = []
    for px in range(int((x0 - 4) * scale), int((x1 + 4) * scale)):
        for py in range(int(baseline * scale), int((baseline + 3.5) * scale)):
            i = 3 * (py * width + px)
            r, g, b = pixels[i], pixels[i + 1], pixels[i + 2]
            if g > r + 40 and g > b + 20:
                found.append(px / scale)
                break
    return (min(found), max(found)) if found else None


@pytest.fixture
def overshoots(tmp_path):
    """{value: (pt the wave starts before, pt it ends after, the glyphs)}."""
    if not (shutil.which("pdftotext") and shutil.which("pdftoppm")):
        pytest.skip("poppler-utils not available")
    runner = _runner(tmp_path)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, tmp_path / "clew_presentation.tex")
    (tmp_path / "doc.tex").write_text(_DOC % {"defs": _definitions()})
    subprocess.run(
        [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
        cwd=tmp_path, capture_output=True, text=True, timeout=180, check=True,
    )  # fmt: skip
    raster = _raster(tmp_path)
    result = {}
    for word, (x0, x1, baseline) in _word_boxes(tmp_path).items():
        span = _wave_span(raster, x0, x1, baseline)
        result[word] = None if span is None else (x0 - span[0], span[1] - x1)
    return result


def test_every_marked_value_has_a_wave(overshoots):
    # Arrange
    expected = set(_VALUES.values())
    # Act
    waved = {word for word, span in overshoots.items() if span is not None}
    # Assert
    assert waved == expected


def test_wave_does_not_run_past_the_value(overshoots):
    # Arrange
    spans = {w: s for w, s in overshoots.items() if s is not None}
    # Act
    past = {w: round(s[1], 2) for w, s in spans.items() if s[1] > _TOLERANCE_PT}
    # Assert
    assert past == {}


def test_wave_does_not_start_before_the_value(overshoots):
    # Arrange
    spans = {w: s for w, s in overshoots.items() if s is not None}
    # Act
    before = {w: round(s[0], 2) for w, s in spans.items() if s[0] > _TOLERANCE_PT}
    # Assert
    assert before == {}


if __name__ == "__main__":
    import sys

    sys.exit(pytest.main([os.path.abspath(__file__)]))
