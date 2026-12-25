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
    CONTENTS,
    PATIENCE_MS,
    REPO,
    chromium,
    make_manuscript,
    open_editor,
    wait_saved,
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


#: The introduction of a new project, and the sample text in it.
_SECTION = (REPO / CONTENTS / "introduction.tex").read_text()
_SAMPLE = next(line for line in _SECTION.splitlines() if line.startswith("Replace"))
_HAS_SAMPLE = "document.querySelector('.view-lines')?.textContent.includes('Replace')"


def _lines(page) -> str:
    text = page.locator(".editor-container .view-lines").inner_text()
    return text.replace("\xa0", " ").strip()


@pytest.fixture
def new_section(browser, tmp_path):
    """The editor with a section as a new project has it."""
    root = tmp_path / "manuscript"
    make_manuscript(root).write_text(_SECTION)
    # The paper that prints the section: a sample text is left out of it.
    (root / "01_manuscript" / "base.tex").write_text(
        "\\begin{document}\n\\input{./01_manuscript/contents/introduction}\n"
        "\\end{document}\n"
    )
    with writer_server(root) as address:
        opened = browser.new_context(locale="en-US").new_page()
        opened.set_default_timeout(PATIENCE_MS)
        opened.goto(address)
        opened.wait_for_function(f"() => {_HAS_SAMPLE}")
        opened.wait_for_timeout(1500)
        opened.section = root / CONTENTS / "introduction.tex"
        yield opened


def _write_over(page, words):
    page.locator(".editor-container .view-line").first.click()
    page.keyboard.press("Control+a")
    page.keyboard.type(words, delay=20)
    page.wait_for_timeout(1500)
    wait_saved(page)


def test_a_new_section_shows_no_latex_around_the_text(new_section):
    # Arrange
    expected = _SAMPLE.split()
    # Act: long lines are broken on the screen.
    lines = _lines(new_section)
    # Assert
    assert "".join(lines.split()) == "".join(expected)


def test_a_new_section_says_that_its_text_is_a_sample(new_section):
    # Arrange
    sample = new_section.locator(".section-sample:visible")
    # Act
    words = sample.all_inner_texts()
    # Assert
    assert words == ["This is a sample text. You can delete it."]


def test_writing_over_the_sample_keeps_the_lines_around_it(new_section):
    # Arrange
    expected = _SECTION.replace(_SAMPLE, "We slept.")
    # Act
    _write_over(new_section, "We slept.")
    # Assert
    assert new_section.section.read_text() == expected


def test_the_sentence_about_the_sample_goes_with_the_sample(new_section):
    # Arrange
    sample = new_section.locator(".section-sample")
    # Act
    _write_over(new_section, "We slept.")
    # Assert
    assert [sample.count(), sample.is_visible()] == [1, False]


def test_the_latex_of_a_section_can_be_shown(new_section):
    # Arrange
    button = new_section.locator(".front-matter-toggle:visible")
    # Act
    words = button.all_inner_texts()
    if words:
        button.click()
    new_section.wait_for_timeout(500)
    # Assert
    assert (words, "\\section{Introduction}" in _lines(new_section)) == (["Edit as LaTeX"], True)


# EOF
