#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The PDF of a whole paper that nobody asked for with a button.

The editor's own requests, and a compile place with a real worker. Its engine
writes ``placed`` each time it runs.
"""

import json
import subprocess
import time

import pytest

pytest.importorskip("django")

from django.test import RequestFactory  # noqa: E402

from scitex_writer._compile._by_itself import (  # noqa: E402
    BY_ITSELF_ENV,
    WANTED_SECONDS,
    Job,
    made_from,
)
from scitex_writer._django.handlers.compile import (  # noqa: E402
    handle_compile,
    handle_compile_status,
)
from scitex_writer._django.handlers.core import handle_project_info  # noqa: E402
from scitex_writer._django.services import ProjectState  # noqa: E402

from .test__slots_entry_points import placed  # noqa: E402,F401
from .test__turned_off import _post, environ, project, started  # noqa: E402,F401

SECTION = "01_manuscript/contents/introduction.tex"
#: The engine writes a file of the paper, and takes long where the paper says so.
MORE = """
date +%s%N >"$PROJECT_ROOT/01_manuscript/contents/made-by-the-engine.txt"
if [ -f "$PROJECT_ROOT/config/slow.yaml" ]; then sleep "$(cat "$PROJECT_ROOT/config/slow.yaml")"; fi
"""


class Paper:
    def __init__(self, folder, record):
        self.state, self.folder, self.record = ProjectState(folder), folder, record

    def write(self, text, name=SECTION):
        (self.folder / name).write_text(text)

    def ask(self, **more):
        body = {"doc_type": "manuscript", **more}
        answer = handle_compile(_post("/api/compile", body), self.state)
        return json.loads(answer.content).get("status", answer.status_code)

    def status(self):
        request = RequestFactory().get("/api/compile/status")
        return json.loads(handle_compile_status(request, self.state).content)

    def until(self, reached, seconds=60):
        end = time.monotonic() + seconds
        while not reached():
            assert time.monotonic() < end, "that never came"
            time.sleep(0.05)

    def done(self):
        self.until(lambda: not self.state._compiling)
        return self.status()

    @property
    def runs(self):
        return self.record.read_text().count("compile ") if self.record.exists() else 0


@pytest.fixture
def paper(project, placed, environ):  # noqa: F811
    environ[BY_ITSELF_ENV] = "1"
    engine = placed.parent / "engine/compile.sh"
    engine.write_text(engine.read_text() + MORE)
    paper = Paper(project, placed)
    paper.write("One.\n")
    yield paper


@pytest.fixture
def made(paper):
    paper.ask(by_itself=True)
    paper.done()
    yield paper


@pytest.fixture
def slow(paper):
    """A PDF is being made by itself, and takes long."""
    paper.write(f"41.{time.time_ns()}", "config/slow.yaml")  # its own number
    paper.ask(by_itself=True)
    paper.until(lambda: paper.runs == 1)
    yield paper
    if paper.state._job:
        paper.state._job.call_off()
    paper.until(lambda: not paper.state._compiling)


def test_it_is_made(paper):
    # Arrange
    # Act
    said = paper.ask(by_itself=True)
    # Assert
    assert (said, paper.done()["result"]["success"]) == ("started", True)


def test_the_same_text_is_not_made_again(made):
    # Arrange
    # Act
    said = made.ask(by_itself=True)
    # Assert
    assert (said, made.runs) == ("kept", 1)


def test_the_same_text_is_not_made_again_after_the_button(paper):
    # Arrange
    paper.ask()
    paper.done()
    # Act
    said = paper.ask(by_itself=True)
    # Assert
    assert (said, paper.runs) == ("kept", 1)


@pytest.mark.parametrize(
    "name", [SECTION, "00_shared/new.tex", "01_manuscript/contents/figures/new.png"]
)
def test_a_changed_paper_is_made_again(made, name):
    # Arrange
    (made.folder / name).parent.mkdir(parents=True, exist_ok=True)
    made.write("Two.\n", name)
    # Act
    said = made.ask(by_itself=True)
    made.done()
    # Assert
    assert (said, made.runs) == ("started", 2)


def test_a_change_during_the_compile_is_a_change(paper):
    # Arrange
    engine = paper.record.parent / "engine/compile.sh"
    engine.write_text(engine.read_text() + "sleep 1.5\n")
    paper.ask(by_itself=True)
    paper.until(lambda: paper.runs == 1)
    paper.write("Two, while it was made.\n")
    paper.done()
    # Act
    said = paper.ask(by_itself=True)
    paper.done()
    # Assert
    assert said == "started"


def test_the_button_always_makes_it(made):
    # Arrange
    # Act
    made.ask()
    made.done()
    # Assert
    assert made.runs == 2


def test_two_pages_make_it_once(slow):
    # Arrange
    # Act
    said = slow.ask(by_itself=True)
    # Assert
    assert (said, slow.runs) == ("running", 1)


def test_nobody_waits_any_more_and_the_engine_ends(slow):
    # Arrange
    engine = ["pgrep", "-f", (slow.folder / "config/slow.yaml").read_text()]
    begun = subprocess.run(engine, capture_output=True).returncode == 0
    # Act
    slow.state._job.call_off()
    slow.until(lambda: not slow.state._compiling, 5)
    slow.until(lambda: subprocess.run(engine, capture_output=True).returncode == 1, 5)
    # Assert
    said = slow.status()
    assert (begun, said["called_off"], said["failure"]) == (True, True, None)


def test_the_button_does_not_wait_for_it(slow):
    # Arrange
    (slow.folder / "config/slow.yaml").unlink()
    # Act
    said = slow.ask()
    # Assert
    assert (said, slow.done()["result"]["success"]) == ("started", True)


def test_a_question_of_a_page_keeps_it_wanted(slow):
    # Arrange
    slow.state._job._until = time.monotonic() + 0.4
    # Act
    slow.status()
    time.sleep(1)
    # Assert
    assert slow.state._compiling


def test_a_page_hears_that_it_is_made_by_itself(paper):
    # Arrange
    request = RequestFactory().get("/api/project-info")
    # Act
    info = json.loads(handle_project_info(request, paper.state).content)
    # Assert
    assert info["whole_by_itself"] is True


@pytest.mark.parametrize("setting", ["", "0", "off"])
def test_a_server_without_the_setting_makes_nothing(paper, environ, setting):  # noqa: F811
    # Arrange
    environ[BY_ITSELF_ENV] = setting
    # Act
    said = paper.ask(by_itself=True)
    # Assert
    assert (said, paper.runs) == ("off", 0)


def test_without_a_compile_place_nothing_is_made(paper, environ, started):  # noqa: F811
    # Arrange
    environ.pop("SCITEX_WRITER_COMPILE_SLOTS")
    # Act
    said = paper.ask(by_itself=True)
    # Assert
    assert (said, started.exists()) == ("off", False)


@pytest.mark.parametrize("by_itself, ended", [(True, True), (False, False)])
def test_only_what_nobody_asked_for_ends_without_a_page(by_itself, ended):
    # Arrange
    now = [100.0]
    job = Job(by_itself, clock=lambda: now[0])
    # Act
    now[0] += WANTED_SECONDS + 1
    # Assert
    assert job.called_off is ended


def test_what_was_called_off_does_not_come_back():
    # Arrange
    job = Job(True)
    job.call_off()
    # Act
    job.wanted()
    # Assert
    assert job.called_off


def test_a_file_of_the_engine_counts_as_it_is_afterwards():
    # Arrange
    before = {"text": "1", "made": "1"}
    after = {"text": "2", "made": "2", "new": "2"}
    # Act
    kept = made_from(before, after, {"made", "new", "gone"})
    # Assert
    assert kept == {"text": "1", "made": "2", "new": "2"}


# EOF
