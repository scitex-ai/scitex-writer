"""A message about a place in the text, on the real page in a real browser.

It leads to the file it names. A file that is no section of the paper, such as
the style, is not opened here: the text that is open stays where it is.
"""

from __future__ import annotations

import json

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_page_languages_in_chromium import (  # noqa: E402, F401 - and fixtures
    CONTENTS,
    _wait_for,
    browser,
    compiling_paper,
)

pytestmark = pytest.mark.timeout(400)

STYLE = "00_shared/latex_styles/packages.tex"
PLACE = ".compile-diag-jump"
SAID = ".jump-not-opened"
CURSOR = "window.monaco.editor.getEditors()[0].getPosition().lineNumber"
PHONE = {"viewport": {"width": 390, "height": 844}, "has_touch": True, "is_mobile": True}


def _message_about(paper, file, line, **options):
    """The page is open, and its last compile had something to say about ``file``."""
    item = {
        "severity": "error", "cause": "undefined-control-sequence", "file": file,
        "message": "Undefined control sequence.", "hint": "Correct the command.",
        "context": "", "line": line,
    }  # fmt: skip
    answer = {
        "success": False,
        "error": "The compile failed",
        "failure": {"reason": "latex-error", "title": "LaTeX stopped",
                    "next_step": "Look at the list"},
        "diagnostics": {
            "status": {"kind": "failed", "code": 1, "message": ""},
            "report": {"package": "", "ok": False, "checks": [], "summary": ""},
            "items": [item], "log_path": None,
        },
    }  # fmt: skip
    page = paper.open(**options)
    page.route(
        "**/api/preview*",
        lambda route: route.fulfill(
            content_type="application/json", body=json.dumps(answer)
        ),
    )
    # The page asks for the section's PDF by itself; the log is opened by hand.
    page.reload()
    page.wait_for_selector(PLACE, state="attached")
    page.evaluate("document.querySelector('#btn-toggle-log').click()")
    page.wait_for_selector(PLACE)
    return page


def test_a_message_about_the_style_leaves_the_open_text_alone(compiling_paper):
    # Arrange
    page = _message_about(compiling_paper, STYLE, 2)
    before = page.evaluate(CURSOR)
    # Act
    page.locator(PLACE).click()
    page.wait_for_timeout(1000)
    # Assert
    assert page.evaluate(CURSOR) == before


@pytest.mark.parametrize("options", [{}, PHONE], ids=["wide", "phone"])
def test_the_message_says_that_the_file_is_not_opened_here(compiling_paper, options):
    # Arrange
    page = _message_about(compiling_paper, STYLE, 2, **options)
    # Act
    page.locator(PLACE).click()
    # Assert
    assert page.locator(SAID).inner_text() == (
        "This file is not a section of the paper, so it cannot be opened here."
    )


def test_a_second_press_does_not_say_it_twice(compiling_paper):
    # Arrange
    page = _message_about(compiling_paper, STYLE, 2)
    page.locator(PLACE).click()
    page.wait_for_selector(SAID)
    # Act
    page.locator(PLACE).click()
    page.wait_for_timeout(500)
    # Assert
    assert page.locator(SAID).count() == 1


@pytest.mark.parametrize("options", [{}, PHONE], ids=["wide", "phone"])
def test_a_message_about_a_section_shows_its_text(compiling_paper, options):
    # Arrange
    page = _message_about(compiling_paper, f"{CONTENTS}/methods.tex", 2, **options)
    # Act
    page.locator(PLACE).click()
    _wait_for(page, "We looked at mice.")
    # Assert
    assert page.locator(".editor-container .view-lines").is_visible()
