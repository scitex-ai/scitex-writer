"""A finished paper that lies in the project is brought in, in a real browser.

The built page and the standalone server as its own process. Skipped where
Playwright or its Chromium is not installed.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from test_views_two_editors_in_chromium import (
    CONTENTS,
    PATIENCE_MS,
    chromium,
    make_manuscript,
    open_editor,
    writer_server,
)

pytestmark = pytest.mark.timeout(400)

_MAIN = (
    "\\documentclass{article}\\title{Shade}\\author{A. Visitor}\\begin{document}"
    "\\section{Introduction} Brought in.\\end{document}"
)


@pytest.fixture(scope="module")
def browser():
    with chromium() as opened:
        yield opened


@pytest.fixture
def page(browser, tmp_path):
    """The editor of a project whose files hold the ZIP of a paper."""
    project = tmp_path / "project"
    workspace = project / ".scitex" / "writer"
    make_manuscript(workspace)
    with zipfile.ZipFile(project / "overleaf-project.zip", "w") as archive:
        archive.writestr("main.tex", _MAIN)
    with writer_server(workspace) as address:
        opened = open_editor(browser, address)
        opened.workspace = workspace
        opened.locator(".import-paper-offer").wait_for()
        opened.screenshot(path=tmp_path / "1-offer.png")
        yield opened


def _bring_in(page, folder):
    page.locator(".import-paper-offer .btn-primary").click()
    page.locator(".import-paper .import-paper-found").wait_for()
    page.screenshot(path=folder / "2-what-it-found.png")
    page.locator(".import-paper .btn-primary").click()
    page.locator(".import-paper-place").wait_for()
    page.screenshot(path=folder / "3-done.png")


def test_the_page_offers_the_paper_by_its_name(page):
    # Arrange
    line = page.locator(".import-paper-offer")
    # Act
    words = line.inner_text()
    # Assert
    assert "overleaf-project.zip is in your project" in words


def test_the_paper_is_in_the_project_after_two_clicks(page, tmp_path):
    # Arrange
    section = page.workspace / CONTENTS / "introduction.tex"
    # Act
    _bring_in(page, tmp_path)
    # Assert
    assert "Brought in." in section.read_text()


def test_the_old_text_leaves_the_editor_after_the_import(page, tmp_path):
    # Arrange
    old = page.locator(".view-lines", has_text="We measured sleep")
    # Act
    _bring_in(page, tmp_path)
    old.wait_for(state="hidden", timeout=PATIENCE_MS)
    # Assert
    assert not old.is_visible()


def test_a_file_that_is_no_paper_is_refused_in_words(page, tmp_path):
    # Arrange
    wrong = tmp_path / "old.docx"
    wrong.write_bytes(b"an old .doc")
    page.locator("#btn-import-paper").click()
    # Act
    page.locator(".import-paper input[type=file]").set_input_files(wrong)
    said = page.locator(".import-paper-error")
    said.wait_for(timeout=PATIENCE_MS)
    page.screenshot(path=tmp_path / "4-refused.png")
    # Assert
    assert "Save it in Word as .docx" in said.inner_text()


def test_the_reason_stays_when_the_list_of_papers_comes_late(page, tmp_path):
    # Arrange
    wrong = tmp_path / "old.docx"
    wrong.write_bytes(b"an old .doc")
    asked = []
    page.route(
        "**/api/import/paper*",
        lambda route: (
            asked.append(route) if route.request.method == "GET" else route.continue_()
        ),
    )
    page.locator("#btn-import-paper").click()
    page.locator(".import-paper input[type=file]").set_input_files(wrong)
    said = page.locator(".import-paper-error")
    said.wait_for(timeout=PATIENCE_MS)
    # Act
    asked[0].continue_()
    page.locator(".import-paper-there").wait_for(timeout=PATIENCE_MS)
    # Assert
    assert said.all_inner_texts() != []
