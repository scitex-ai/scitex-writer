#!/usr/bin/env python3
"""Telling us about a problem: the person sees the text, and nothing leaves by itself."""

import pytest

from .test_views_page_languages_in_chromium import browser, paper  # noqa: F401

pytestmark = pytest.mark.timeout(400)

OPEN = '#insert-bar [data-pane="details"]'
REPORT = '.details-card[data-id="help"] .report-problem-open'
TEXT = ".report-problem-text"
GO = ".report-problem-actions .btn-primary"
SECRET = "The pots stood by the window"


@pytest.fixture
def page(paper):  # noqa: F811
    """A page whose contact page is an empty one of ours."""
    page = paper.open(viewport={"width": 1440, "height": 900})
    page.context.route(
        "**/contact/", lambda route: route.fulfill(content_type="text/html", body="ok")
    )
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.locator(OPEN).click()
    yield page


def test_nothing_leaves_the_browser_before_the_person_agrees(page):
    # Arrange
    sent = []
    page.context.on("request", lambda one: sent.append((one.url, one.post_data or "")))
    page.locator(REPORT).click()
    # Act
    page.locator(TEXT).fill(SECRET)
    page.wait_for_timeout(3000)
    leaving = [one for one in sent if "contact" in one[0] or SECRET in one[0] + one[1]]
    # Assert
    assert leaving == []


def test_going_back_takes_the_text_away(page):
    # Arrange
    page.locator(REPORT).click()
    # Act
    page.locator(".report-problem-actions .btn").first.click()
    # Assert
    assert page.locator(TEXT).count() == 0


def test_the_text_of_the_paper_is_not_in_the_report(page):
    # Arrange
    text = page.evaluate("window.monaco.editor.getModels()[0].getValue()")
    page.locator(REPORT).click()
    # Act
    report = page.locator(TEXT).input_value()
    # Assert
    assert not [one for one in text.splitlines() if one.strip() and one in report]


def test_the_person_carries_the_very_text_to_the_contact_page(page):
    # Arrange
    page.locator(REPORT).click()
    page.locator(TEXT).fill(SECRET)
    # Act
    with page.context.expect_page() as opened:
        page.locator(GO).click()
    copied = page.evaluate("navigator.clipboard.readText()")
    # Assert
    assert (opened.value.url.endswith("/contact/"), copied) == (True, SECRET)


def test_the_address_of_the_contact_page_carries_nothing(page):
    # Arrange
    page.locator(REPORT).click()
    # Act
    with page.context.expect_page() as opened:
        page.locator(GO).click()
    # Assert
    assert "?" not in opened.value.url
