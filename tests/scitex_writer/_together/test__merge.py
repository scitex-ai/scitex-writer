"""An edit from outside, as single edits, and in a time that does not stop the server."""

import random

import pytest

from scitex_writer._together._merge import edits, plan, rebased


def applied(text, found):
    for i, j, new in found:
        text = text[:i] + new + text[j:]
    return text


def _alternating(lines):
    return "".join("x\n" if i % 2 else f"y{i}\n" for i in range(lines))


HARD = {
    "every second line changed": (
        "".join(f"{i}\n" for i in range(20_000)),
        "".join(f"{i}\n" if i % 2 else f"new {i}\n" for i in range(20_000)),
    ),
    "equal lines": ("x\n" * 3000, _alternating(6000)),
    "equal letters": ("a" * 1900, "ab" * 1000),
    "many equal pieces": (
        "".join(f"{i}\n" + "a" * 900 + "\n" for i in range(60)),
        "".join(f"{i}\n" + "ab" * 450 + "\n" for i in range(60)),
    ),
}


@pytest.mark.parametrize("name", HARD)
def test_no_text_holds_the_server_for_long(name, times_as_long):
    """1.9 times at most when measured, and 16 times or more without the limits of ``Compare``."""
    # Arrange
    old, new = HARD[name]
    # Act
    took = times_as_long(lambda: edits(old, new))
    # Assert
    assert took < 5


@pytest.mark.parametrize("name", HARD)
def test_a_text_that_is_too_hard_to_compare_still_arrives(name):
    # Arrange
    old, new = HARD[name]
    # Act
    found = edits(old, new)
    # Assert
    assert applied(old, found) == new


def test_edits_of_any_kind_lead_to_the_new_text():
    # Arrange
    chance = random.Random(5)
    texts = ["".join(chance.choices("ab\n", k=chance.randrange(30))) for _ in range(400)]
    pairs = list(zip(texts, texts[1:]))
    # Act
    wrong = [(a, b) for a, b in pairs if applied(a, edits(a, b)) != b]
    # Assert
    assert wrong == []


def test_two_changes_in_one_long_paragraph_are_both_kept():
    # Arrange
    before = "We measured sleep in mice. " * 60
    now = before.replace("We measured", "We then measured", 1)
    mine = before + "Typed meanwhile."
    # Act
    found = plan(before, now, mine).edits
    # Assert
    assert applied(mine, found) == now + "Typed meanwhile."


@pytest.mark.parametrize(
    "mine, rough",
    [("One.\n" + "\n" * 460 + "Two.\n", True), ("One.\n" + "\n" * 450 + "2.\n", False)],
)
def test_it_is_known_when_edits_are_only_roughly_placed(mine, rough):
    # Arrange
    before = "1.\n" + "\n" * 450 + "2.\n"
    now = before + "Outside.\n"
    # Act
    said = plan(before, now, mine).rough
    # Assert
    assert said is rough


def test_edits_find_their_places_after_more_was_typed():
    # Arrange
    found = plan("one two three", "one 2 three four", "one two three").edits
    # Act
    later = rebased(found, "one two three", "And one two, three")
    # Assert
    assert applied("And one two, three", later) == "And one 2, three four"


def _long_text(draw):
    return [
        f"{draw.choice('夜昼朝')}に{n % 97}匹が眠る。" * draw.randint(1, 9) + "\n"
        for n in range(1500)
    ]


@pytest.mark.parametrize("seed", range(12))
def test_a_long_text_with_changes_far_apart_becomes_the_new_one(seed):
    # Arrange
    draw = random.Random(seed)
    old = _long_text(draw)
    new = [*old[:3], "足した行。\n", *old[5:900], *old[:2], *old[900:], "終わり。"]
    text = "".join(old)
    # Act
    for i, j, words in edits(text, "".join(new)):
        text = text[:i] + words + text[j:]
    # Assert
    assert text == "".join(new)


def test_two_changes_far_apart_in_a_long_text_are_two_small_edits():
    # Arrange
    old = "".join(f"Sentence {n}.\n" for n in range(3000))
    # Act
    found = edits(old, "First.\n" + old + "Last.\n")
    # Assert
    assert [words for _i, _j, words in found] == ["Last.\n", "First.\n"]
