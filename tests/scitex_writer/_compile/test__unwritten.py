#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: tests/scitex_writer/_compile/test__unwritten.py

"""What nobody wrote stays out of the PDF; what somebody wrote stays in."""

from pathlib import Path

import pytest

from scitex_writer._compile import _unwritten as rule

REPO = Path(__file__).resolve().parents[3]
NO_INTERESTS = "The authors declare that they have no competing interests."


def document(*sections):
    body = "\n".join(sections)
    return f"\\begin{{document}}\n{body}\n\\end{{document}}\n"


def section(title, text):
    return f"\\section*{{{title}}}\n{text}\n"


def printed(text):
    """The document as LaTeX reads it."""
    return " ".join(rule.mask_comments(rule.leave_out(text)[0]).split())


def titles(text):
    return [left_out.title for left_out in rule.leave_out(text)[1]]


def test_a_paper_declares_nothing_for_its_author():
    # Arrange
    text = document(section("Declaration of Interests", NO_INTERESTS))
    # Act
    result = printed(text)
    # Assert
    assert "competing" not in result


def test_the_heading_goes_with_the_sample_sentence():
    # Arrange
    text = document(section("Declaration of Interests", NO_INTERESTS))
    # Act
    result = printed(text)
    # Assert
    assert result == r"\begin{document} \end{document}"


def test_the_left_out_section_is_named():
    # Arrange
    text = document(section("Declaration of Interests", NO_INTERESTS))
    # Act
    result = titles(text)
    # Assert
    assert result == ["Declaration of Interests"]


def test_the_file_to_write_in_is_named():
    # Arrange
    banner = "% ====\n% File: ./01_manuscript/contents/additional_info.tex\n% ====\n"
    text = document(banner + section("Declaration of Interests", NO_INTERESTS))
    # Act
    _, left_out = rule.leave_out(text)
    # Assert
    assert left_out[0].file == "01_manuscript/contents/additional_info.tex"


def test_one_changed_word_makes_it_the_authors():
    # Arrange
    own = NO_INTERESTS.replace("The authors", "We")
    text = document(section("Declaration of Interests", own))
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_the_keep_line_prints_a_sample_as_it_is():
    # Arrange
    text = document(
        section("Declaration of Interests", f"{rule.KEEP_LINE}\n{NO_INTERESTS}")
    )
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_the_note_about_the_keep_line_keeps_nothing():
    # Arrange
    note = f'%% To print one as it is, add the line "{rule.KEEP_LINE}".'
    text = document(section("Declaration of Interests", f"{note}\n{NO_INTERESTS}"))
    # Act
    result = titles(text)
    # Assert
    assert result == ["Declaration of Interests"]


def test_a_new_comment_does_not_make_a_sample_the_authors():
    # Arrange
    text = document(
        section("Declaration of Interests", f"% to do\n{NO_INTERESTS} % ask Ann")
    )
    # Act
    result = titles(text)
    # Assert
    assert result == ["Declaration of Interests"]


@pytest.mark.parametrize("text", ["", "% to do", "\\label{results}\n"])
def test_an_empty_section_of_the_template_is_left_out(text):
    # Arrange
    paper = document(section("Results", text))
    # Act
    result = titles(paper)
    # Assert
    assert result == ["Results"]


def test_an_empty_section_with_the_authors_own_heading_stays():
    # Arrange
    text = document(section("Our cohort", ""))
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_the_section_after_a_left_out_one_stays():
    # Arrange
    text = document(section("Results", ""), section("Discussion", "We found it."))
    # Act
    result = printed(text)
    # Assert
    assert r"\section*{Discussion} We found it." in result


def test_a_subsection_the_author_wrote_keeps_its_section():
    # Arrange
    text = document(section("Results", "\\subsection{Mice}\nThey ran."))
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_a_section_inside_a_macro_is_not_cut():
    # Arrange
    text = document("\\def\\late{%\n  \\section*{Results}%\n}", "\\late We found it.")
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_line_numbers_do_not_change():
    # Arrange
    text = document(
        section("Results", "\\label{results}\n\n"), section("Discussion", "Own.")
    )
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result.split("\n").index("Own.") == text.split("\n").index("Own.")


def test_a_page_break_after_a_left_out_section_stays():
    # Arrange
    text = document(section("Results", "\n\\clearpage"), section("Notes", "Own."))
    # Act
    result = printed(text)
    # Assert
    assert r"\clearpage" in result


@pytest.mark.parametrize("name", ["abstract", "keyword", "highlights"])
def test_an_empty_block_is_left_out(name):
    # Arrange
    text = document(f"\\begin{{{name}}}\n% to do\n\\end{{{name}}}")
    # Act
    result = printed(text)
    # Assert
    assert name not in result


def test_a_written_abstract_stays():
    # Arrange
    text = document("\\begin{abstract}\nWe ran.\n\\end{abstract}")
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_a_sample_journal_name_is_not_printed():
    # Arrange
    text = "\\journal{Journal Name Here}\n" + document("Own.")
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert "Journal Name Here" not in result


def test_references_without_a_citation_are_left_out():
    # Arrange
    text = document("Own.", "\\bibliographystyle{plain}\n\\bibliography{refs}")
    # Act
    result = printed(text)
    # Assert
    assert "bibliography" not in result


@pytest.mark.parametrize("call", [r"\cite{a}", r"\citep[p. 1]{a}", r"\nocite{*}"])
def test_references_stay_with_a_citation(call):
    # Arrange
    text = document(f"Own {call}.", "\\bibliography{refs}")
    # Act
    result = rule.leave_out(text)[0]
    # Assert
    assert result == text


def test_references_stay_with_a_citation_read_while_typesetting():
    # Arrange
    text = document("Own.", "\\bibliography{refs}")
    # Act
    result = rule.leave_out(text, r"As \cite{a} says.")[0]
    # Assert
    assert result == text


def test_a_macro_that_cites_counts_as_a_citation():
    # Arrange
    text = "\\newcommand{\\smith}{\\cite{smith}}\n" + document("Own \\smith.")
    # Act
    result = rule.uses_macro(text, ["cite"])
    # Assert
    assert result


def test_a_macro_that_is_only_defined_is_not_used():
    # Arrange
    text = "\\newcommand{\\smith}{\\cite{smith}}\n" + document("Own.")
    # Act
    result = rule.uses_macro(text, ["cite"])
    # Assert
    assert not result


@pytest.mark.parametrize(
    "path",
    [
        "01_manuscript/contents/abstract.tex",
        "01_manuscript/contents/introduction.tex",
        "01_manuscript/contents/methods.tex",
        "01_manuscript/contents/results.tex",
        "01_manuscript/contents/discussion.tex",
        "01_manuscript/contents/data_availability.tex",
        "01_manuscript/contents/additional_info.tex",
        "00_shared/keywords.tex",
        "02_supplementary/contents/methods.tex",
        "02_supplementary/contents/results.tex",
    ],
)
def test_every_text_of_this_releases_template_is_known(path):
    # Arrange: run scripts/maintenance/collect_template_texts.py when it fails.
    pieces = rule.sample_pieces((REPO / path).read_text(encoding="utf-8"))
    # Act
    unknown = [
        title for title, text in pieces if text and not rule.is_sample(title, text)
    ]
    # Assert
    assert (bool(pieces), unknown) == (True, [])


def example(folder, name="01_example_figure"):
    """A template's example figure in ``folder``."""
    source = REPO / "01_manuscript/contents/figures/caption_and_media" / f"{name}.tex"
    (folder / f"{name}.tex").write_text(source.read_text(encoding="utf-8"))
    return name


def test_an_untouched_figure_of_the_template_is_an_example(tmp_path):
    # Arrange
    name = example(tmp_path)
    # Act
    result = rule.example_figures(tmp_path)
    # Assert
    assert result == {name}


def test_a_figure_with_a_changed_caption_is_the_authors(tmp_path):
    # Arrange
    caption = tmp_path / f"{example(tmp_path)}.tex"
    caption.write_text(caption.read_text().replace("your figure title", "Mice"))
    # Act
    result = rule.example_figures(tmp_path)
    # Assert
    assert result == set()


@pytest.mark.parametrize("picture", ["01_example_figure.png", "01a_left.png", "01.jpg"])
def test_a_figure_with_a_picture_is_the_authors(tmp_path, picture):
    # Arrange
    example(tmp_path)
    (tmp_path / picture).write_bytes(b"a picture")
    # Act
    result = rule.example_figures(tmp_path)
    # Assert
    assert result == set()


def test_a_picture_of_another_figure_changes_nothing(tmp_path):
    # Arrange
    name = example(tmp_path)
    (tmp_path / "03_mice.png").write_bytes(b"a picture")
    # Act
    result = rule.example_figures(tmp_path)
    # Assert
    assert result == {name}


# EOF
