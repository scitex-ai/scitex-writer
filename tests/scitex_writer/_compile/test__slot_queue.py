#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The queue at the compile places: fair, remembered, and free of leftovers."""

import json
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from scitex_writer._compile._slot_queue import (
    STALE_SECONDS,
    Ticket,
    compiling_for,
    current_person,
    place_of,
    tickets,
    waiting,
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


def _order(line, *asked):
    """The places of *asked* in the line, 1 for the next one."""
    ids = [ticket["id"] for ticket in waiting(line)]
    return tuple(ids.index(ticket.id) + 1 for ticket in asked)


def test_the_first_to_ask_is_next(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    # Act
    places = _order(line, first, second)
    # Assert
    assert places == (1, 2)


def test_a_persons_second_compile_waits_for_everyones_first(line):
    # Arrange
    with compiling_for("ann"):
        first, again = _asked(line, "/a"), _asked(line, "/a2")
    other = _asked(line, "/b")
    # Act
    places = _order(line, first, other, again)
    # Assert
    assert places == (1, 2, 3)


def test_two_people_get_the_two_places(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    # Act
    slots = first.take(["one", "two"]), second.take(["one", "two"])
    # Assert
    assert slots == (0, 1)


def test_one_person_does_not_get_both_places(line):
    # Arrange
    with compiling_for("ann"):
        first, again = _asked(line, "/a"), _asked(line, "/a2")
    first.take(["one", "two"])
    # Act
    slot = again.take(["two"])
    # Assert
    assert slot is None


def test_a_later_compile_does_not_pass_the_same_persons_first(line):
    # Arrange
    with compiling_for("ann"):
        first, again = _asked(line, "/a"), _asked(line, "/a2")
    # Act
    slots = again.take(["one", "two"]), first.take(["one", "two"])
    # Assert
    assert slots == (None, 0)


def test_the_other_place_goes_to_the_next_person(line):
    # Arrange
    with compiling_for("ann"):
        first = _asked(line, "/a")
        _asked(line, "/a2")
    other = _asked(line, "/b")
    first.take(["one", "two"])
    # Act
    slot = other.take(["two"])
    # Assert
    assert slot == 0


def test_the_second_compile_starts_when_the_first_has_ended(line):
    # Arrange
    with compiling_for("ann"):
        first, again = _asked(line, "/a"), _asked(line, "/a2")
    first.take(["one", "two"])
    first.leave()
    # Act
    slot = again.take(["one", "two"])
    # Assert
    assert slot == 0


def test_two_people_in_one_project_may_have_both_places(line):
    # Arrange
    with compiling_for("ann"):
        first = _asked(line, "/a")
    with compiling_for("ben"):
        second = _asked(line, "/a", "content", "section")
    # Act
    slots = first.take(["one", "two"]), second.take(["one", "two"])
    # Assert
    assert slots == (0, 1)


def test_without_a_person_a_project_counts_as_one(line):
    # Arrange
    first = _asked(line, "/a")
    again = _asked(line, "/a", "content", "section")
    first.take(["one", "two"])
    # Act
    slot = again.take(["two"])
    # Assert
    assert slot is None


def test_many_compiles_at_once_give_one_person_one_place(line):
    # Arrange
    with compiling_for("ann"):
        asked = [_asked(line, f"/a{number}") for number in range(12)]
    # Act
    with ThreadPoolExecutor(12) as threads:
        given = list(threads.map(lambda ticket: ticket.take(["one", "two"]), asked))
    # Assert
    assert [slot for slot in given if slot is not None] == [0]


def test_a_place_that_was_gone_leaves_the_compile_next(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    first.take(["one"])
    # Act
    first.back_to_the_line()
    # Assert
    assert _order(line, first, second) == (1, 2)


def test_who_leaves_makes_room(line):
    # Arrange
    first, second = _asked(line, "/a"), _asked(line, "/b")
    # Act
    first.leave()
    # Assert
    assert _order(line, second) == (1,)


def test_a_preview_asked_for_again_keeps_the_place(line):
    # Arrange
    _asked(line, "/a", "content", "section").keep()
    other = _asked(line, "/b")
    # Act
    again = _asked(line, "/a", "content", "section")
    # Assert
    assert _order(line, again, other) == (1, 2)


def test_a_newer_preview_takes_over_the_older_ones_place(line):
    # Arrange
    old = _asked(line, "/a", "content", "old")
    other = _asked(line, "/b")
    # Act
    new = _asked(line, "/a", "content", "new")
    # Assert
    assert _order(line, new, other, old) == (1, 2, 3)


def test_previews_do_not_hold_back_the_persons_own_paper(line):
    # Arrange
    paper = _asked(line, "/a")
    # Act
    preview = _asked(line, "/a", "content", "section")
    # Assert
    assert _order(line, paper, preview) == (1, 2)


def test_a_hosts_user_is_known_by_the_key():
    # Arrange
    user = SimpleNamespace(pk=7)
    # Act
    with compiling_for(user):
        person = current_person()
    # Assert
    assert person == "user:7"


def test_a_ticket_nobody_refreshes_counts_no_longer(line):
    # Arrange
    gone, here = _asked(line, "/a"), _asked(line, "/b")
    data = json.loads(gone.path.read_text())
    data["seen"] -= STALE_SECONDS + 1
    gone.path.write_text(json.dumps(data))
    # Act
    places = _order(line, here)
    # Assert
    assert (places, gone.path.exists()) == ((1,), False)


def test_a_damaged_ticket_does_not_stop_the_queue(line):
    # Arrange
    (line / "broken.json").write_text("{")
    here = _asked(line, "/b")
    # Act
    places = _order(line, here)
    # Assert
    assert places == (1,)


def test_the_place_is_told_for_the_kind_that_waits(line):
    # Arrange
    _asked(line, "/a")
    # Act
    places = place_of(line, "/a", "document"), place_of(line, "/a", "content")
    # Assert
    here = {"place": 1, "waiting": 1, "behind_own": False}
    assert places == (here, None)


def test_the_queue_names_no_project_and_no_person(line):
    # Arrange
    with compiling_for("alice"):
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
