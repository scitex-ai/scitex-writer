"""Who is editing a file: one hold per file, which ends by time alone.

Real folders and real git; the time is handed in.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor

import pytest

from scitex_writer._utils import _in_use
from scitex_writer._utils._in_use import InUse, look, release, take

NAME = "01_manuscript/contents/introduction.tex"
NOW = 1_800_000_000.0


@pytest.fixture
def paper(tmp_path):
    root = tmp_path.resolve() / "paper"
    root.mkdir()
    return root


def seal(text):
    """Stands for the server's own signature."""
    return f"sealed:{len(text)}:{text[::-1]}"


def stored(paper):
    """The one file that keeps the hold."""
    (path,) = (paper / _in_use.FOLDER).glob("*.json")
    return path


def refused(paper, holder, **options):
    try:
        take(paper, NAME, holder, now=NOW + 10, **options)
    except InUse as in_use:
        return in_use
    return None


def test_a_free_file_has_no_hold(paper):
    # Arrange
    name = NAME
    # Act
    hold = look(paper, name, now=NOW)
    # Assert
    assert hold is None


def test_looking_writes_nothing(paper):
    # Arrange
    name = NAME
    # Act
    look(paper, name, now=NOW)
    # Assert
    assert list(paper.iterdir()) == []


def test_a_copy_of_the_paper_is_free(paper, tmp_path):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    copy = shutil.copytree(paper, tmp_path / "copy")
    # Assert
    assert look(copy, NAME, now=NOW + 1) is None


def test_a_second_one_is_refused_and_told_since_when(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    in_use = refused(paper, "second page")
    # Assert
    assert (in_use.path, in_use.hold.since) == (NAME, NOW)


def test_the_same_one_goes_on_and_keeps_the_beginning(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    hold = take(paper, NAME, "first page", now=NOW + 60)
    # Assert
    assert (hold.since, hold.until) == (NOW, NOW + 60 + _in_use.SECONDS)


def test_another_file_is_free(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    hold = take(paper, "01_manuscript/contents/methods.tex", "second page", now=NOW)
    # Assert
    assert hold is not None


def test_a_hold_ends_without_a_sign(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    hold = look(paper, NAME, now=NOW + _in_use.SECONDS)
    # Assert
    assert hold is None


def test_a_person_can_take_over_at_any_time(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    take(paper, NAME, "second page", now=NOW + 1, over=True)
    # Assert
    assert refused(paper, "first page") is not None


def test_a_released_file_is_free(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    release(paper, NAME, "first page", now=NOW + 1)
    # Assert
    assert look(paper, NAME, now=NOW + 1) is None


def test_nobody_releases_the_hold_of_another(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    release(paper, NAME, "second page", now=NOW + 1)
    # Assert
    assert look(paper, NAME, now=NOW + 1) is not None


def test_only_one_of_many_at_the_same_moment_gets_it(paper):
    # Arrange
    def attempt(number):
        try:
            return take(paper, NAME, f"page {number}", now=NOW) is not None
        except InUse:
            return False

    # Act
    with ThreadPoolExecutor(8) as pool:
        got = list(pool.map(attempt, range(8)))
    # Assert
    assert sum(got) == 1


# ---- what is in the file, and who may write it


def test_the_file_does_not_hold_the_word_of_the_page(paper):
    # Arrange
    take(paper, NAME, "first page", now=NOW)
    # Act
    text = stored(paper).read_text()
    # Assert
    assert "first page" not in text


def test_who_it_is_is_told_when_the_server_sealed_it(paper):
    # Arrange
    take(paper, NAME, "first page", who="17", seal=seal, now=NOW)
    # Act
    hold = look(paper, NAME, now=NOW)
    # Assert
    assert hold.sealed_who(seal) == "17"


@pytest.mark.parametrize("key", ["who", "until", "holder", "kind", "since"])
def test_a_changed_file_shows_a_hold_without_a_name(paper, key):
    # Arrange
    take(paper, NAME, "first page", who="17", seal=seal, now=NOW)
    record = json.loads(stored(paper).read_text())
    changed = {"who": "18", "until": NOW + 80, "holder": "x", "kind": "ai"}
    record[key] = changed.get(key, NOW - 5)
    stored(paper).write_text(json.dumps(record))
    # Act
    hold = look(paper, NAME, now=NOW)
    # Assert
    assert hold.sealed_who(seal) == ""


def test_a_sealed_file_put_at_another_name_has_no_name(paper):
    # Arrange
    take(paper, NAME, "first page", who="17", seal=seal, now=NOW)
    text = stored(paper).read_text()
    release(paper, NAME, "first page", now=NOW)
    take(paper, "other.tex", "a program", now=NOW)
    stored(paper).write_text(text)
    # Act
    hold = look(paper, "other.tex", now=NOW)
    # Assert
    assert hold.sealed_who(seal) == ""


def test_a_sealed_file_put_into_another_paper_has_no_name(paper, tmp_path):
    # Arrange
    take(paper, NAME, "first page", who="17", seal=seal, now=NOW)
    other = tmp_path.resolve() / "other"
    other.mkdir()
    take(other, NAME, "a program", now=NOW)
    stored(other).write_bytes(stored(paper).read_bytes())
    # Act
    hold = look(other, NAME, now=NOW)
    # Assert
    assert hold.sealed_who(seal) == ""


def test_an_end_that_is_far_away_is_not_believed(paper):
    # Arrange
    take(paper, NAME, "a program", now=NOW)
    record = json.loads(stored(paper).read_text())
    stored(paper).write_text(json.dumps({**record, "until": NOW + 86400}))
    # Act
    hold = look(paper, NAME, now=NOW)
    # Assert
    assert hold is None


NO_TIMES = [10**400, -(10**400), -1, True, float("nan"), float("-inf")]


@pytest.mark.parametrize("key", ["since", "until"])
@pytest.mark.parametrize("value", NO_TIMES, ids=lambda value: str(value)[:4])
def test_a_time_that_is_no_time_is_no_hold(paper, key, value):
    # Arrange
    take(paper, NAME, "a program", now=NOW)
    record = json.loads(stored(paper).read_text())
    stored(paper).write_text(json.dumps({**record, key: value}))
    # Act
    hold = look(paper, NAME, now=NOW)
    # Assert
    assert hold is None


@pytest.mark.parametrize(
    "text",
    ["", "no json", "[]", "{}", '{"until": "soon"}', '{"until": NaN}', "[" * 100_000],
)
def test_a_file_that_is_no_hold_is_no_hold(paper, text):
    # Arrange
    take(paper, NAME, "a program", now=NOW)
    stored(paper).write_text(text)
    # Act
    hold = look(paper, NAME, now=NOW)
    # Assert
    assert hold is None


def test_a_file_that_is_no_hold_does_not_stop_the_next(paper):
    # Arrange
    take(paper, NAME, "a program", now=NOW)
    stored(paper).write_text("no json")
    # Act
    hold = take(paper, NAME, "first page", now=NOW)
    # Assert
    assert hold is not None


# ---- where the file lies


@pytest.mark.parametrize("linked", ["runtime", "runtime/.in-use"])
def test_a_link_in_place_of_the_folder_is_not_followed(paper, tmp_path, linked):
    # Arrange
    outside = tmp_path / "outside"
    outside.mkdir()
    (paper / linked).parent.mkdir(exist_ok=True)
    (paper / linked).symlink_to(outside)
    # Act
    hold = take(paper, NAME, "first page", now=NOW)
    # Assert
    assert (hold, list(outside.iterdir())) == (None, [])


def test_a_folder_that_cannot_be_written_means_no_hold(paper):
    # Arrange
    (paper / "runtime").write_text("a file where the folder should be")
    # Act
    hold = take(paper, NAME, "first page", now=NOW)
    # Assert
    assert hold is None


def test_git_does_not_see_the_hold(paper):
    # Arrange
    subprocess.run(["git", "init", "-q", str(paper)], check=True)
    take(paper, NAME, "first page", now=NOW)
    # Act
    seen = subprocess.run(
        ["git", "-C", str(paper), "status", "--porcelain", "-uall"],
        capture_output=True,
        text=True,
        check=True,
    )
    # Assert
    assert seen.stdout == ""
