"""The first steps of a newcomer in the editor, in a real browser.

The built page and the standalone server as its own process. Skipped where
Playwright or its Chromium is not installed.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_views_two_editors_in_chromium import (
    chromium,
    make_manuscript,
    open_editor,
    writer_server,
)

pytestmark = pytest.mark.timeout(400)


@pytest.fixture(scope="module")
def browser():
    with chromium() as opened:
        yield opened


@pytest.fixture
def page(browser, tmp_path):
    root = tmp_path / "manuscript"
    make_manuscript(root)
    with writer_server(root) as address:
        yield open_editor(browser, address)


def test_ctrl_a_selects_the_whole_text(page):
    # Arrange
    page.locator(".editor-container .view-line").last.click()
    # Act: what is typed takes the place of what is selected.
    page.keyboard.press("Control+a")
    page.keyboard.type("New")
    page.wait_for_function(
        "() => document.querySelector('.editor-container .view-lines')"
        ".textContent.includes('New')"
    )
    # Assert
    assert page.locator(".editor-container .view-lines").inner_text().strip() == "New"


# EOF
