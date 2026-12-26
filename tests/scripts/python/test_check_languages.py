#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Test file for: check_languages.py

import json
import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent.parent.parent
sys.path.insert(0, str(ROOT_DIR / "scripts" / "python"))

import check_languages as cl  # noqa: E402

_TEXT = "01_manuscript/contents/results.tex"
_EN = (
    "\\section{Results}\nWe saw \\clewval{n_cats} cats~\\cite{doe}.\n\n"
    "The room had 21.5 degrees.\n"
)
_JA = (
    "\\section{結果}\n猫は \\clewval{n_cats} 匹いた~\\cite{doe}。\n\n"
    "部屋は 21.5 度であった。\n"
)


@pytest.fixture
def paper(tmp_path):
    for root, text in ((tmp_path, _EN), (tmp_path / "languages/ja", _JA)):
        (root / _TEXT).parent.mkdir(parents=True)
        (root / _TEXT).write_text(text, encoding="utf-8")
    config = "languages: {original: en, others: [ja]}\n"
    (tmp_path / "config.yaml").write_text(config, encoding="utf-8")
    return tmp_path


@pytest.fixture
def confirmed(paper):
    cl.confirm(paper, "ja", "all", "A. Doe", "person")
    return paper


def _messages(paper, level):
    return [m for found, _, m in cl.compare(paper, "ja") if found == level]


def _edit(root, old, new):
    path = root / _TEXT
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise ValueError(f"{old!r} is not in {path}")
    path.write_text(text.replace(old, new), encoding="utf-8")


def _confirmed_by(paper):
    pairs = json.loads((paper / "languages/ja/.pairs.json").read_text())
    return {(c["by"], c["kind"]) for c in pairs[_TEXT]}


def test_pairs_nobody_confirmed_are_named(paper):
    # Arrange
    # Act
    warnings = _messages(paper, "warning")
    # Assert
    assert warnings == ["not confirmed", "not confirmed"]


def test_pairs_nobody_confirmed_do_not_fail_the_check(paper):
    # Arrange
    # Act
    code = cl.main([str(paper)])
    # Assert
    assert code == 0


def test_confirmed_pairs_give_no_warning(confirmed):
    # Arrange
    # Act
    warnings = _messages(confirmed, "warning")
    # Assert
    assert warnings == []


@pytest.mark.parametrize(
    "side, old, new, expected",
    [
        ("", "The room", "The large room", "translation behind"),
        ("languages/ja", "部屋は", "広い部屋は", "original behind"),
    ],
)
def test_a_change_on_one_side_leaves_the_other_behind(
    confirmed, side, old, new, expected
):
    # Arrange
    _edit(confirmed / side, old, new)
    # Act
    warnings = _messages(confirmed, "warning")
    # Assert
    assert warnings == [expected]


def test_a_change_on_both_sides_asks_for_a_confirmation(confirmed):
    # Arrange
    _edit(confirmed, "The room", "The large room")
    _edit(confirmed / "languages/ja", "部屋は", "広い部屋は")
    # Act
    warnings = _messages(confirmed, "warning")
    # Assert
    assert warnings == ["not confirmed"]


def test_a_new_paragraph_leaves_the_other_pairs_confirmed(confirmed):
    # Arrange
    _edit(confirmed, "\n\nThe room", "\n\nIt rained.\n\nThe room")
    _edit(confirmed / "languages/ja", "\n\n部屋は", "\n\n雨が降った。\n\n部屋は")
    # Act
    passed = _messages(confirmed, "pass")
    # Assert
    assert passed == ["same", "same"]


@pytest.mark.parametrize(
    "old, new",
    [("\\clewval{n_cats}", "3"), ("~\\cite{doe}", ""), ("n_cats", "n_dogs")],
)
def test_a_lost_or_changed_command_fails_the_check(paper, old, new):
    # Arrange
    _edit(paper / "languages/ja", old, new)
    # Act
    code = cl.main([str(paper)])
    # Assert
    assert code == 1


def test_a_number_the_translation_lacks_is_named(paper):
    # Arrange
    _edit(paper / "languages/ja", "21.5", "12.5")
    # Act
    warnings = _messages(paper, "warning")
    # Assert
    assert "numbers not in ja: ['21.5']" in warnings


def test_another_number_of_paragraphs_names_the_section(paper):
    # Arrange
    _edit(paper / "languages/ja", "\n\n部屋は", "部屋は")
    # Act
    errors = _messages(paper, "error")
    # Assert
    assert errors == [
        "2 paragraphs in the original, 1 in ja: \\section{Results} We saw \\clewval{n_cats} cats~\\cite{doe}."
    ]


def test_another_number_of_headings_is_an_error(paper):
    # Arrange
    _edit(paper, "\n\nThe room", "\n\n\\subsection{Room}\nThe room")
    # Act
    errors = _messages(paper, "error")
    # Assert
    assert errors == ["2 headings in the original, 1 in ja: not compared"]


def test_comments_and_line_breaks_are_no_change(confirmed):
    # Arrange
    _edit(confirmed, "The room had", "% a note\nThe room\nhad")
    _edit(confirmed / "languages/ja", "部屋は 21.5", "部屋は %\n 21.5")
    # Act
    warnings = _messages(confirmed, "warning")
    # Assert
    assert warnings == []


def test_an_escaped_percent_sign_is_text():
    # Arrange
    text = "95\\% of cats\nslept"
    # Act
    cleaned = cl.clean(text)
    # Assert
    assert cleaned == text


def test_digits_in_a_file_argument_are_no_numbers():
    # Arrange
    text = "\\readwordcount{./01_manuscript/count.txt} words, 7 cats"
    # Act
    found = cl.numbers(text)
    # Assert
    assert found == {"7": 1}


def test_an_agent_does_not_replace_a_person(confirmed):
    # Arrange
    cl.confirm(confirmed, "ja", "all", "helper", "agent")
    # Act
    by = _confirmed_by(confirmed)
    # Assert
    assert by == {("A. Doe", "person")}


def test_a_person_replaces_an_agent(paper):
    # Arrange
    cl.confirm(paper, "ja", "all", "helper", "agent")
    cl.confirm(paper, "ja", _TEXT, "A. Doe", "person")
    # Act
    by = _confirmed_by(paper)
    # Assert
    assert by == {("A. Doe", "person")}


def test_a_text_with_an_error_cannot_be_confirmed(paper):
    # Arrange
    _edit(paper / "languages/ja", "\\clewval{n_cats}", "3")
    # Act
    # Assert
    with pytest.raises(SystemExit, match="not confirmed"):
        cl.confirm(paper, "ja", "all", "A. Doe", "person")


def test_a_text_without_translation_is_named(paper):
    # Arrange
    (paper / "01_manuscript/contents/methods.tex").write_text("We looked.\n")
    # Act
    warnings = _messages(paper, "warning")
    # Assert
    assert "no text in ja: the original is used" in warnings


def test_a_translation_without_original_is_an_error(paper):
    # Arrange
    extra = paper / "languages/ja/01_manuscript/contents/extra.tex"
    extra.write_text("余分。\n", encoding="utf-8")
    # Act
    errors = _messages(paper, "error")
    # Assert
    assert errors == ["only in ja: the original has no such file"]


def test_a_named_language_without_a_folder_fails(paper):
    # Arrange
    (paper / "config.yaml").write_text("languages: {others: [fr]}\n")
    # Act
    code = cl.main([str(paper)])
    # Assert
    assert code == 1


def test_a_paper_in_one_language_passes(tmp_path):
    # Arrange
    # Act
    code = cl.main([str(tmp_path)])
    # Assert
    assert code == 0


@pytest.mark.parametrize(
    "command", ["vclaim", "eqref", "cref", "Cref", "autoref", "pageref", "nameref"]
)
def test_another_name_in_any_value_or_reference_command_is_an_error(paper, command):
    # Arrange
    _edit(paper, "The room", f"\\{command}{{fig:1}} The room")
    _edit(paper / "languages/ja", "部屋は", f"\\{command}{{fig:2}} 部屋は")
    # Act
    errors = _messages(paper, "error")
    # Assert
    assert errors == [
        f"only in the original: ['\\\\{command}{{fig:1}}']; "
        f"only in ja: ['\\\\{command}{{fig:2}}']"
    ]


@pytest.mark.parametrize("command", ["vclaim", "eqref", "cref", "autoref"])
def test_digits_in_the_name_of_a_claim_or_reference_are_no_numbers(command):
    # Arrange
    text = f"\\{command}{{fig:1}} shows 7 cats"
    # Act
    found = cl.numbers(text)
    # Assert
    assert found == {"7": 1}


@pytest.mark.parametrize("name", ["../en", "/etc", "ja/..", "Japanese", "", "."])
def test_only_a_code_names_a_language(paper, name):
    # Arrange
    # Act
    # Assert
    with pytest.raises(SystemExit, match="a language is named by its code"):
        cl.main([str(paper), "--language", name])


def test_a_language_in_the_config_is_named_by_its_code(paper):
    # Arrange
    (paper / "config.yaml").write_text("languages: {others: [../../etc]}\n")
    # Act
    # Assert
    with pytest.raises(SystemExit, match="a language is named by its code"):
        cl.main([str(paper)])


@pytest.mark.parametrize("code", ["ja", "pt-BR", "zh-Hans", "zh-Hant-TW", "es-419"])
def test_a_language_code_is_accepted(code):
    # Arrange
    # Act
    accepted = cl.language_code(code)
    # Assert
    assert accepted == code


def test_norwegian_read_as_false_by_yaml_gets_a_hint(paper):
    # Arrange
    (paper / "config.yaml").write_text("languages: {others: [no]}\n")
    # Act
    # Assert
    with pytest.raises(SystemExit, match='write "no"'):
        cl.main([str(paper)])


def test_the_text_of_a_hyperref_may_differ():
    # Arrange
    text = "\\hyperref[sec:a]{the section}"
    # Act
    found = cl.commands(text)
    # Assert
    assert not found


def test_the_writers_counting_commands_are_no_citations():
    # Arrange
    text = "\\scitextabletotalnoun{table}{tables} and \\scitextabletotal{}"
    # Act
    found = cl.commands(text)
    # Assert
    assert not found


@pytest.mark.parametrize("command", ["cite", "citep", "Citet", "textcite", "parencite"])
def test_every_citation_command_is_compared(command):
    # Arrange
    text = f"\\{command}[p.~3]{{doe, roe}}"
    # Act
    found = cl.commands(text)
    # Assert
    assert found == {f"\\{command}{{doe,roe}}": 1}
