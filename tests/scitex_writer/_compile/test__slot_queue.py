#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The queue at the compile places: fair, remembered, and free of leftovers."""

import json
import time

import pytest

from scitex_writer._compile._slot_queue import (
    RUNNING,
    STALE_SECONDS,
    Ticket,
    place_of,
    tickets,
)


@pytest.fixture
def line(tmp_path):
    folder = tmp_path / "queue"
    folder.mkdir()
    return folder


def _asked(line, project, kind="document", name="manuscript"):
    ticket = Ticket(line, project, kind, name)
    time.sleep(0.01)
    return ticket


def test_the_first_to_ask_is_next(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    # Act
    places = first.place(), second.place()
    # Assert
    assert places == (1, 2)


def test_a_projects_second_compile_waits_for_everyones_first(line):
    # Arrange
    first = _asked(line, "/a")
    again = _asked(line, "/a", "content", "section")
    other = _asked(line, "/b")
    # Act
    places = first.place(), other.place(), again.place()
    # Assert
    assert places == (1, 2, 3)


def test_a_project_whose_paper_is_being_made_goes_behind_the_others(line):
    # Arrange
    _asked(line, "/a").refresh(RUNNING)
    again = _asked(line, "/a", "content", "section")
    other = _asked(line, "/b")
    # Act
    places = other.place(), again.place()
    # Assert
    assert places == (1, 2)


def test_who_leaves_makes_room(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    # Act
    first.leave()
    # Assert
    assert second.place() == 1


def test_asking_again_keeps_the_place(line):
    # Arrange
    _asked(line, "/a", "content", "section")
    _asked(line, "/b")
    # Act
    again = _asked(line, "/a", "content", "section")
    # Assert
    assert again.place() == 1


def test_a_ticket_nobody_refreshes_counts_no_longer(line):
    # Arrange
    gone, here = _asked(line, "/a"), _asked(line, "/b")
    data = json.loads(gone.path.read_text())
    data["seen"] -= STALE_SECONDS + 1
    gone.path.write_text(json.dumps(data))
    # Act
    place = here.place()
    # Assert
    assert (place, gone.path.exists()) == (1, False)


def test_a_damaged_ticket_does_not_stop_the_queue(line):
    # Arrange
    (line / "broken.json").write_text("{")
    here = _asked(line, "/b")
    # Act
    place = here.place()
    # Assert
    assert place == 1


def test_the_place_is_told_for_the_kind_that_waits(line):
    # Arrange
    _asked(line, "/a")
    # Act
    places = place_of(line, "/a", "document"), place_of(line, "/a", "content")
    # Assert
    assert places == ({"place": 1, "waiting": 1}, None)


def test_the_queue_names_no_project(line):
    # Arrange
    _asked(line, "/home/alice/secret-study")
    # Act
    written = "".join(path.read_text() for path in line.iterdir())
    # Assert
    assert "alice" not in written and "secret" not in written


def test_a_folder_that_is_not_there_has_no_tickets(tmp_path):
    # Arrange
    missing = tmp_path / "missing"
    # Act
    found = tickets(missing)
    # Assert
    assert found == []


# EOF
