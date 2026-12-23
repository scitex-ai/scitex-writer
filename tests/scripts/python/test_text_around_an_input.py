"""What stands beside an \\input on its line survives when the files are joined."""

import sys
from pathlib import Path

import pytest

ENGINE = Path(__file__).resolve().parents[3] / "scripts/python"


@pytest.fixture
def join(tmp_path):
    """join(line) -> the joined text of a document holding this line; a.tex, b.tex exist."""
    sys.path.insert(0, str(ENGINE))
    from _expand_inputs import expand_inputs

    folder = tmp_path / "paper" / "01_manuscript"
    folder.mkdir(parents=True)
    (folder / "a.tex").write_text("TEXT-A\n")
    (folder / "b.tex").write_text("TEXT-B\n")

    def run(line):
        (folder / "base.tex").write_text(f"{line}\nEND\n")
        return expand_inputs(folder / "base.tex")

    yield run
    sys.path.remove(str(ENGINE))


def _order(text, *parts):
    places = [text.find(p) for p in parts]
    return -1 not in places and places == sorted(places)


def test_a_guard_around_the_input_is_kept(join):
    # Arrange
    line = r"\ifcsname placed@1\endcsname\else\csname heading\endcsname\input{a}\fi"
    # Act
    text = join(line)
    # Assert
    assert _order(text, r"\else\csname heading\endcsname", "TEXT-A", r"\fi", "END")


def test_a_second_input_on_the_line_is_read(join):
    # Arrange
    line = r"\input{a}\input{b}"
    # Act
    text = join(line)
    # Assert
    assert _order(text, "TEXT-A", "TEXT-B", "END")


def test_an_input_behind_a_percent_sign_is_not_read(join):
    # Arrange
    line = r"shown % \input{a}"
    # Act
    text = join(line)
    # Assert
    assert "TEXT-A" not in text and "shown" in text


def test_an_escaped_percent_sign_is_no_comment(join):
    # Arrange
    line = r"5\% \input{a}"
    # Act
    text = join(line)
    # Assert
    assert _order(text, r"5\%", "TEXT-A", "END")


def test_an_input_alone_on_its_line_leaves_no_trace(join):
    # Arrange
    line = r"  \input{a}"
    # Act
    text = join(line)
    # Assert
    assert "TEXT-A" in text and r"\input" not in text
