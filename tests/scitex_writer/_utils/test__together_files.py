"""The files of a room in a real paper: a link leads nowhere, a deleted file stays deleted."""

import os
import time
from contextlib import suppress

import pytest

from scitex_writer._together._store import RoomElsewhere
from scitex_writer._utils._history import History
from scitex_writer._utils._together_files import FOLDER, WriterStore
from scitex_writer._utils._workspace_files import WorkspaceFiles

SECTION = "01_manuscript/contents/methods.tex"


@pytest.fixture
def paper(tmp_path):
    paper = tmp_path.resolve() / "paper"
    (paper / "00_shared").mkdir(parents=True)
    (paper / SECTION).parent.mkdir(parents=True)
    (paper / SECTION).write_text("We measured sleep.")
    yield paper


@pytest.fixture
def store(paper):
    yield WriterStore(WorkspaceFiles(paper), SECTION)


def test_a_change_sees_what_is_there_now(paper, store):
    # Arrange
    (paper / SECTION).write_text("Now.")
    # Act
    store.change(lambda old: old + b" And more.")
    # Assert
    assert (paper / SECTION).read_text() == "Now. And more."


def test_a_deleted_section_is_not_made_again(paper, store):
    # Arrange
    (paper / SECTION).unlink()
    # Act
    with suppress(FileNotFoundError):
        store.change(lambda old: b"again")
    # Assert
    assert not (paper / SECTION).exists()


def test_a_new_room_has_no_state(store):
    # Arrange
    new = store
    # Act
    state = new.kept()
    # Assert
    assert state is None


def test_the_state_is_there_again(store):
    # Arrange
    store.keep(b"state")
    # Act
    state = store.kept()
    # Assert
    assert state == b"state"


def test_two_sections_of_one_name_have_two_states(paper, store):
    # Arrange
    other = "02_supplementary/contents/methods.tex"
    (paper / other).parent.mkdir(parents=True)
    (paper / other).write_text("Other.")
    store.keep(b"state")
    # Act
    state = WriterStore(WorkspaceFiles(paper), other).kept()
    # Assert
    assert state is None


def test_nothing_is_written_through_a_link(paper, store, tmp_path):
    # Arrange: somebody put a link where the states lie
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (paper / "runtime").mkdir()
    (paper / FOLDER).symlink_to(elsewhere)
    # Act
    with suppress(Exception):
        store.keep(b"state")
    # Assert
    assert list(elsewhere.iterdir()) == []


def test_git_does_not_see_the_states(paper, store):
    # Arrange
    import subprocess

    subprocess.run(["git", "init", "-q", str(paper)], check=True)
    # Act
    store.keep(b"state")
    store.note("{}")
    # Assert
    seen = subprocess.run(
        ["git", "-C", str(paper), "status", "--porcelain", "-uall"],
        capture_output=True,
        text=True,
    ).stdout
    assert ".together" not in seen


def test_one_lock_for_one_section(paper, store):
    # Arrange
    held = store.lock()
    # Act
    with pytest.raises(RoomElsewhere):
        WriterStore(WorkspaceFiles(paper), SECTION).lock()
    # Assert
    held.close()


def test_a_lock_that_was_let_go_can_be_had(paper, store):
    # Arrange
    store.lock().close()
    # Act
    with WriterStore(WorkspaceFiles(paper), SECTION).lock() as held:
        had = held.writable()
    # Assert
    assert had


# ---- states that nobody needs any more

DAY = 24 * 60 * 60


@pytest.fixture
def old(paper):
    """Another section; its room was last open eight days ago."""
    name = "01_manuscript/contents/results.tex"
    (paper / name).write_text("It rose.")
    old = WriterStore(WorkspaceFiles(paper), name)
    old.keep(b"old state")
    then = time.time() - 8 * DAY
    for file in (paper / FOLDER).glob("*results.tex.room"):
        os.utime(file, (then, then))
    yield old


def test_an_old_state_is_forgotten(store, old):
    # Arrange
    days = 7 * DAY
    # Act
    store.forget_old(days, lambda state: True)
    # Assert
    assert old.kept() is None


def test_a_state_of_this_week_stays(store, old):
    # Arrange
    days = 9 * DAY
    # Act
    store.forget_old(days, lambda state: True)
    # Assert
    assert old.kept() == b"old state"


def test_an_old_state_that_is_still_needed_stays(store, old):
    # Arrange
    days = 7 * DAY
    # Act
    store.forget_old(days, lambda state: state != b"old state")
    # Assert
    assert old.kept() == b"old state"


def test_the_state_of_an_open_room_stays(store, old):
    # Arrange
    held = old.lock()
    # Act
    store.forget_old(7 * DAY, lambda state: True)
    # Assert
    assert old.kept() == b"old state"
    held.close()


def test_the_record_of_a_forgotten_room_stays(paper, store, old):
    # Arrange
    old.note("{}")
    # Act
    store.forget_old(7 * DAY, lambda state: True)
    # Assert
    assert len(list((paper / FOLDER).glob("*results.tex.room.edits"))) == 1


def test_a_copy_lies_beside_the_state_and_not_beside_the_section(paper, store):
    # Arrange
    store.set_aside(b"What a person typed.")
    # Act
    found = [p for p in (paper / FOLDER).rglob("*") if p.is_file() and ".copies" in p.parent.name]
    # Assert
    assert [p.read_bytes() for p in found] == [b"What a person typed."]


def test_what_two_wrote_together_is_a_step_of_both(paper, store):
    # Arrange
    ada, bob = ("ada", False), ("bob", True)
    # Act
    store.step("We measured sleep.", "We measured sleep. More.", [ada, bob])
    # Assert
    steps = History(WorkspaceFiles(paper), SECTION).steps()
    assert [step.by for step in steps] == [(), (ada, bob)]


def test_a_history_that_cannot_be_written_stops_no_save(paper, store):
    # Arrange
    (paper / "runtime").mkdir()
    (paper / "runtime/.history").write_text("in the way")
    # Act
    said = store.step("a", "b", [])
    # Assert
    assert said is None
