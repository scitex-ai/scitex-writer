"""Render the default and opt-in float layout through the manuscript compiler."""

import re
import subprocess
import sys

import pytest

from tests.integration.test_end_headings import (
    ROOT,
    _end_block,
    _figure_list,
    _pages_of,
    _table_list,
)
from tests.integration.test_end_headings import pytestmark as requires_latex

pytestmark = requires_latex


@pytest.fixture(
    params=[
        ("default", ""),
        ("inline", ""),
        ("inline", r"\iffalse \iftrue \scitexfig{01}\fi\fi"),
        ("inline", r"\iftrue Text.\else \scitexfig{01}\fi"),
        (
            "inline",
            "\\iftrue \\newif% declaration\n\\ifdraft\\else \\scitexfig{01}\\fi",
        ),
        ("inline", r"\iffalse Text.\else \scitexfig{01}\fi"),
    ],
    ids=[
        "default",
        "inline",
        "inactive-nested",
        "inactive-else",
        "inactive-else-after-newif",
        "active-else",
    ],
)
def float_placement_pdf(request, tmp_path):
    layout, manual = request.param
    options = ["--float-placement", "inline"] if layout == "inline" else []
    _figure_list(tmp_path)
    _table_list(tmp_path)
    contents = tmp_path / "01_manuscript/contents"
    table = r"\begin{table}[htbp]\caption{TABLE-ROW}\label{tab:counts}\end{table}"
    for path in ("01_demo.tex", "_placeable/01.tex"):
        (contents / "tables/compiled" / path).write_text(table + "\n")
    (contents / "introduction.tex").write_text(
        "See Figure~\\ref{fig:01_Test} and Table~\\ref{tab:counts}.\n\n"
        "See Table~\\ref{tab:counts} again.\n"
        f"\n{manual}\n"
    )
    base = tmp_path / "01_manuscript/base.tex"
    source = (
        r"""\documentclass{article}
\usepackage{graphicx,hyperref}
\newenvironment{frontmatter}{}{}
\newcommand{\scitexfig}[1]{\expandafter\gdef\csname scitexfigplaced@#1\endcsname{}%
\input{./01_manuscript/contents/figures/compiled/_placeable/#1}}
\newcommand{\scitextab}[1]{\expandafter\gdef\csname scitextabplaced@#1\endcsname{}%
\input{./01_manuscript/contents/tables/compiled/_placeable/#1}}
\renewcommand{\bibliography}[1]{}
\begin{document}
\begin{frontmatter}
In brief, see Table~\ref{tab:counts}.
\end{frontmatter}

\input{./01_manuscript/contents/introduction}
\bibliography{unused}
"""
        + _end_block("tables")
        + "\n"
        + _end_block("figures")
        + "\n\\end{document}\n"
    )
    base.write_text(source)

    subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts/python/compile_tex_structure.py"),
            str(base),
            "t.tex",
            *options,
        ],
        cwd=tmp_path,
        check=True,
    )
    _pages_of(tmp_path)
    return layout, "\n".join(_pages_of(tmp_path)), base.read_text(), source


def test_float_placement_keeps_manuscript_source(float_placement_pdf):
    # Arrange
    _, _, source, original = float_placement_pdf
    # Act
    unchanged = source == original
    # Assert
    assert unchanged


def test_float_placement_resolves_references(float_placement_pdf):
    # Arrange
    _, printed, _, _ = float_placement_pdf
    # Act
    resolved = "See Figure 1 and Table 1." in printed
    # Assert
    assert resolved


def test_float_placement_prints_each_item_once(float_placement_pdf):
    # Arrange
    _, printed, _, _ = float_placement_pdf
    # Act
    counts = printed.count("A title."), printed.count("TABLE-ROW")
    # Assert
    assert counts == (1, 1)


def test_float_placement_prints_end_headings_only_for_remaining_items(
    float_placement_pdf,
):
    # Arrange
    layout, printed, _, _ = float_placement_pdf
    expected = ["Tables", "Figures"] if layout == "default" else []
    # Act
    headings = re.findall(r"^[ \t]*(Figures|Tables)[ \t]*$", printed, re.MULTILINE)
    # Assert
    assert headings == expected
