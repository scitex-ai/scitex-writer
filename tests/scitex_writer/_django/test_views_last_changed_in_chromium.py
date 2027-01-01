"""On a phone the list of sections says who changed each one last."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_since_read_in_chromium import (  # noqa: F401 - fixtures
    _bob_changes_while_ada_is_away,
    browser,
    site,
)
from .test_views_two_editors_in_chromium import wait_saved, write

FILES = "#writer-mobile-panes [data-mobile-pane=files]"
ROW = "#writer-mobile-section-list .writer-section-item"
pytestmark = pytest.mark.timeout(400)


def test_the_row_names_who_changed_the_section_last(site):  # noqa: F811
    # Arrange
    _bob_changes_while_ada_is_away(site)
    phone = site.visit("1", "ja-JP", width=390, height=844)
    # Act
    phone.locator("#writer-mobile-panes [data-mobile-pane=files]").click()
    note = phone.locator(f"{ROW} .writer-section-last").first
    note.wait_for()
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        phone.screenshot(path=f"{pictures}/last-changed.png")
    # Assert
    assert "Bob" in note.inner_text()


def test_a_change_while_the_page_is_open_is_in_the_list_when_it_is_opened(site):  # noqa: F811
    # Arrange
    phone = site.visit("1", width=390, height=844)
    bob = site.visit("2")
    write(bob, "Bob adds this.")
    wait_saved(bob)
    # Act
    phone.locator(FILES).click()
    note = phone.locator(f"{ROW} .writer-section-last").first
    note.wait_for()
    # Assert
    assert "Bob" in note.inner_text()


def test_a_computer_shows_it_beside_the_open_section(site):  # noqa: F811
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    # Act
    note = ada.locator(".writer-open-section-last")
    note.wait_for()
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        ada.screenshot(path=f"{pictures}/last-changed-wide.png")
    # Assert
    assert "Bob" in note.inner_text()


def test_after_an_own_change_it_is_no_longer_the_other_person(site):  # noqa: F811
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    ada.locator(".writer-open-section-last").get_by_text("Bob").wait_for()
    # Act
    write(ada, "Ada adds this.")
    wait_saved(ada)
    note = ada.locator(".writer-open-section-last").get_by_text("You")
    note.wait_for()
    # Assert
    assert note.is_visible()
