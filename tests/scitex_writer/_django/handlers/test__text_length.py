"""How long a section is, without what is not printed."""

import pytest

from scitex_writer._django.handlers._text_length import length_of


@pytest.mark.parametrize(
    "text, words, characters",
    [
        ("", 0, 0),
        ("We measured sleep.", 3, 16),
        ("\\section{節}\n夜も測った。", 1, 6),
        ("% A remark.\nSleep", 1, 5),
        ("We saw 5\\% of \\cite{it} here", 5, 13),
    ],
)
def test_comments_and_commands_are_not_counted(text, words, characters):
    # Arrange
    expected = {"words": words, "characters": characters}
    # Act
    length = length_of(text)
    # Assert
    assert length == expected
