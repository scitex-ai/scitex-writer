#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scripts/python/test__printed_text.py

"""What each piece of LaTeX counts as, in printed characters.

Every number was worked out by hand; the comment beside it says how.
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts" / "python"))

from _printed_text import printed_text  # noqa: E402

VALUES = {"auc": {"nature": "0.91"}, "n": {"clew": "1,024"}}
MACROS = {"method": ("SciTeX", None), "strong": (r"\textbf{#1}", None)}

CASES = [
    ("本研究では、AI を使った。", 13),  # 6 + 2 + 5
    ("本研究\nでは。", 6),  # a line break is nothing
    ("甲　乙 丙~丁", 4),  # no space of any width
    ("効果% 見えない\nあり。", 5),
    (r"先行研究\cite{Doe2020,Roe2021}と比べた。", 9),  # 4 + 0 + 5
    (r"先行研究 \citep[see][p.~3]{Doe2020}。", 5),
    (r"図\ref{fig:a}に示す。", 6),  # 1 + 1 + 4
    (r"式\eqref{eq:a}より", 6),  # 1 + (1) + 2
    (r"\section{はじめに}\label{sec:intro}本文。", 7),  # 4 + 3
    (r"約 3.5\% 増えた（$p < 0.05$）。", 17),  # 1 + 4 + 3 + 1 + 6 + 2
    (r"$\alpha = \frac{1}{2}\sin x$", 8),  # α = 1 2 s i n x
    (r"\begin{equation}\label{e}\left. a^{2} \right|\end{equation}次", 4),  # a 2 | 次
    (r"正解率は\vclaim{auc}。", 9),  # 4 + 4 + 1
    (r"正解率は\vclaim[apa]{unknown}。", 6),  # an unknown value is 1
    (r"\clewval{n}件", 6),
    (r"\sclaim{s1}{auc,fig:a}{高い。}", 3),
    (r"\method{}を使う。", 10),  # 6 + 4
    (r"\strong{強い}語", 3),
    (r"\newcommand{\x}{五文字だけ}\x{}と\x", 11),  # 5 + 1 + 5
    (
        r"\begin{figure}[ht]\includegraphics[width=1cm]{a.png}"
        r"\caption[short]{概要。}\label{fig:a}\end{figure}",
        3,
    ),
    (
        r"\begin{table}\caption{表題}\begin{tabular}{ll}甲 & 乙\\\end{tabular}"
        r"\end{table}",
        2,
    ),
    (r"結果\footnote{注である。}", 7),  # 2 + 5
    (r"\begin{itemize}\item[一] 甲\item 乙\end{itemize}", 3),
    (r"甲\\[2mm]乙\vspace*{1em}\hspace{2cm}\vskip 1em plus 2pt丙", 3),
    (r"\textbf{太}\textcolor[RGB]{1,2,3}{赤}\href{https://a.b}{文}", 3),
    (r"\verb|a_b|と", 4),
    ("𠮷野", 2),  # a letter beyond the basic plane is one
    ("か\u3099", 1),  # が written as two code points
    (r"``引用''---\ldots", 6),  # “ 引 用 ” — …
    (r"\iffalse 隠す \fi 見", 1),
    ("", 0),
]


@pytest.mark.parametrize("text, expected", CASES)
def test_characters_worked_out_by_hand(text, expected):
    # Arrange
    macros, values = MACROS, VALUES
    # Act
    printed = printed_text(text, macros, values)
    # Assert
    assert len(printed) == expected, printed


# EOF
