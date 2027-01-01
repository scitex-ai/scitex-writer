"""Two co-authors can propose and review a change without replacing the draft."""

import os

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_comments_in_chromium import _comment, _wait_kept, paper  # noqa: E402, F401
from .test_views_in_use_in_chromium import shared  # noqa: E402, F401
from .test_views_since_read_in_chromium import browser, site  # noqa: E402, F401
from .test_views_two_editors_in_chromium import TEXT  # noqa: E402

BEFORE = "We measured sleep in mice."
AFTER = "We observed sleep in mice during the day."


def _proposals(site, who):  # noqa: F811
    page = site.visit(who, width=390, height=844)
    _open_dialog(page)
    return page


def _open_dialog(page):
    page.locator("#writer-mobile-panes [data-mobile-pane=more]").click()
    page.locator("#btn-approve").click()
    page.get_by_role("button", name="Paragraph proposals").click()


def test_two_coauthors_review_a_paragraph_on_a_phone(site):  # noqa: F811
    # Arrange
    ada = _proposals(site, "1")
    ada.get_by_label("Original paragraph").fill(BEFORE)
    ada.get_by_label("Proposed paragraph").fill(AFTER)
    ada.get_by_role("button", name="Submit proposal").click()
    ada.get_by_text("Proposal saved for review").wait_for()
    # Act
    bob = _proposals(site, "2")
    bob.get_by_role("button", name="Accept", exact=True).click()
    bob.get_by_role("button", name="Read accepted section").click()
    saved = bob.locator(".writer-proposals article pre").last
    saved.wait_for()
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        bob.screenshot(path=f"{pictures}/review-proposal-390.png")
    # Assert
    assert (saved.inner_text().strip(), site.section.read_text()) == (
        TEXT.replace(BEFORE, AFTER).strip(),
        TEXT,
    )


def test_a_conversation_uses_the_same_review_as_other_proposals(paper):  # noqa: F811
    # Arrange
    ada = paper.open("1")
    _comment(ada, "Clarify what was observed.")
    _wait_kept(ada)
    ada.get_by_role("button", name="Propose a paragraph change").click()
    ada.get_by_label("Original paragraph").fill(BEFORE)
    ada.get_by_label("Proposed paragraph").fill(AFTER)
    # Act
    ada.get_by_role("button", name="Submit proposal").click()
    ada.get_by_text("Proposal saved for review").wait_for()
    bob = paper.open("2")
    bob.get_by_role("button", name="Propose a paragraph change").click()
    proposal = bob.locator(".writer-proposals article").get_by_text(AFTER)
    proposal.wait_for()
    # Assert
    assert proposal.inner_text() == AFTER


def test_an_open_page_cannot_base_a_proposal_on_a_later_disk_version(site):  # noqa: F811
    # Arrange
    other = site.section.with_name("methods.tex")
    other.write_text("We measured resting time.\n")
    ada = site.visit("1", width=390, height=844)
    other.write_text("We observed resting time.\n")
    # Act
    _open_dialog(ada)
    ada.get_by_label("Original paragraph").fill(BEFORE)
    ada.get_by_label("Proposed paragraph").fill(AFTER)
    ada.get_by_role("button", name="Submit proposal").click()
    message = ada.get_by_role("dialog").get_by_role("status")
    message.get_by_text("The manuscript changed").wait_for()
    # Assert
    assert message.inner_text() == (
        "The manuscript changed. Review it and submit a new proposal."
    )
