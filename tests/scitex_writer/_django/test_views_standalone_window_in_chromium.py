"""The standalone editor fills the window, and nothing covers the line above the PDF.

Real server, real browser, at a laptop's, a big screen's and a phone's size.
Skipped where Playwright or its Chromium is not installed.
"""

from __future__ import annotations

import pytest

from .test_views_two_editors_in_chromium import (
    chromium,
    make_manuscript,
    open_editor,
    writer_server,
)

SIZES = [(1440, 900), (1920, 1080), (390, 844)]

pytestmark = pytest.mark.timeout(400)


@pytest.fixture
def editor(tmp_path):
    """Opens the editor of one manuscript at a window size."""
    root = tmp_path / "manuscript"
    contents = make_manuscript(root).parent
    # A heading with nothing under it: a section that is left out of the PDF.
    (contents / "methods.tex").write_text("\\section{Methods}\n")
    (root / "01_manuscript" / "base.tex").write_text(
        "\\begin{document}\n\\input{./01_manuscript/contents/methods}\n\\end{document}\n"
    )
    with writer_server(root) as address, chromium() as browser:
        yield lambda width, height: open_editor(
            browser, address, viewport={"width": width, "height": height}
        )


@pytest.mark.parametrize("width,height", SIZES)
def test_the_editor_reaches_the_bottom_of_the_window(editor, width, height):
    # Arrange
    page = editor(width, height)
    # Act
    bottom = page.evaluate(
        "() => document.querySelector('.writer-app').getBoundingClientRect().bottom"
    )
    # Assert
    assert abs(bottom - height) <= 1


@pytest.mark.parametrize("width,height", SIZES[:2])
def test_the_bar_with_the_menu_button_does_not_cover_the_line(editor, width, height):
    # Arrange
    page = editor(width, height)
    line = page.locator(".left-out-line")
    line.wait_for()
    # Act
    bars = page.evaluate(
        """() => ['.preview-header', '#annot-toolbar'].map(
          (bar) => document.querySelector(bar).getBoundingClientRect().bottom)"""
    )
    # Assert
    assert line.bounding_box()["y"] >= max(bars)
