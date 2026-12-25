#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""One person holds one compile place, however the compile was asked for.

Real worker processes with a small engine, and the real request handlers.
"""

import asyncio
import json
import threading
import time
from types import SimpleNamespace

import pytest
from django.http import JsonResponse
from django.test import RequestFactory, override_settings

from scitex_writer._compile import _slots as slots
from scitex_writer._compile._compile_async import _make_async_wrapper
from scitex_writer._compile._slot_queue import (
    Ticket,
    compiling_for,
    current_person,
    tickets,
)
from scitex_writer._compile._turned_off import COMPILE_SLOTS_ENV
from scitex_writer._django._host_boundary import project_boundary
from scitex_writer._django.handlers.compile import handle_compile
from scitex_writer._django.services import ProjectState

from ._slot_support import new_slot, workers, write_script
from .test__turned_off import environ, project, started  # noqa: F401 -- fixtures

#: Notes that it came and that it went, in one list for all compiles of a test.
#: It stays until a second one has come as well: for a second, or with
#: ``--a_minute`` for a minute, which only ends a hang. So the order of the list
#: says whether two were inside together, however slow the machine is.
ENGINE = """#!/bin/bash
events="$SCITEX_WRITER_ENGINE_ROOT/events.txt"
echo in >>"$events"
[ "$2" = --a_minute ] && tenths=600 || tenths=10
for _ in $(seq "$tenths"); do
    [ "$(grep -cx in "$events")" -ge 2 ] && break
    sleep 0.1
done
echo out >>"$events"
"""


@pytest.fixture
def places(tmp_path):
    """Two compile places with a worker each."""
    engine = tmp_path / "engine"
    write_script(engine / "compile.sh", ENGINE)
    one, two = new_slot(tmp_path / "one"), new_slot(tmp_path / "two")
    with workers(one, engine, tmp_path / "w1"), workers(two, engine, tmp_path / "w2"):
        yield [one, two]


def _both(tmp_path, places, people, flags=()) -> list:
    """Compile one project for each of *people* at once: the events in order."""
    threads = []

    def compile_one(folder, person):
        with compiling_for(person):
            slots.run_in_slot(folder, "manuscript", flags, {}, 120, slots=places)

    for number, person in enumerate(people):
        folder = tmp_path / f"paper{number}"
        folder.mkdir()
        threads.append(threading.Thread(target=compile_one, args=(folder, person)))
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return (tmp_path / "engine" / "events.txt").read_text().split()


def test_one_persons_two_papers_are_made_one_after_the_other(tmp_path, places):
    # Arrange
    people = ["ann", "ann"]
    # Act
    events = _both(tmp_path, places, people)
    # Assert
    assert events == ["in", "out", "in", "out"]


def test_two_peoples_papers_are_made_at_the_same_time(tmp_path, places):
    # Arrange
    people = ["ann", "ben"]
    # Act: each stays until the other one has come, so no clock decides
    events = _both(tmp_path, places, people, ["--a_minute"])
    # Assert
    assert events == ["in", "in", "out", "out"]


@pytest.fixture
def silent_place(tmp_path, environ):  # noqa: F811
    """A named place whose worker is just starting; yields its queue."""
    slot = new_slot(tmp_path / "slot")
    line = slot / "in/.private/queue"
    line.mkdir(parents=True)
    environ[COMPILE_SLOTS_ENV] = str(slot)
    return line


def test_the_editors_compile_waits_in_the_name_of_the_person(
    project,  # noqa: F811
    silent_place,
):
    # Arrange
    request = RequestFactory().post(
        "/api/compile", json.dumps({}), content_type="application/json"
    )
    with compiling_for("ann"):
        anns = Ticket(silent_place, "/another", "document", "x").data["person"]
        # Act
        handle_compile(request, ProjectState(project))
    deadline = time.monotonic() + 10
    while len(tickets(silent_place)) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    # Assert
    assert [ticket["person"] for ticket in tickets(silent_place)] == [anns, anns]


@pytest.mark.parametrize("known, person", [(True, "user:7"), (False, None)])
def test_a_request_is_its_users(known, person):
    # Arrange
    request = RequestFactory().get("/")
    request.user = SimpleNamespace(pk=7, is_authenticated=known)
    view = project_boundary()(lambda request: JsonResponse({"is": current_person()}))
    # Act
    with override_settings(SCITEX_APP_MODE="standalone"):
        answer = json.loads(view(request).content)
    # Assert
    assert answer == {"is": person}


def test_a_compile_in_the_background_keeps_the_person():
    # Arrange
    async def ask():
        with compiling_for("ann"):
            return await _make_async_wrapper(current_person)()

    # Act
    person = asyncio.run(ask())
    # Assert
    assert person == "ann"


# EOF
