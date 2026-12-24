#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""More compile places than work at once, and what is said while they come back.

A slot's container ends after every job; a busy machine takes minutes to bring
it back. The signs a worker writes are written by hand here, but for the last
part, which has a real worker process.
"""

import logging
import os
import threading
import time

import pytest

from scitex_writer._compile import _slot_words as words
from scitex_writer._compile import _slot_worker as worker
from scitex_writer._compile import _slots as slots
from scitex_writer._compile._slot_queue import RUNNING, Ticket
from scitex_writer._compile._turned_off import COMPILE_SLOTS_ENV

from ._slot_support import new_slot, workers, write_script


def _sign(slot, file=worker.READY, ago=0.0, since=0.0, back_after=None, letter="a"):
    sign = {"name": letter * 32, "at": time.time() - ago, "format": worker.FORMAT}
    sign.update(since=since, back_after=back_after)
    worker.write_json(slot / "out" / file, sign)


@pytest.fixture
def three(tmp_path):
    return [new_slot(tmp_path / name) for name in ("one", "two", "three")]


@pytest.fixture
def setting():
    before = os.environ.get(slots.AT_ONCE_ENV), os.environ.get(COMPILE_SLOTS_ENV)
    yield os.environ
    for name, value in zip((slots.AT_ONCE_ENV, COMPILE_SLOTS_ENV), before):
        os.environ.pop(name, None)
        if value is not None:
            os.environ[name] = value


@pytest.fixture
def line(tmp_path):
    folder = tmp_path / "queue"
    folder.mkdir()
    return folder


# --- how many at once ---------------------------------------------------------


def test_no_more_work_together_than_the_host_allows(line):
    # Arrange
    first, second, third = (Ticket(line, f"/{n}", "document", "x") for n in "abc")
    free = ["one", "two", "three"]
    # Act
    taken = [ticket.take(free, 2) for ticket in (first, second, third)]
    # Assert
    assert taken == [0, 1, None]


def test_the_next_one_takes_the_spare_place_when_a_compile_has_ended(line):
    # Arrange
    first, second, third = (Ticket(line, f"/{n}", "document", "x") for n in "abc")
    first.take(["one", "two", "three"], 2)
    second.take(["one", "two", "three"], 2)
    first.leave()
    # Act: "one" is still coming back
    taken = third.take(["three"], 2)
    # Assert
    assert taken == 0


@pytest.mark.parametrize("value, many", [("", 3), ("2", 2), ("9", 3)])
def test_the_setting_says_how_many(three, setting, value, many):
    # Arrange
    setting[slots.AT_ONCE_ENV] = value
    # Act
    together = slots.at_once(three)
    # Assert
    assert together == many


@pytest.mark.parametrize("value", ["0", "two", "-1"])
def test_a_setting_that_is_no_number_is_said(three, setting, value):
    # Arrange
    setting[slots.AT_ONCE_ENV] = value
    # Act
    # Assert
    with pytest.raises(slots.SlotUnavailable, match="AT_ONCE"):
        slots.at_once(three)


# --- which one first ----------------------------------------------------------


def test_the_worker_that_waits_longest_is_first(three):
    # Arrange
    for slot, since, letter in zip(three, (300.0, 100.0, 200.0), "abc"):
        _sign(slot, since=since, letter=letter)
    # Act
    order = [slot.name for slot, _ in slots._waiting_slots(three)]
    # Assert
    assert order == ["two", "three", "one"]


def test_a_worker_of_an_earlier_version_counts_as_waiting(three):
    # Arrange
    sign = {"name": "a" * 32, "at": time.time(), "format": worker.FORMAT}
    worker.write_json(three[0] / "out" / worker.READY, sign)
    # Act
    order = slots._waiting_slots(three)
    # Assert
    assert order == [(three[0], "a" * 32)]


# --- coming back is not "cannot" ----------------------------------------------


def _reason(slot_list, queue_seconds, tmp_path):
    project = tmp_path / "project"
    project.mkdir(exist_ok=True)
    with pytest.raises(slots.SlotUnavailable) as none:
        slots.run_in_slot(
            project,
            "manuscript",
            [],
            {},
            5,
            slots=slot_list,
            queue_seconds=queue_seconds,
        )
    return none.value.reason


def test_four_minutes_of_silence_are_a_slow_return(three, tmp_path):
    # Arrange: as measured on 25 December with a disk at its limit
    for slot in three:
        _sign(slot, worker.ALIVE, ago=252)
    # Act
    reason = _reason(three, 0.5, tmp_path)
    # Assert
    assert reason == words.SERVER_BUSY


def test_who_has_just_asked_is_not_sent_away_at_once(three, tmp_path):
    # Arrange
    for slot in three:
        _sign(slot, worker.ALIVE, ago=slots.DOWN_SECONDS + 100)
    began = time.monotonic()
    # Act
    _reason(three, 1.0, tmp_path)
    # Assert
    assert time.monotonic() - began >= 1.0


def test_the_queue_says_that_places_are_coming_back(three, tmp_path, setting):
    # Arrange
    setting[COMPILE_SLOTS_ENV] = ":".join(map(str, three))
    line = three[0] / "in" / slots.PRIVATE / slots.QUEUE
    line.mkdir(parents=True)
    Ticket(line, tmp_path.resolve(), "document", "manuscript")
    # Act
    place = slots.queue_place(tmp_path)
    # Assert
    assert place["coming_back"] is True


def test_waiting_for_others_is_no_coming_back(three, tmp_path, setting):
    # Arrange
    setting[COMPILE_SLOTS_ENV] = ":".join(map(str, three))
    setting[slots.AT_ONCE_ENV] = "1"
    line = three[0] / "in" / slots.PRIVATE / slots.QUEUE
    line.mkdir(parents=True)
    Ticket(line, "/other", "document", "x").refresh(state=RUNNING, slot="one")
    Ticket(line, tmp_path.resolve(), "document", "manuscript")
    # Act
    place = slots.queue_place(tmp_path)
    # Assert
    assert place["coming_back"] is False


# --- the log ------------------------------------------------------------------


@pytest.fixture
def lines():
    """What the package's logger gets, as text."""
    got = []

    class Keep(logging.Handler):
        def emit(self, record):
            got.append((record.levelno, record.getMessage()))

    log, handler = logging.getLogger("scitex_writer.compile"), Keep()
    log.addHandler(handler)
    yield got
    log.removeHandler(handler)


def test_every_answer_that_names_our_side_leaves_a_line(three, tmp_path, lines):
    # Arrange
    for slot in three:
        _sign(slot, worker.ALIVE, ago=100, back_after=37.0)
    # Act
    _reason(three, 0.5, tmp_path)
    # Assert
    level, text = lines[-1]
    said = ("server-busy", "slot two: no sign for 10", "came back after 37 s")
    assert level == logging.WARNING and all(part in text for part in said), text


def test_a_place_that_is_down_is_an_error(tmp_path, lines):
    # Arrange
    missing = [tmp_path / "nowhere"]
    # Act
    _reason(missing, 0.5, tmp_path)
    # Assert
    assert lines[-1][0] == logging.ERROR


def test_the_line_names_no_project_and_no_person(three, tmp_path, lines):
    # Arrange
    secret = tmp_path / "alice-secret-study"
    secret.mkdir()
    # Act
    _reason(three, 0.5, secret)
    # Assert
    assert "alice" not in lines[-1][1]


# --- with a real worker -------------------------------------------------------


def _until(condition, seconds=15):
    """Wait for *condition*, for *seconds* at most."""
    deadline = time.monotonic() + seconds
    while not condition() and time.monotonic() < deadline:
        time.sleep(0.05)


def test_a_worker_says_how_long_its_way_back_took(tmp_path):
    # Arrange
    engine, slot = tmp_path / "engine", new_slot(tmp_path / "slot")
    write_script(engine / "compile.sh", "#!/bin/bash\n")
    _sign(slot, worker.ALIVE, ago=50)
    # Act
    with workers(slot, engine, tmp_path / "work"):
        _until(lambda: slots._ready(slot))
        sign = slots._sign(slot, worker.READY)
    # Assert
    assert 49 <= sign["back_after"] <= 70


def test_the_work_goes_round(tmp_path):
    # Arrange
    engine = tmp_path / "engine"
    write_script(engine / "compile.sh", "#!/bin/bash\n")
    one, two = new_slot(tmp_path / "one"), new_slot(tmp_path / "two")
    project = tmp_path / "project"
    project.mkdir()
    lives = []
    # Act
    with workers(one, engine, tmp_path / "w1") as a:
        with workers(two, engine, tmp_path / "w2") as b:
            for _ in range(4):
                _until(lambda: len(slots._waiting_slots([one, two])) == 2)
                slots.run_in_slot(
                    project,
                    "manuscript",
                    [],
                    {},
                    20,
                    slots=[one, two],
                    queue_seconds=20,
                )
            lives = [a["lives"], b["lives"]]
    # Assert: two jobs each, and perhaps the next life already
    assert abs(lives[0] - lives[1]) <= 1 and min(lives) >= 2


def test_who_waits_gets_the_place_that_comes_back(tmp_path):
    # Arrange: both silent for four minutes, then one is back
    engine = tmp_path / "engine"
    write_script(engine / "compile.sh", '#!/bin/bash\necho made >"$PROJECT_ROOT/m"\n')
    one, two = new_slot(tmp_path / "one"), new_slot(tmp_path / "two")
    for slot in (one, two):
        _sign(slot, worker.ALIVE, ago=240)
    project = tmp_path / "project"
    project.mkdir()
    asking = threading.Thread(
        target=lambda: slots.run_in_slot(
            project, "manuscript", [], {}, 20, slots=[one, two], queue_seconds=30
        )
    )
    # Act
    asking.start()
    time.sleep(1)
    with workers(two, engine, tmp_path / "work"):
        asking.join()
    # Assert
    assert (project / "m").read_text() == "made\n"


# EOF
