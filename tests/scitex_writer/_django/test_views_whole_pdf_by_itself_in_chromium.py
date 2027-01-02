#!/usr/bin/env python3
"""Whoever chooses the whole paper gets the PDF of it as it is now, without a button.

A real server, a real worker with a small engine, and a real browser.
"""

import json
import subprocess
import time

import pytest

from _compile.conftest import _build_valid_project, valid_project  # noqa: F401
from _compile.test__by_itself import MORE
from _compile.test__slots_entry_points import placed  # noqa: F401
from _compile.test__turned_off import environ, started  # noqa: F401
from .test_views_page_languages_in_chromium import (  # noqa: F401
    ONE_SECTION,
    _paper,
    browser,
)

pytestmark = pytest.mark.timeout(400)

LIST = "#section-tabs select"
BUTTON = "#btn-compile"
#: The project has a title too, and the page would open that one before.
HERE = "?section=introduction&document=manuscript"


def _until(reached, seconds=60):
    end = time.monotonic() + seconds
    while not reached():
        assert time.monotonic() < end, "that never came"
        time.sleep(0.1)


def _runs(paper):
    return paper.record.read_text().count("compile ") if paper.record.exists() else 0


def _compiles(paper):
    """What the page asked to be made: True for each by itself."""
    asked = [one for one in paper.asked if one.url.split("?")[0].endswith("api/compile")]
    return [json.loads(one.post_data).get("by_itself", False) for one in asked]


def _whole(page):
    page.locator(LIST).select_option("*")


def _a_section(page):
    page.locator(LIST).select_option(
        page.locator(ONE_SECTION).first.get_attribute("value")
    )


def _whole_and_done(paper, page):
    with page.expect_response(lambda one: _said_done(one), timeout=60_000):
        _whole(page)


def _said_done(response):
    if not response.url.split("?")[0].endswith("api/compile/status"):
        return False
    said = response.json()
    return not said["compiling"] and bool(said["result"])


@pytest.fixture
def paper(tmp_path, browser, placed, environ, request):  # noqa: F811
    environ["SCITEX_WRITER_COMPILE_BY_ITSELF"] = getattr(request, "param", "1")
    engine = placed.parent / "engine/compile.sh"
    engine.write_text(engine.read_text() + MORE)
    (tmp_path / "of-the-page").mkdir()
    with _paper(tmp_path / "of-the-page", browser, compiling=True) as paper:
        _build_valid_project(paper.root)
        paper.record = placed
        yield paper


@pytest.fixture
def slow(paper):
    """Its PDF takes long."""
    paper.number = f"41.{time.time_ns()}"
    (paper.root / "config/slow.yaml").write_text(paper.number)
    yield paper


def test_choosing_the_whole_paper_makes_its_pdf(paper):
    # Arrange
    page = paper.open(HERE)
    # Act
    _whole_and_done(paper, page)
    # Assert
    assert (_compiles(paper), _runs(paper)) == ([True], 1)


def test_the_same_text_is_not_made_twice(paper):
    # Arrange
    page = paper.open(HERE)
    _whole_and_done(paper, page)
    _a_section(page)
    # Act
    with page.expect_response(lambda one: one.url.split("?")[0].endswith("api/compile")):
        _whole(page)
    page.wait_for_timeout(1500)
    # Assert
    assert _runs(paper) == 1


def test_a_changed_text_is_made_again(paper):
    # Arrange
    page = paper.open(HERE)
    _whole_and_done(paper, page)
    _a_section(page)
    paper.methods.write_text("\\section{Methods}\nWe looked again.\n")
    # Act
    _whole_and_done(paper, page)
    # Assert
    assert _runs(paper) == 2


def test_the_button_is_heard_while_it_is_made_by_itself(slow):
    # Arrange
    page = slow.open(HERE)
    _whole(page)
    _until(lambda: _runs(slow) == 1)
    (slow.root / "config/slow.yaml").unlink()
    # Act
    with page.expect_response(_said_done, timeout=60_000) as answer:
        page.locator(BUTTON).click()
    # Assert
    assert (_compiles(slow), answer.value.json()["called_off"]) == ([True, False], False)


def test_it_ends_when_the_page_is_left(slow):
    # Arrange
    page = slow.open(HERE)
    _whole(page)
    engine = ["pgrep", "-f", slow.number]
    _until(lambda: subprocess.run(engine, capture_output=True).returncode == 0)
    begun = time.monotonic()
    # Act
    page.close()
    _until(lambda: subprocess.run(engine, capture_output=True).returncode == 1)
    # Assert
    assert time.monotonic() - begun < 30


def test_a_failure_opens_no_log(paper):
    # Arrange
    engine = paper.record.parent / "engine/compile.sh"
    engine.write_text(engine.read_text() + "exit 1\n")
    page = paper.open(HERE)
    # Act
    _whole_and_done(paper, page)
    page.wait_for_timeout(500)
    # Assert
    assert not page.locator("#log-content").is_visible()


@pytest.mark.parametrize("paper", [""], indirect=True)
def test_without_the_setting_the_page_asks_for_nothing(paper):
    # Arrange
    page = paper.open(HERE)
    # Act
    _whole(page)
    page.wait_for_timeout(2500)
    # Assert
    assert _compiles(paper) == []
