"""Approving the paper as it is now, on the page."""

from __future__ import annotations

import os

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_since_read_in_chromium import browser, site  # noqa: F401 - fixtures
from .test_views_two_editors_in_chromium import wait_saved, write

BOX = ".approvals:not(.people-card)"
pytestmark = pytest.mark.timeout(400)


def _approvals(site, account, locale="en-US", width=390, height=844):  # noqa: F811
    page = site.visit(account, locale, width=width, height=height)
    page.locator("#writer-mobile-panes [data-mobile-pane=more]").click()
    page.locator("#btn-approve").click()
    page.locator(f"{BOX} button").wait_for()
    return page


def _approve(page):
    page.locator(BOX).get_by_role("button", name="Approve this version").click()
    page.locator(f"{BOX} .is-approved").wait_for()


def test_who_approved_is_shown_to_the_next_person(site):  # noqa: F811
    # Arrange
    _approve(_approvals(site, "1"))
    # Act
    bob = _approvals(site, "2")
    # Assert
    assert "approved" in bob.locator(f"{BOX} li").inner_text()


def test_after_a_change_it_is_open_again(site):  # noqa: F811
    # Arrange
    _approve(_approvals(site, "1"))
    site.section.write_text("Another Introduction.")
    # Act
    ada = _approvals(site, "1")
    # Assert
    assert "open again" in ada.locator(f"{BOX} li").inner_text()


def test_a_text_that_changed_while_it_was_read_is_not_approved(site):  # noqa: F811
    # Arrange
    ada = _approvals(site, "1")
    site.section.write_text("Another Introduction.")
    # Act
    ada.locator(f"{BOX} button").click()
    note = ada.locator(f"{BOX} [role=status]")
    note.wait_for()
    # Assert
    assert (note.inner_text()[:28], ada.locator(f"{BOX} li").count()) == (
        "The paper changed meanwhile.",
        0,
    )


def test_an_approval_can_be_taken_back(site):  # noqa: F811
    # Arrange
    ada = _approvals(site, "1")
    _approve(ada)
    # Act
    ada.locator(BOX).get_by_role("button", name="Take my approval back").click()
    ada.locator(BOX).get_by_role("button", name="Approve this version").wait_for()
    # Assert
    assert ada.locator(f"{BOX} .is-approved").count() == 0


def test_who_is_no_author_is_told_so(site):  # noqa: F811
    # Arrange
    ada = _approvals(site, "1")
    refusal = {"error": "Only an author approves", "code": "not_an_author"}
    ada.route(
        "**/api/approvals*",
        lambda route: (
            route.fulfill(status=403, json=refusal)
            if route.request.method == "POST"
            else route.continue_()
        ),
    )
    # Act
    ada.locator(f"{BOX} button").click()
    note = ada.locator(f"{BOX} [role=status]")
    note.wait_for()
    # Assert
    assert note.inner_text() == "Only an author of this paper can approve it."


def test_on_a_phone_everything_fits(site):  # noqa: F811
    # Arrange
    _approve(_approvals(site, "2"))
    phone = _approvals(site, "1", "ja-JP")
    phone.locator(".people-card li, .people-card p").first.wait_for()
    # Act
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        phone.screenshot(path=f"{pictures}/approvals-phone.png")
    # Assert
    assert phone.evaluate("() => document.documentElement.scrollWidth") <= 390


def test_a_new_text_of_ones_own_opens_it_again_too(site):  # noqa: F811
    # Arrange
    _approve(_approvals(site, "1"))
    wide = site.visit("1")
    # Act
    write(wide, "One more.")
    wait_saved(wide)
    # Assert
    assert "open again" in _approvals(site, "1").locator(f"{BOX} li").inner_text()
