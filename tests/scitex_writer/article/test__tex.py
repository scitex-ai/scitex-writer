#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/article/test__tex.py

"""Article bundle + layout profile -> the scitex-article XeLaTeX document."""

from __future__ import annotations

import pytest

from scitex_writer.article import _tex
from scitex_writer.article._profile import resolve_profile

MAGAZINE_LAYOUT = [
    r"\begin{filecontents*}[overwrite]{scitex-article.cls}",
    r"\documentclass[a4paper,10pt,twocolumn]{scitex-article}",
    r"\geometry{top=24mm,bottom=20mm,left=17mm,right=17mm,columnsep=7mm",
    r"\stxarticlefonts{Noto Serif CJK JP}{Noto Sans CJK JP}",
    r"\stxarticleaccent{1F3A5F}",
    r"\stxarticleheadings{true}{true}",
    r"\stxarticlelabels{図}{表}{出典：}{注：}",
    r"\stxarticleheader{調査月報　2027年1月号（サンプル）}{2027年1月}{\thepage}",
    r"\section{雇用}",
    r"\section{生産と住宅}",
    r"\subsection*{先行き}",
    r"\begin{table*}[!b]",
    r"\begin{figure}[htbp]",
    r"\includegraphics[width=0.95\columnwidth]{figures/fig-01.png}",
    r"\stxarticlesource{静岡労働局",
    r"\stxarticlenote{前期は前月",
    r"\begin{itemize}",
    r"\textbf{減少}",
]

CLAIM_CITATIONS = [
    r"\stxclaim{F01}{1.10倍}",  # {{claim:F01}}: value + unit from the claim
    r"97.8\stxclaimref{F03}",  # [F03]: marker after a number the text prints
    r"\stxclaim{F04}{1,834}",  # a table cell's own text
    r"\stxclaim{F02}{2.4}",  # a table cell defaults to the display value
    r"\begin{stxarticleclaims}{根拠一覧}",
    r"\stxarticleclaim{F01}{有効求人倍率 2026年11月 1.10倍",
    "row id=jobs\\_ratio・column value",
]


@pytest.fixture()
def magazine() -> dict:
    return resolve_profile("magazine", builtin_only=True)


@pytest.fixture()
def paper() -> dict:
    return resolve_profile("paper", builtin_only=True)


def test_magazine_profile_gives_the_magazine_layout(bundle, magazine):
    # Arrange
    expected = MAGAZINE_LAYOUT
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_paper_profile_gives_one_column_with_column_floats(bundle, paper):
    # Arrange
    expected = [
        r"\documentclass[a4paper,11pt,onecolumn]{scitex-article}",
        r"\stxarticleheadings{true}{false}",
        r"\begin{table}[htbp]",
    ]
    # Act
    tex = _tex.build_tex(bundle, paper)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_full_width_floats_can_be_disallowed(bundle, magazine):
    # Arrange
    magazine["floats"]["full_width"] = False
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert r"\begin{table*}" not in tex


def test_class_is_embedded_before_documentclass(bundle, magazine):
    # Arrange
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert tex.index("filecontents*") < tex.index(r"\documentclass")


def test_every_claim_is_cited_per_number(bundle, magazine):
    # Arrange
    expected = CLAIM_CITATIONS
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_named_float_is_placed_where_named(bundle, magazine):
    # Arrange
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert tex.index(r"\begin{table*}") < tex.index(r"\section{生産と住宅}")


def test_unnamed_float_is_placed_after_the_last_section(bundle, magazine):
    # Arrange
    body = bundle["sections"][0]["body"]
    bundle["sections"][0]["body"] = body.replace("{{table:T1}}", "")
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert tex.index(r"\begin{table*}") > tex.index(r"\section{生産と住宅}")


def test_english_bundle_uses_the_profiles_english_labels(bundle, magazine):
    # Arrange
    bundle["lang"] = "en"
    bundle["issue"]["date"] = "2027-01-05"
    expected = [
        r"\stxarticleheader{調査月報　2027年1月号（サンプル）}{5 January 2027}",
        r"\stxarticlelabels{Figure}{Table}{Source: }{Note: }",
        r"\begin{stxarticleclaims}{Evidence}",
    ]
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert [line for line in expected if line not in tex] == []


def test_citation_style_comes_from_the_profile(bundle, magazine):
    # Arrange
    magazine["citations"] = {"marks": "bracket", "list": False}
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert (
        r"\stxarticleclaimmarks{bracket}" in tex,
        r"\stxarticleclaim{F01}" in tex,
    ) == (
        True,
        False,
    )


def test_running_header_can_be_turned_off(bundle, magazine):
    # Arrange
    magazine["running_header"]["enabled"] = False
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert r"\stxarticlenoheader" in tex


def test_header_template_text_is_escaped(bundle, magazine):
    # Arrange
    magazine["running_header"]["left"] = "50% {publication}"
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert r"\stxarticleheader{50\% 調査月報}" in tex


def test_latex_specials_are_escaped():
    # Arrange
    text = "50% & $1 #2 a_b {x} ~^\\"
    # Act
    escaped = _tex.escape(text)
    # Assert
    assert escaped == (
        r"50\% \& \$1 \#2 a\_b \{x\} \textasciitilde{}\textasciicircum{}\textbackslash{}"
    )


def test_bracketed_word_that_is_not_a_claim_stays_text(bundle, magazine):
    # Arrange
    bundle["sections"][0]["body"] = "見出し[注]と[F01]"
    # Act
    tex = _tex.build_tex(bundle, magazine)
    # Assert
    assert "見出し[注]と\\stxclaimref{F01}" in tex


def test_issue_month_is_written_in_japanese():
    # Arrange
    date = "2027-01"
    # Act
    shown = _tex.format_date(date, "ja")
    # Assert
    assert shown == "2027年1月"


# EOF
