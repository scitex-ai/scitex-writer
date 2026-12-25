#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_mcp/handlers/test__tables.py

"""A table keeps every cell on its way from LaTeX to CSV and back."""

import csv

import pytest

from scitex_writer._mcp.handlers._tables import csv_to_latex, latex_to_csv

_BOOKTABS = r"""\begin{table}
\begin{tabular}{@{}lrr@{}}
\toprule
\textbf{Group} & N & Deaths \\
\midrule
Placebo & 40 & 1 \\
Drug low & 41 & 3 \\[2pt]
\cmidrule(lr){2-3}
Drug high, 5\% & 39 & 9 \\ % a comment & more
\bottomrule
\end{tabular}
\end{table}
"""


def _as_csv(tmp_path, latex):
    (tmp_path / "t.tex").write_text(latex, encoding="utf-8")
    answer = latex_to_csv(str(tmp_path / "t.tex"), str(tmp_path / "t.csv"))
    with open(tmp_path / "t.csv", encoding="utf-8", newline="") as stream:
        return answer, list(csv.reader(stream))


def test_header_and_every_row_arrive(tmp_path):
    # Arrange
    latex = _BOOKTABS
    # Act
    _, rows = _as_csv(tmp_path, latex)
    # Assert
    assert rows == [
        ["Group", "N", "Deaths"],
        ["Placebo", "40", "1"],
        ["Drug low", "41", "3"],
        ["Drug high, 5%", "39", "9"],
    ]


def test_the_answer_counts_the_rows_and_names_the_columns(tmp_path):
    # Arrange
    latex = _BOOKTABS
    # Act
    answer, _ = _as_csv(tmp_path, latex)
    # Assert
    assert (answer["rows"], answer["columns"]) == (3, ["Group", "N", "Deaths"])


@pytest.mark.parametrize(
    "row, cells",
    [
        (r"\multicolumn{2}{c}{Both} & 3", ["Both", "", "3"]),
        (r"\rowcolor{lightgray} a & b & c", ["a", "b", "c"]),
        (r"R \& D & b & c", ["R & D", "b", "c"]),
        (r"\hline a & b", ["a", "b", ""]),
    ],
)
def test_a_row_keeps_its_cells(tmp_path, row, cells):
    # Arrange
    latex = rf"\begin{{tabular}}{{lll}} x & y & z \\ \hline {row} \\ \end{{tabular}}"
    # Act
    _, rows = _as_csv(tmp_path, latex)
    # Assert
    assert rows[1] == cells


@pytest.mark.parametrize(
    "cell, printed",
    [
        ("5% lower", r"5\% lower"),
        ("R&D_1", r"R\&D\_1"),
        ("007", "007"),
        ("$p<0.05$, 5%", r"$p<0.05$, 5\%"),
        ("", "--"),
    ],
)
def test_a_cell_is_printed_as_it_is_written(tmp_path, cell, printed):
    # Arrange
    (tmp_path / "t.csv").write_text(f'Change %,N\n"{cell}",9\n', encoding="utf-8")
    # Act
    latex = csv_to_latex(str(tmp_path / "t.csv"))["latex_content"]
    # Assert
    assert f"{printed} & 9 \\\\" in latex and r"\textbf{Change \%}" in latex


# EOF
