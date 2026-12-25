#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__word_paper.py

"""A Word manuscript becomes the writer's files, and says what it loses."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from _word_file import PICTURE, japanese_paper, paragraph, run, table, word_file

from scitex_writer.migration._word_paper import read_word_paper
from scitex_writer.migration._zip_files import ZipRefused


def _refusal(read, *arguments) -> ZipRefused:
    """What ``read`` refuses with."""
    try:
        read(*arguments)
    except ZipRefused as refused:
        return refused
    raise AssertionError("not refused")


@pytest.fixture
def paper(tmp_path):
    return read_word_paper(japanese_paper(), tmp_path)


def _results(tmp_path, *blocks):
    source = word_file(paragraph("T", "Title"), paragraph("Results", "Heading1"), *blocks)
    return read_word_paper(source, tmp_path)


def test_the_title_is_the_paragraph_with_the_title_style(paper):
    # Arrange
    expected = "睡眠と反応時間の関連：予備的研究"
    # Act
    title = paper.title
    # Assert
    assert title == expected


def test_a_japanese_name_keeps_its_space(paper):
    # Arrange
    expected = ["例示 一郎", "見本 二郎"]
    # Act
    names = paper.authors.names
    # Assert
    assert names == expected


def test_a_raised_number_ties_an_author_to_an_institution(paper):
    # Arrange
    expected = (
        "\\author[1]{例示 一郎}\n\\author[2]{見本 二郎}\n"
        "\\address[1]{架空大学 医学部}\n\\address[2]{見本病院}"
    )
    # Act
    tex = paper.authors.tex
    # Assert
    assert tex == expected


def test_the_abstract_is_the_part_below_its_heading(paper):
    # Arrange
    expected = "睡眠が短いほど反応は遅かった。"
    # Act
    abstract = paper.abstract
    # Assert
    assert abstract == expected


def test_the_sections_keep_their_order(paper):
    # Arrange
    expected = {
        "introduction": ["緒言"],
        "methods": ["方法"],
        "results": ["結果"],
        "discussion": ["考察"],
    }
    # Act
    headings = paper.sections.headings
    # Assert
    assert headings == expected


def test_a_greek_letter_and_a_minus_sign_survive(paper):
    # Arrange
    typed = "（ρ = −0.41、p < 0.05）"
    # Act
    results = paper.sections.texts["results"]
    # Assert
    assert typed in results


def test_a_bracketed_number_cites_its_reference(paper):
    # Arrange
    expected = r"睡眠は反応に影響する \citep{001-ref}。装置は簡便である \citep{002-ref}。"
    # Act
    introduction = paper.sections.texts["introduction"]
    # Assert
    assert expected in introduction


def test_a_reference_is_kept_as_it_was_typed(paper):
    # Arrange
    typed = "note = {見本 二郎. 装置（架空の文献）. 架空誌 2021; 2: 10-14.}"
    # Act
    bib = paper.bibliographies["references_of_the_paper.bib"]
    # Assert
    assert typed in bib


def test_a_table_keeps_its_cells_and_its_caption(paper):
    # Arrange
    expected = [
        r"\caption{睡眠と反応時間（平均 ± 標準偏差）}",
        r"\label{tab:1}",
        r"\begin{tabular}{lll}",
        r"  \toprule",
        r"   & 短い群 & 長い群 \\",
        r"  \midrule",
        r"  反応（ms） & 312 ± 20 & 287 ± 18 \\",
    ]
    # Act
    lines = paper.sections.texts["discussion"].splitlines()
    # Assert
    assert [line for line in lines if line in expected] == expected


def test_a_mention_of_a_table_follows_its_number(paper):
    # Arrange
    expected = r"表~\ref{tab:1} に値を示す。"
    # Act
    results = paper.sections.texts["results"]
    # Assert
    assert expected in results


def test_a_picture_comes_with_its_caption(tmp_path):
    # Arrange
    blocks = [paragraph(PICTURE), paragraph("Figure 1. Leaf length.")]
    # Act
    paper = _results(tmp_path, *blocks)
    # Assert
    assert (
        "{figures/word_picture_1.png}\n\\caption{Leaf length.}\n\\label{fig:1}"
        in paper.sections.texts["results"]
    )


def test_a_sentence_about_a_table_is_no_caption(tmp_path):
    # Arrange
    blocks = [paragraph("Table 1 shows the ages."), table(["a"], ["b"])]
    # Act
    paper = _results(tmp_path, *blocks)
    # Assert
    assert "Table 1 shows the ages." in paper.sections.texts["results"]


def test_signs_with_a_meaning_in_latex_are_printed(tmp_path):
    # Arrange
    typed = paragraph("50% of A&B cost $5 in a_b {x} #1")
    # Act
    paper = _results(tmp_path, typed)
    # Assert
    assert r"50\% of A\&B cost \$5 in a\_b \{x\} \#1" in paper.sections.texts["results"]


def test_italic_and_raised_text_keep_their_format(tmp_path):
    # Arrange
    typed = paragraph(
        run("p", "<w:i/>") + run(" per cm") + run("2", '<w:vertAlign w:val="superscript"/>')
    )
    # Act
    paper = _results(tmp_path, typed)
    # Assert
    assert r"\textit{p} per cm\textsuperscript{2}" in paper.sections.texts["results"]


def test_an_equation_is_written_in_latex(tmp_path):
    # Arrange
    part = "<m:r><m:t>{}</m:t></m:r>".format
    equation = (
        f"<m:oMath><m:f><m:num>{part('α')}</m:num><m:den>{part('2')}</m:den></m:f></m:oMath>"
    )
    # Act
    paper = _results(tmp_path, paragraph(run("So ") + equation))
    # Assert
    assert r"So $\frac{\alpha }{2}$" in paper.sections.texts["results"]


def test_a_reference_nobody_cites_is_still_printed(tmp_path):
    # Arrange
    blocks = [paragraph("Text."), paragraph("References", "Heading1"), paragraph("1. A paper.")]
    # Act
    paper = _results(tmp_path, *blocks)
    # Assert
    assert r"\nocite{001-ref}" in paper.sections.texts["results"]


def test_headings_without_a_style_are_found_by_their_words(tmp_path):
    # Arrange
    source = word_file(
        *map(paragraph, ("A study", "A. Author", "1. Introduction", "We ask.", "Methods", "We did."))
    )
    # Act
    paper = read_word_paper(source, tmp_path)
    # Assert
    assert list(paper.sections.headings) == ["introduction", "methods"]


def test_a_drawing_that_is_lost_is_named(tmp_path):
    # Arrange
    drawing = paragraph("<w:r><w:drawing/></w:r>")
    # Act
    paper = _results(tmp_path, paragraph("Text."), drawing)
    # Assert
    assert "word_drawings" in [note.code for note in paper.notes]


_RAISED = '<w:vertAlign w:val="superscript"/>'
_SIX = [paragraph("References", "Heading1")] + [
    paragraph(f"[{n}] Author {n}. Drug {n}.") for n in (1, 2, 4, 5, 6)
]


def test_a_number_cites_the_reference_with_this_number(tmp_path):
    # Arrange: reference 3 was deleted by hand
    blocks = [paragraph("Drug 4 kills mice [4]."), *_SIX]
    # Act
    paper = _results(tmp_path, *blocks)
    # Assert
    assert (
        r"mice \citep{004-ref}" in paper.sections.texts["results"]
        and "{004-ref,\n  note = {Author 4. Drug 4.}"
        in paper.bibliographies["references_of_the_paper.bib"]
    )


@pytest.mark.parametrize(
    "result",
    [
        "Median stay was 4 days, IQR [2, 5].",
        "The range [1-6] was wide.",
        "It was 3.1 (95% CI: [2, 4]).",
        "It was 4 [2, 5] days.",
        "四分位範囲 [2, 5] であった。",
    ],
)
def test_two_numbers_that_are_a_result_stay_numbers(tmp_path, result):
    # Arrange
    blocks = [paragraph(f"We know this [1]. {result}"), *_SIX]
    # Act
    paper = _results(tmp_path, *blocks)
    # Assert
    assert result.replace("%", r"\%") in paper.sections.texts["results"]


@pytest.mark.parametrize("letter", ["χ", "η", "Fe", "chi", "R"])
def test_a_raised_two_behind_a_symbol_is_a_power(tmp_path, letter):
    # Arrange
    typed = paragraph(run("As shown") + run("1", _RAISED) + run(f", {letter}") + run("2", _RAISED))
    # Act
    paper = _results(tmp_path, typed, *_SIX)
    # Assert
    assert letter + r"\textsuperscript{2}" in paper.sections.texts["results"]


def test_an_italic_letter_with_a_raised_two_is_a_power(tmp_path):
    # Arrange
    typed = paragraph(
        run("Shown") + run("1", _RAISED) + run(" by ") + run("R", "<w:i/>") + run("2", _RAISED)
    )
    # Act
    paper = _results(tmp_path, typed, *_SIX)
    # Assert
    assert r"\textsuperscript{2}" in paper.sections.texts["results"]


def test_the_author_gets_every_place_to_check(tmp_path):
    # Arrange
    blocks = [paragraph("Drug 4 kills mice [4]. Drug 5 is safe [5]. IQR [2, 5]."), *_SIX]
    # Act
    notes = {note.code: note.names for note in _results(tmp_path, *blocks).notes}
    # Assert
    assert (notes["citations_check"], notes["brackets_kept"]) == (
        "4 kills mice [4]; 5 is safe [5]",
        "safe [5]. IQR [2, 5]",
    )


def test_text_a_coauthor_moved_is_there_once_and_is_named(tmp_path):
    # Arrange
    moved = paragraph(
        run("We watched. ")
        + f"<w:moveFrom>{run('Two patients died. ')}</w:moveFrom>"
        + run("Then we stopped. ")
        + f"<w:moveTo>{run('Two patients died.')}</w:moveTo>"
    )
    # Act
    paper = _results(tmp_path, moved)
    # Assert
    assert (
        "We watched. Then we stopped. Two patients died." in paper.sections.texts["results"]
        and "word_changes" in [note.code for note in paper.notes]
    )


@pytest.mark.parametrize("data", [b"\xd0\xcf\x11\xe0 an old .doc", b"PK\x03\x04 broken"])
def test_a_file_word_cannot_have_made_is_refused(tmp_path, data):
    # Arrange
    source = io.BytesIO(data)
    # Act
    refused = _refusal(read_word_paper, source, tmp_path)
    # Assert
    assert refused.code == "word_broken"


def test_an_xml_file_that_defines_entities_is_refused(tmp_path):
    # Arrange
    import zipfile

    source = io.BytesIO()
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", '<!DOCTYPE d [<!ENTITY a "b">]><d>&a;</d>')
    # Act
    refused = _refusal(read_word_paper, source, tmp_path)
    # Assert
    assert refused.code == "word_broken"


def test_a_part_in_another_encoding_that_defines_entities_is_refused(tmp_path):
    # Arrange: whole and readable but for its encoding, which hides the words.
    import zipfile

    space = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    text = (
        '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE d [<!ENTITY a "b">]>'
        f'<w:document xmlns:w="{space}"><w:body><w:p><w:r><w:t>&a;</w:t></w:r>'
        "</w:p></w:body></w:document>"
    )
    source = io.BytesIO()
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("word/document.xml", text.encode("utf-16"))
    # Act
    refused = _refusal(read_word_paper, source, tmp_path)
    # Assert
    assert refused.code == "word_broken"


# EOF
