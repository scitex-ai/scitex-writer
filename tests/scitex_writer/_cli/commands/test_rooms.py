"""``scitex-writer remove-old-rooms``: what a server does every night."""

import json
import os
import time

import pytest
from click.testing import CliRunner

pytest.importorskip("pycrdt")

from scitex_writer._cli import main_group  # noqa: E402
from scitex_writer._together._room import Room  # noqa: E402
from scitex_writer._utils._together_files import FOLDER, WriterStore  # noqa: E402
from scitex_writer._utils._workspace_files import WorkspaceFiles  # noqa: E402

SECTION = "01_manuscript/contents/methods.tex"
DAY = 24 * 60 * 60


def _store(paper):
    return WriterStore(WorkspaceFiles(paper), SECTION)


def _states(folder):
    return sorted(path.parts[-4] for path in folder.glob(f"*/{FOLDER}/*.room"))


@pytest.fixture
def papers(tmp_path):
    """Two papers. The room of the first was last open eight days ago."""
    folder = tmp_path.resolve() / "papers"
    for name, days in (("light", 8), ("sleep", 1)):
        paper = folder / name
        (paper / "00_shared").mkdir(parents=True)
        (paper / SECTION).parent.mkdir(parents=True)
        (paper / SECTION).write_text("We measured.")
        room = Room(_store(paper))
        room.close()
        then = time.time() - days * DAY
        for state in (paper / FOLDER).glob("*.room"):
            os.utime(state, (then, then))
    yield folder


def ask(folder, *options):
    return CliRunner().invoke(main_group, ["remove-old-rooms", str(folder), *options])


def test_the_old_state_goes_and_the_new_one_stays(papers):
    # Arrange
    folder = papers
    # Act
    ask(folder, "--yes")
    # Assert
    assert _states(folder) == ["sleep"]


def test_a_trial_removes_nothing(papers):
    # Arrange
    folder = papers
    # Act
    ask(folder, "--dry-run")
    # Assert
    assert _states(folder) == ["light", "sleep"]


def test_a_trial_says_how_many_it_would_be(papers):
    # Arrange
    folder = papers
    # Act
    said = json.loads(ask(folder, "--dry-run", "--json").stdout)
    # Assert
    assert said == {"removed": 0, "would_remove": 1, "not_read": 0}


def test_without_a_yes_nothing_is_removed(papers):
    # Arrange
    folder = papers
    # Act
    answer = ask(folder)
    # Assert
    assert (answer.exit_code, _states(folder)) == (2, ["light", "sleep"])


def test_a_state_that_cannot_be_read_does_not_keep_the_others(papers):
    # Arrange: beside the old one, in a paper that is looked at sooner
    broken = papers / "a" / FOLDER / "broken.room"
    broken.parent.mkdir(parents=True)
    broken.write_bytes(b"?")
    os.utime(broken, (0, 0))
    # Act
    answer = ask(papers, "--yes")
    # Assert
    assert (answer.exit_code, _states(papers)) == (1, ["a", "sleep"])


def test_the_state_of_an_open_room_stays(papers):
    # Arrange
    held = _store(papers / "light").lock()
    # Act
    ask(papers, "--yes")
    # Assert
    assert _states(papers) == ["light", "sleep"]
    held.close()


def test_it_names_no_paper(papers):
    # Arrange
    folder = papers
    # Act
    said = ask(folder, "--yes").output
    # Assert
    assert "light" not in said


# EOF
