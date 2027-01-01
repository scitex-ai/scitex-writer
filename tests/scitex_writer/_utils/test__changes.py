"""What is new since a text, and which step brought it."""

import pytest

from scitex_writer._utils._changes import Piece, trace


@pytest.mark.parametrize(
    "texts, pieces",
    [
        (["Same."], [("Same.", "same", None)]),
        (
            ["for 8 hours.", "for 10 hours."],
            [
                ("for ", "same", None),
                ("8 ", "gone", 1),
                ("10 ", "new", 1),
                ("hours.", "same", None),
            ],
        ),
        (
            ["照明を8時間つけた。", "照明を10時間つけた。"],
            [
                ("照明を", "same", None),
                ("8", "gone", 1),
                ("10", "new", 1),
                ("時間つけた。", "same", None),
            ],
        ),
        (
            ["One. ", "One. Two. ", "One. Two. Three. "],
            [("One. ", "same", None), ("Two. ", "new", 1), ("Three. ", "new", 2)],
        ),
        (["One.", "One. Two.", "One."], [("One.", "same", None)]),
        (["", "New."], [("New.", "new", 1)]),
        (["Old.", ""], [("Old.", "gone", 1)]),
    ],
    ids=["same", "word", "japanese", "two steps", "came and went", "from none", "to none"],
)
def test_the_pieces_say_what_is_new_and_from_which_step(texts, pieces):
    # Arrange
    base, *steps = texts
    # Act
    found = trace(base, steps)
    # Assert
    assert found == [Piece(*piece) for piece in pieces]


def test_the_pieces_give_both_texts_back():
    # Arrange
    texts = ["a b c\nd e f\n", "a x c\nd e\n", "x c\nd e g h\n", "x\nd c e g h\ni\n"]
    # Act
    pieces = trace(texts[0], texts[1:])
    # Assert
    before = "".join(p.text for p in pieces if p.kind != "new")
    now = "".join(p.text for p in pieces if p.kind != "gone")
    assert (before, now) == (texts[0], texts[-1])


def test_a_long_history_of_a_long_section_does_not_make_the_page_wait(times_as_long):
    # Arrange
    lines = [f"Sentence {n} says the same as the others.\n" for n in range(2000)]
    texts = ["".join(lines[: 1800 + n]).replace(f" {n} ", " new ") for n in range(200)]
    # Act: 0.8 to 1.1 times when measured, and 4.4 to 5.3 with the section as one piece.
    took = times_as_long(lambda: trace(texts[0], texts[1:]))
    # Assert
    assert took < 2.5


def test_a_long_japanese_paragraph_shows_only_the_words_that_are_new():
    # Arrange
    text = "".join(f"{n}番目のマウスは夜に長く眠った。" for n in range(300))
    # Act
    pieces = trace(text, ["まず、" + text[:-1] + "ようだ。"])
    # Assert
    assert [p.text for p in pieces if p.kind != "same"] == ["まず、", "ようだ"]
