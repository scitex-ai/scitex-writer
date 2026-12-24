#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test_figure_left_bar_compile.py

r"""A figure claim is marked by a bar left of the text column, not a frame.

The figure recorder (``_figure_anchors.RECORDER_TEX``) draws, for a graphic
whose label (or file stem) names a Clew claim, a thin vertical bar in the
claim's colour, ``\clewfigbarsep`` left of the text column's left edge and as
tall as the graphic. It also records the bar's centre line (``bar_x``) for
PDF readers, and wraps the graphic in the claim's tooltip.

A real compile, no mocks: ``clew_presentation.tex`` and a small manuscript
(line numbers on, three figures: one claimed by its label, one unclaimed, one
claimed by its file stem) are typeset three times by ``pdflatex``, as the
writer's compile does. The page is rasterised with ``pdftoppm`` and the
coloured pixels are located; the graphic's box comes from the recorder's own
``.aux`` records.

``pdflatex`` runs from PATH, else inside the writer's texlive SIF
(``$STXW_TEXLIVE_APPTAINER_SIF`` or ``~/.scitex/writer/containers/texlive.sif``)
via apptainer; skipped when neither exists.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

_REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_REPO / "scripts" / "python"))

from _figure_anchors import inject_recorder, parse_records  # noqa: E402

_STYLE = _REPO / "00_shared" / "latex_styles" / "clew_presentation.tex"
_DPI = 288
#: The text column's left edge (geometry left=40mm), in PDF points.
_TEXT_LEFT = 40 * 72 / 25.4
_MM = 72 / 25.4
_A4_WIDTH = 210 * _MM
_GREEN = (0x2D, 0xA4, 0x4E)
_AMBER = (0xD2, 0x99, 0x22)
#: Position tolerance (pt): a raster pixel at _DPI plus antialiasing.
_TOL = 0.75

_DOC = r"""\documentclass[%(cls)s]{article}
\pdfcompresslevel=0 \pdfobjcompresslevel=0
\usepackage[a4paper,left=40mm,right=40mm,top=30mm,bottom=30mm]{geometry}
\usepackage{graphicx}
\usepackage{xcolor}
\usepackage{lineno}
\usepackage{hyperref}
\IfFileExists{pdfcomment.sty}{\usepackage{pdfcomment}}{}
\input{clew_presentation.tex}
\makeatletter
\@namedef{clew@hex@figbar}{2DA44E}\@namedef{clew@status@figbar}{verified}
\@namedef{clew@hex@exampleimagec}{D29922}\@namedef{clew@status@exampleimagec}{suspect}
\makeatother
%(markers)s
%(extra)s
\pagestyle{empty}
\linenumbers
\begin{document}
Some text before the figures, long enough to be numbered as lines.
Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod.
\begin{figure}[h]
\centering
\includegraphics[width=0.6\linewidth]{example-image-a}
\caption{A figure claimed under its label.}\label{fig:bar}
\end{figure}
\begin{figure}[h]
\centering
\includegraphics[width=0.4\linewidth]{example-image-b}
\caption{A figure that is not a claim.}\label{fig:other}
\end{figure}
\begin{figure}[h]
\centering
\includegraphics[width=0.3\linewidth]{example-image-c}
\caption{A figure claimed under its file stem.}\label{fig:third}
\end{figure}
Some text after the figures.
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


class Page:
    """Page 1 of a compiled document: raster, graphic boxes, line numbers."""

    def __init__(self, work: Path):
        subprocess.run(["pdftoppm", "-r", str(_DPI), "-f", "1", "-l", "1",
                        "-singlefile", "doc.pdf", "page"], cwd=work, check=True)  # fmt: skip
        data = (work / "page.ppm").read_bytes()
        header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
        self.width, self.height = int(header.group(1)), int(header.group(2))
        self.pixels = data[header.end() :]
        self.records = parse_records((work / "doc.aux").read_text())
        self.page_height = self.height * 72 / _DPI
        self.pdf = (work / "doc.pdf").read_bytes()
        subprocess.run(["pdftotext", "-bbox", "-f", "1", "-l", "1", "doc.pdf",
                        "words.html"], cwd=work, check=True)  # fmt: skip
        self.words = re.findall(
            r'xMin="([\d.]+)" yMin="[\d.]+" xMax="([\d.]+)" yMax="[\d.]+">([^<]+)<',
            (work / "words.html").read_text(encoding="utf-8"),
        )

    def box(self, stem: str) -> list:
        """The recorded box of the graphic ``stem``, top-down: [x0, top, x1, bottom]."""
        record = next(r for r in self.records if r["file"] == stem)
        x0, y0, x1, y1 = record["bbox"]
        return [x0, self.page_height - y1, x1, self.page_height - y0]

    def record(self, stem: str) -> dict:
        return next(r for r in self.records if r["file"] == stem)

    def coloured(self, colour, x0, top, x1, bottom) -> list:
        """(x, y) in pt of pixels close to ``colour`` inside the region."""
        scale = _DPI / 72
        found = []
        for py in range(
            max(0, int(top * scale)), min(self.height, int(bottom * scale))
        ):
            for px in range(max(0, int(x0 * scale)), min(self.width, int(x1 * scale))):
                i = 3 * (py * self.width + px)
                rgb = self.pixels[i : i + 3]
                if sum(abs(a - b) for a, b in zip(rgb, colour)) < 90:
                    found.append((px / scale, py / scale))
        return found

    def number_right_edge(self) -> float:
        """Largest right edge (pt) of the line numbers left of the text."""
        return max(float(x1) for x0, x1, w in self.words
                   if w.strip().isdigit() and float(x1) < _TEXT_LEFT)  # fmt: skip


def _compile(work: Path, cls: str = "", extra: str = "", markers: bool = True,
             body: str | None = None):  # fmt: skip
    if not (shutil.which("pdftotext") and shutil.which("pdftoppm")):
        pytest.skip("poppler-utils not available")
    runner = _runner(work)
    if runner is None:
        pytest.skip("no pdflatex on PATH and no texlive SIF + apptainer")
    shutil.copy(_STYLE, work / "clew_presentation.tex")
    doc = _DOC % {"cls": cls, "extra": extra,
                  "markers": r"\clewpresmarkerstrue" if markers else ""}  # fmt: skip
    head, begin, own = doc.partition(r"\begin{document}")
    if body is not None:
        own = f"\n{body}\n\\end{{document}}\n"
    doc = head + begin + own
    (work / "doc.tex").write_text(inject_recorder(doc))
    for _ in range(3):
        subprocess.run(
            [*runner, "pdflatex", "-interaction=nonstopmode", "-halt-on-error", "doc.tex"],
            cwd=work, capture_output=True, text=True, timeout=180, check=True,
        )  # fmt: skip
    return Page(work)


@pytest.fixture(scope="module")
def page(tmp_path_factory):
    return _compile(tmp_path_factory.mktemp("leftbar"))


@pytest.fixture(scope="module")
def gutter_page(tmp_path_factory):
    return _compile(
        tmp_path_factory.mktemp("leftbar_gutter"),
        extra=r"\newdimen\clewfigbarsep \clewfigbarsep=6mm",
    )


def _bar(page: Page, stem: str, colour) -> tuple:
    """(left, right, covered height fraction) of the colour left of graphic ``stem``."""
    x0, top, x1, bottom = page.box(stem)
    pixels = page.coloured(colour, 0, top - 4, x0, bottom + 4)
    assert pixels, f"no bar left of {stem}"
    xs = [x for x, _ in pixels]
    rows = {round(y * _DPI / 72) for _, y in pixels}
    covered = len(rows) / ((bottom - top) * _DPI / 72)
    return min(xs), max(xs) + 72 / _DPI, covered


def test_claimed_figure_bar_ends_its_gap_left_of_the_text_column(page):
    # Arrange
    sep = 1.5 * _MM
    # Act
    left, right, covered = _bar(page, "example-image-a", _GREEN)
    # Assert
    assert abs(right - (_TEXT_LEFT - sep)) < _TOL


def test_claimed_figure_bar_is_as_wide_as_its_rule(page):
    # Arrange
    sep = 1.5 * _MM
    # Act
    left, right, covered = _bar(page, "example-image-a", _GREEN)
    # Assert
    assert abs(left - (_TEXT_LEFT - sep - 0.8)) < _TOL


def test_claimed_figure_bar_covers_the_graphic_height(page):
    # Arrange
    # Act
    left, right, covered = _bar(page, "example-image-a", _GREEN)
    # Assert
    assert covered > 0.97


def test_bar_spans_the_graphic_not_more(page):
    # Arrange
    x0, top, x1, bottom = page.box("example-image-a")
    # Act
    pixels = page.coloured(_GREEN, 0, 0, x0, page.page_height)
    ys = [y for _, y in pixels]
    # Assert
    assert top - _TOL <= min(ys) and max(ys) <= bottom + _TOL


def test_claimed_figure_has_no_frame(page):
    # Arrange
    x0, top, x1, bottom = page.box("example-image-a")
    # Act
    above = page.coloured(_GREEN, x0, top - 6, x1, top - 0.5)
    below = page.coloured(_GREEN, x0, bottom + 0.5, x1, bottom + 6)
    right = page.coloured(_GREEN, x1 + 0.5, top, x1 + 6, bottom)
    # Assert
    assert (above, below, right) == ([], [], [])


def test_figure_claimed_by_its_file_stem_has_a_bar_in_its_colour(page):
    # Arrange
    sep = 1.5 * _MM
    # Act
    left, right, covered = _bar(page, "example-image-c", _AMBER)
    # Assert
    assert abs(right - (_TEXT_LEFT - sep)) < _TOL and covered > 0.97


def test_unclaimed_figure_has_no_bar(page):
    # Arrange
    x0, top, x1, bottom = page.box("example-image-b")
    # Act
    marks = page.coloured(_GREEN, 0, top, x0, bottom) + page.coloured(
        _AMBER, 0, top, x0, bottom
    )
    # Assert
    assert marks == []


def test_bar_sits_between_the_line_numbers_and_the_text(page):
    # Arrange
    numbers = page.number_right_edge()
    # Act
    left, right, _ = _bar(page, "example-image-a", _GREEN)
    # Assert
    assert numbers < left and right < _TEXT_LEFT


def test_bar_does_not_change_the_recorded_graphic_box(page):
    # Arrange
    x0, top, x1, bottom = page.box("example-image-a")
    # Act
    width = x1 - x0
    text_width = _A4_WIDTH - 2 * _TEXT_LEFT
    # Assert
    assert abs(width - 0.6 * text_width) < 0.05


def test_recorded_bar_x_is_the_drawn_bar_centre(page):
    # Arrange
    left, right, _ = _bar(page, "example-image-a", _GREEN)
    # Act
    bar_x = page.record("example-image-a")["bar_x"]
    # Assert
    assert abs(bar_x - (left + right) / 2) < _TOL


def test_every_graphic_records_where_its_bar_goes(page):
    # Arrange
    stems = ("example-image-a", "example-image-b", "example-image-c")
    # Act
    bars = {stem: page.record(stem).get("bar_x") for stem in stems}
    # Assert
    assert all(abs(x - (_TEXT_LEFT - 1.5 * _MM - 0.4)) < 0.05 for x in bars.values())


def test_claimed_figure_carries_its_clew_destination(page):
    # Arrange
    # Act
    found = b"clew-fig:bar" in page.pdf or b"clew-fig\\072bar" in page.pdf
    # Assert
    assert found


def test_gutter_setting_moves_the_bar_into_the_line_number_column(gutter_page):
    # Arrange
    sep = 6 * _MM
    # Act
    left, right, covered = _bar(gutter_page, "example-image-a", _GREEN)
    # Assert
    assert abs(right - (_TEXT_LEFT - sep)) < _TOL and covered > 0.97


def test_no_bar_when_markers_are_off(tmp_path):
    # Arrange
    off = _compile(tmp_path, markers=False)
    x0, top, x1, bottom = off.box("example-image-a")
    # Act
    marks = off.coloured(_GREEN, 0, top, x0, bottom)
    # Assert
    assert marks == []


def test_two_column_figure_bar_is_left_of_its_own_column(tmp_path):
    # Arrange
    two = _compile(tmp_path, cls="twocolumn")
    x0, top, x1, bottom = two.box("example-image-a")
    text_width = _A4_WIDTH - 2 * _TEXT_LEFT
    column_two = _TEXT_LEFT + (text_width + 10) / 2  # article: \columnsep 10pt
    column_left = _TEXT_LEFT if x0 < column_two else column_two
    # Act
    left, right, _ = _bar(two, "example-image-a", _GREEN)
    # Assert
    assert abs(right - (column_left - 1.5 * _MM)) < _TOL


if __name__ == "__main__":
    sys.exit(pytest.main([os.path.abspath(__file__)]))


#: The credit icon, the footer icon, and a figure named through a macro.
_ICONS = r"""\makeatletter
\def\clew@iconpath{example-image-c}\def\ScitexWriterIcon{example-image-b}
\def\figdir{example-image}
\AtBeginDocument{\includegraphics[height=1em]{\clew@iconpath}%
  \includegraphics[height=1em]{\ScitexWriterIcon}%
  \includegraphics[height=1em]{\figdir}}
\makeatother"""


@pytest.fixture(scope="module")
def icon_page(tmp_path_factory):
    return _compile(
        tmp_path_factory.mktemp("leftbar_icons"),
        extra=_ICONS,
        body=r"\includegraphics[width=2cm]{example-image-a}",
    )


def test_icons_are_not_recorded_as_figures(icon_page):
    # Arrange
    icons = {"example-image-b", "example-image-c"}
    # Act
    recorded = {record["file"] for record in icon_page.records}
    # Assert
    assert not recorded & icons


def test_a_figure_named_by_a_macro_is_recorded_under_its_file(icon_page):
    # Arrange
    expected = ["example-image", "example-image-a"]
    # Act
    recorded = [record["file"] for record in icon_page.records]
    # Assert
    assert recorded == expected

