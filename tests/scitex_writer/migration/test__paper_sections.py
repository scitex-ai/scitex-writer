#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/migration/test__paper_sections.py

"""Sections keep the order of the paper."""

from scitex_writer.migration._paper_sections import running_text, split_sections


def _sections(*headings) -> str:
    return "\n".join(f"\\section{{{h}}}\nText of {h}." for h in headings)


def test_each_section_goes_into_its_file():
    # Arrange
    text = _sections("Introduction", "Materials and Methods", "Results", "Conclusions")
    # Act
    found = split_sections(text).headings
    # Assert
    assert found == {
        "introduction": ["Introduction"],
        "methods": ["Materials and Methods"],
        "results": ["Results"],
        "discussion": ["Conclusions"],
    }


def test_methods_at_the_end_stay_behind_the_discussion():
    # Arrange
    text = _sections("Introduction", "Results", "Discussion", "Methods")
    # Act
    found = split_sections(text).headings["discussion"]
    # Assert
    assert found == ["Discussion", "Methods"]


def test_an_unknown_section_stays_behind_the_one_before_it():
    # Arrange
    text = _sections("Introduction", "Theory", "Methods")
    # Act
    placed = split_sections(text).placed
    # Assert
    assert placed == [("Theory", "introduction")]


def test_acknowledgments_go_behind_the_references():
    # Arrange
    text = _sections("Results") + "\n\\section*{Acknowledgements}\nThanks."
    # Act
    found = split_sections(text).headings["additional_info"]
    # Assert
    assert found == ["Acknowledgements"]


def test_text_before_the_first_section_is_kept():
    # Arrange
    text = "A short letter begins.\n" + _sections("Results")
    # Act
    found = split_sections(text).texts["introduction"]
    # Assert
    assert found == "A short letter begins."


def test_every_word_is_in_one_of_the_files():
    # Arrange
    text = _sections("Introduction", "Theory", "Results", "Funding", "Methods")
    # Act
    joined = " ".join(split_sections(text).texts.values())
    # Assert
    assert sorted(joined.split()) == sorted(text.split())


def test_title_page_commands_leave_the_text():
    # Arrange
    body = "\\maketitle\n\\section{A}\nText.\n\\bibliographystyle{x}\\bibliography{y}"
    # Act
    running = running_text(body, body, [])
    # Assert
    assert running == "\\section{A}\nText."


# EOF
