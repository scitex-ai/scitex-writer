#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/magazine/test__tex.py

"""Article bundle -> the scitex-magazine XeLaTeX document."""

from __future__ import annotations

from scitex_writer.magazine import _tex

LAYOUT = [
    r"\begin{filecontents*}[overwrite]{scitex-magazine.cls}",
    r"\documentclass{scitex-magazine}",
    r"\magazinecjkfonts{Noto Serif CJK JP}{Noto Sans CJK JP}",
    r"\magazinepublication{調査月報}",
    r"\magazineissue{2027年1月号（サンプル）}",
    r"\magazinedate{2027年1月}",
    r"\section{雇用}",
    r"\section{生産と住宅}",
    r"\subsection*{先行き}",
    r"\begin{table*}[!b]",
    r"\begin{figure}[tbp]",
    r"\includegraphics[width=0.95\columnwidth]{figures/fig-01.png}",
    r"\magazinesource{静岡労働局",
    r"\magazinenote{前期は前月",
    r"\begin{itemize}",
    r"\textbf{減少}",
]

CLAIM_CITATIONS = [
    r"\magclaim{F01}{1.10倍}",  # {{claim:F01}}: value + unit from the claim
    r"97.8\magclaimref{F03}",  # [F03]: marker after a number the text prints
    r"\magclaim{F04}{1,834}",  # a table cell's own text
    r"\magclaim{F02}{2.4}",  # a table cell defaults to the display value
    r"\begin{magazineclaims}{根拠一覧}",
    r"\magazineclaim{F01}{有効求人倍率 2026年11月 1.10倍",
    "row id=jobs\\_ratio・column value",
]


def test_document_has_the_magazine_layout(bundle):
    # Arrange
    expected = LAYOUT
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_class_is_embedded_before_documentclass(bundle):
    # Arrange
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert tex.index("filecontents*") < tex.index(r"\documentclass{scitex-magazine}")


def test_every_claim_is_cited_per_number(bundle):
    # Arrange
    expected = CLAIM_CITATIONS
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_named_float_is_placed_where_named(bundle):
    # Arrange
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert tex.index(r"\begin{table*}") < tex.index(r"\section{生産と住宅}")


def test_unnamed_float_is_placed_after_the_last_section(bundle):
    # Arrange
    body = bundle["sections"][0]["body"]
    bundle["sections"][0]["body"] = body.replace("{{table:T1}}", "")
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert tex.index(r"\begin{table*}") > tex.index(r"\section{生産と住宅}")


def test_english_bundle_uses_english_labels_and_style(bundle):
    # Arrange
    bundle["lang"] = "en"
    bundle["issue"]["date"] = "2027-01-05"
    bundle["style"] = {
        "claim_marks": "none",
        "claims_list": False,
        "fonts": {"serif": "IPAexMincho"},
    }
    expected = [
        r"\magazinedate{5 January 2027}",
        r"\renewcommand\figurename{Figure}",
        r"\magazineclaimmarks{none}",
        r"\magazinecjkfonts{IPAexMincho}{Noto Sans CJK JP}",
    ]
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_claims_list_can_be_turned_off(bundle):
    # Arrange
    bundle["style"] = {"claims_list": False}
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert r"\magazineclaim{F01}" not in tex


def test_latex_specials_are_escaped():
    # Arrange
    text = "50% & $1 #2 a_b {x} ~^\\"
    # Act
    escaped = _tex.escape(text)
    # Assert
    assert escaped == (
        r"50\% \& \$1 \#2 a\_b \{x\} \textasciitilde{}\textasciicircum{}\textbackslash{}"
    )


def test_bracketed_word_that_is_not_a_claim_stays_text(bundle):
    # Arrange
    bundle["sections"][0]["body"] = "見出し[注]と[F01]"
    # Act
    tex = _tex.build_tex(bundle)
    # Assert
    assert "見出し[注]と\\magclaimref{F01}" in tex


def test_issue_month_is_written_in_japanese():
    # Arrange
    date = "2027-01"
    # Act
    shown = _tex.format_date(date, "ja")
    # Assert
    assert shown == "2027年1月"


# EOF
