"""Figures and tables are cards with a picture; one is dragged into the text."""

from __future__ import annotations

import base64

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from . import test_views_two_editors_in_chromium as two  # noqa: E402
from .test_views_page_languages_in_chromium import paper  # noqa: E402, F401
from .test_views_two_editors_in_chromium import browser  # noqa: E402, F401

pytestmark = pytest.mark.timeout(400)

DOT = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
CARD = "#insert-panel .insert-item"


@pytest.fixture
def figures(paper):  # noqa: F811
    """A paper with one figure, and a project with another one."""
    media = paper.root / two.CONTENTS / "figures/caption_and_media"
    media.mkdir(parents=True, exist_ok=True)
    (media / "01_leaves.png").write_bytes(DOT)
    (media / "01_leaves.tex").write_text(
        "\\caption{\\textbf{Leaves of basil.} Three weeks.}\n\\label{fig:01_leaves}\n"
    )
    page = paper.open()
    page.locator('#insert-bar [data-pane="fig"]').click()
    page.locator(CARD, has_text="Leaves of basil").wait_for()
    yield page


def _drag(page, name):
    page.locator(CARD, has_text=name).drag_to(
        page.locator(".editor-container .view-line").last
    )


def test_a_card_has_the_caption_and_a_picture(figures):
    # Arrange
    card = figures.locator(CARD, has_text="Leaves of basil. Three weeks.")
    # Act
    wide = card.locator("img").evaluate(
        "async (image) => { await image.decode(); return image.naturalWidth; }"
    )
    # Assert
    assert wide > 0


def test_a_card_has_no_button(figures):
    # Arrange
    buttons = figures.locator(f"{CARD} button")
    # Act
    count = buttons.count()
    # Assert
    assert count == 0


def test_a_figure_dragged_into_the_text_is_referred_to(figures):
    # Arrange
    page = figures
    # Act
    _drag(page, "Leaves of basil")
    # Assert
    assert "\\ref{fig:01_leaves}" in two.shown(page)


# EOF
