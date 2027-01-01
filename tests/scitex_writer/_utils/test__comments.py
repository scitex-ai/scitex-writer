"""Whose a comment is, and what everybody may say about it."""

import pytest

from scitex_writer._utils._comments import Comments, NotYours
from scitex_writer._utils._workspace_files import WorkspaceFiles

MARK = {
    "paper": "manuscript",
    "page": 1,
    "anchor": {"pdfX": 1, "pdfY": 2},
    "tool": "highlight",
    "category": "issue",
    "text": "Too short.",
}


@pytest.fixture
def comments(tmp_path):
    (tmp_path / "01_manuscript").mkdir()
    yield Comments(WorkspaceFiles(tmp_path))


@pytest.mark.parametrize(
    "act",
    [
        lambda comments, number: comments.edit(number, {"text": "Mine now."}, "bob"),
        lambda comments, number: comments.edit(
            number, {"text": "Mine now.", "status": "addressed"}, "bob"
        ),
        lambda comments, number: comments.remove(number, "bob"),
    ],
    ids=["words", "words with the state", "all"],
)
def test_the_words_of_somebody_else_are_not_touched(comments, act):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    # Act
    trying = lambda: act(comments, number)  # noqa: E731
    # Assert
    with pytest.raises(NotYours):
        trying()


def test_everybody_who_writes_can_say_that_it_is_done(comments):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    # Act
    changed = comments.edit(number, {"status": "addressed"}, "bob")
    # Assert
    assert (changed["status"], changed["by"]) == ("addressed", "ada")


def test_what_was_deleted_meanwhile_cannot_be_changed(comments):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    comments.remove(number, "ada")
    # Act
    trying = lambda: comments.edit(number, {"text": "x"}, "ada")  # noqa: E731
    # Assert
    with pytest.raises(LookupError):
        trying()


def test_everybody_who_may_write_answers(comments):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    # Act
    comments.edit(number, {"answer": "Longer now.", "status": "addressed"}, "bob", True)
    (answer,) = comments.all()[0]["answers"]
    # Assert
    assert (answer["by"], answer["agent"], answer["text"]) == ("bob", True, "Longer now.")


@pytest.mark.parametrize("words", ["", "  \n", 7])
def test_an_answer_without_words_is_none(comments, words):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    # Act
    # Assert
    with pytest.raises(ValueError):
        comments.edit(number, {"answer": words}, "bob")


def test_answers_of_others_outlive_the_comment(comments):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    comments.edit(number, {"answer": "Longer now."}, "bob")
    # Act
    comments.remove(number, "ada")
    (left,) = comments.all()
    # Assert
    assert (left["text"], [one["text"] for one in left["answers"]]) == ("", ["Longer now."])


def test_a_comment_only_its_writer_answered_is_gone(comments):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    comments.edit(number, {"answer": "Never mind."}, "ada")
    # Act
    comments.remove(number, "ada")
    # Assert
    assert comments.all() == []


@pytest.mark.parametrize(
    "said, kept",
    [
        ([("bob", "Yes."), ("bob", "Yes.")], 1),
        ([("bob", "Yes."), ("ada", "Yes.")], 2),
        ([("bob", "Yes."), ("ada", "Sure?"), ("bob", "Yes.")], 3),
    ],
    ids=["sent again", "two people", "said again later"],
)
def test_an_answer_sent_again_stands_there_once(comments, said, kept):
    # Arrange
    number = comments.add(MARK, "ada")["id"]
    # Act
    for by, words in said:
        comments.edit(number, {"answer": words}, by)
    # Assert
    assert len(comments.all()[0]["answers"]) == kept
