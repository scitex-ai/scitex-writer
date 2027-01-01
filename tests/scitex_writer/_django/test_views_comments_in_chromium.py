"""Comments beside the PDF stay with the paper: real browsers, two people."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from scitex_writer._utils._comments import Comments
from scitex_writer._utils._workspace_files import WorkspaceFiles

from .test_views_in_use_in_chromium import shared  # noqa: E402, F401
from .test_views_two_editors_in_chromium import browser  # noqa: E402, F401

pytestmark = pytest.mark.timeout(400)

BOX = ".annot-row textarea"
STATE = ".annot-only-here"
PHONE = {"width": 390, "height": 844}


def _pdf(words: str) -> bytes:
    """One sheet with one line."""
    stream = f"BT /F1 24 Tf 72 700 Td ({words}) Tj ET".encode()
    parts = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R"
        b"/Resources<</Font<</F1 5 0 R>>>>>>",
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    data, places = b"%PDF-1.4\n", []
    for number, part in enumerate(parts, 1):
        places.append(len(data))
        data += b"%d 0 obj%s endobj\n" % (number, part)
    table = b"".join(b"%010d 00000 n \n" % place for place in places)
    size = len(parts) + 1
    return data + (
        b"xref\n0 %d\n0000000000 65535 f \n%strailer<</Size %d/Root 1 0 R>>\n"
        b"startxref\n%d\n%%%%EOF" % (size, table, size, len(data))
    )


@pytest.fixture
def paper(shared):  # noqa: F811
    (shared.paper / "01_manuscript/manuscript.pdf").write_bytes(_pdf("Mice slept."))
    yield shared


def _comment(page, words):
    """A right click on the PDF, a kind from the menu, and words."""
    page.locator("#pdf-container canvas").first.wait_for()
    page.locator("#btn-pdf-menu").click()
    page.get_by_role("menuitem", name="Markup", exact=True).click()
    # A place on the sheet, whatever layer lies on top there.
    sheet = page.locator("#pdf-container canvas").first.bounding_box()
    page.mouse.click(sheet["x"] + 120, sheet["y"] + 120, button="right")
    page.locator(".ctx-menu-item", has_text="Question").click()
    page.locator(BOX).fill(words)


def _wait_kept(page):
    page.locator(STATE).get_by_text("kept with the paper").wait_for()


def _picture(page, name):
    folder = os.environ.get("SCITEX_WRITER_TEST_PICTURES")
    if folder:
        page.screenshot(path=Path(folder) / f"comments-{name}.png")


def test_a_comment_is_there_after_the_page_was_loaded_again(paper):
    # Arrange
    page = paper.open("1")
    _comment(page, "Why seven days?")
    page.wait_for_timeout(1000)
    _wait_kept(page)
    # Act
    page.reload()
    page.locator(BOX).wait_for()
    _picture(page, "wide")
    # Assert
    assert page.locator(BOX).input_value() == "Why seven days?"


def test_another_person_sees_the_comment_with_the_name(paper):
    # Arrange
    ada = paper.open("1")
    _comment(ada, "Why seven days?")
    ada.wait_for_timeout(1000)
    _wait_kept(ada)
    # Act
    bob = paper.open("2")
    bob.locator(".annot-row").wait_for()
    # Assert
    assert "Ada" in bob.locator(".annot-who").inner_text()


def test_who_may_only_read_is_told_that_the_words_are_not_saved(paper):
    # Arrange
    rita = paper.open("3")
    # Act
    _comment(rita, "I may only read.")
    rita.locator(STATE).get_by_text("could not be saved").wait_for()
    # Assert
    assert rita.locator(BOX).input_value() == "I may only read."


def test_on_a_phone_the_comment_is_read_without_moving_sideways(paper):
    # Arrange
    ada = paper.open("1")
    _comment(ada, "Why seven days? " * 8)
    ada.wait_for_timeout(1000)
    _wait_kept(ada)
    # Act
    phone = paper.open("2", viewport=PHONE)
    phone.locator("[data-mobile-pane=pdf], #mobile-tab-pdf").or_(
        phone.get_by_role("button", name="PDF", exact=True)
    ).first.click()
    phone.locator(".annot-row").wait_for()
    _picture(phone, "phone")
    wide = phone.evaluate("document.documentElement.scrollWidth")
    # Assert
    assert wide <= PHONE["width"]


def test_a_long_comment_of_somebody_else_is_shown_whole(paper):
    # Arrange
    ada = paper.open("1")
    _comment(ada, "Why seven days? " * 20)
    ada.wait_for_timeout(1000)
    _wait_kept(ada)
    # Act
    bob = paper.open("2")
    words = bob.locator(".annot-words")
    words.wait_for()
    # Assert
    assert words.evaluate("e => e.scrollHeight - e.clientHeight") <= 1


@pytest.fixture
def answered(paper):
    """A comment of Ada; an agent with the key of Bob has answered it."""
    ada = paper.open("1")
    _comment(ada, "Why seven days?")
    ada.wait_for_timeout(1000)
    _wait_kept(ada)
    comments = Comments(WorkspaceFiles(paper.paper.resolve()))
    number = comments.all()[0]["id"]
    comments.edit(number, {"answer": "Seven days are one cycle. " * 6}, "2", True)
    yield paper


@pytest.mark.parametrize("reader", ["1", "2"], ids=["who asked", "somebody else"])
def test_an_answer_stands_below_with_who_gave_it(answered, reader):
    # Arrange
    page = answered.open(reader)
    # Act
    answer = page.locator(".annot-row .annot-answer").inner_text()
    # Assert
    assert ("Bob" in answer, "(agent)" in answer, "one cycle" in answer) == (True,) * 3


def test_on_a_phone_an_answer_is_read_without_moving_sideways(answered):
    # Arrange
    phone = answered.open("1", viewport=PHONE)
    phone.locator("[data-mobile-pane=pdf], #mobile-tab-pdf").or_(
        phone.get_by_role("button", name="PDF", exact=True)
    ).first.click()
    # Act
    phone.locator(".annot-answer").scroll_into_view_if_needed()
    _picture(phone, "answer-phone")
    wide = phone.evaluate("document.documentElement.scrollWidth")
    # Assert
    assert wide <= PHONE["width"]
