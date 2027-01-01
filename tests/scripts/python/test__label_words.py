"""The words LaTeX prints by itself, in the language the workspace names."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts/python"))

from _label_words import count_line, label_words  # noqa: E402

TEXT = "% \\begin{document} in a comment\n\\begin{document}\nx\n\\end{document}\n"


def _workspace(folder, language):
    if language is not None:
        (folder / ".writer-language").write_text(language + "\n")
    return folder


def test_a_japanese_version_has_japanese_words_for_table_and_figure(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path, "ja")
    # Act
    body = label_words(TEXT, workspace).split("\n\\begin{document}\n")[1]
    # Assert
    assert "\\def\\tablename{表}" in body and "\\def\\figurename{図}" in body


def test_the_titles_of_the_document_class_are_set_only_where_it_has_them(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path, "ja")
    # Act
    text = label_words(TEXT, workspace)
    # Assert
    assert "\\ifdefined\\abstracttitle\\abstracttitle{要旨}\\fi" in text


@pytest.mark.parametrize("language", [None, "fr"])
def test_every_other_paper_stays_as_it_is(tmp_path, language):
    # Arrange
    workspace = _workspace(tmp_path, language)
    # Act
    text = label_words(TEXT, workspace)
    # Assert
    assert text == TEXT


def test_a_second_time_adds_nothing(tmp_path):
    # Arrange
    workspace = _workspace(tmp_path, "ja")
    once = label_words(TEXT, workspace)
    # Act
    twice = label_words(once, workspace)
    # Assert
    assert twice == once


ENGLISH = (
    Path(__file__).resolve().parents[3] / "01_manuscript/contents/wordcount.tex"
).read_text()


@pytest.mark.parametrize(
    "language, line, japanese",
    [
        ("ja", ENGLISH, True),
        ("ja", "The author's own line.\n", False),
        ("fr", ENGLISH, False),
        (None, ENGLISH, False),
    ],
)
def test_the_counts_are_japanese_where_nobody_wrote_a_line(tmp_path, language, line, japanese):
    # Arrange
    counted = tmp_path / "01_manuscript/contents/wordcount.tex"
    counted.parent.mkdir(parents=True)
    counted.write_text(line)
    # Act
    count_line(_workspace(tmp_path, language))
    # Assert
    text = counted.read_text()
    assert ("abstract_count.txt} 字" in text, text == line) == (japanese, not japanese)


# EOF
