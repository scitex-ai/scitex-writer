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

BOX = ".annot-text"
REPLY = ".annot-reply textarea"
STATE = ".annot-only-here"
PHONE = {"width": 390, "height": 844}
PDF_BUTTON = "#writer-mobile-panes [data-mobile-pane=preview]"
NEW = PDF_BUTTON + " [data-new-comments]"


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
    phone.locator(PDF_BUTTON).click()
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


def _asked(paper):
    """Ada has asked something, and Bob has it open."""
    ada = paper.open("1")
    _comment(ada, "Why seven days?")
    ada.wait_for_timeout(1000)
    _wait_kept(ada)
    bob = paper.open("2")
    bob.locator(".annot-row").wait_for()
    return ada, bob


def _answer(page, words):
    page.locator(".annot-answer-it").first.click()
    page.locator(REPLY).fill(words)
    page.locator(".annot-reply button").click()


def _said(page):
    return page.locator(".annot-answer .annot-words").all_inner_texts()


def test_two_people_answer_each_other(paper):
    # Arrange
    ada, bob = _asked(paper)
    # Act
    _answer(bob, "Seven days are one cycle.")
    ada.locator(".annot-answer").wait_for()
    _answer(ada, "Thank you.")
    bob.locator(".annot-answer").nth(1).wait_for()
    # Assert
    assert _said(ada) == _said(bob) == ["Seven days are one cycle.", "Thank you."]


def test_an_answer_reaches_the_paper_when_the_site_is_back(paper):
    # Arrange
    ada, bob = _asked(paper)
    bob.route("**/api/comments*", lambda route: route.abort())
    _answer(bob, "Seven days are one cycle.")
    bob.locator(STATE).get_by_text("Not saved yet").wait_for()
    # Act
    bob.unroute("**/api/comments*")
    ada.locator(".annot-answer").wait_for()
    # Assert
    assert _said(ada) == ["Seven days are one cycle."]


@pytest.mark.parametrize("left", [True, False], ids=["left", "cursor in it"])
def test_half_an_answer_stays_while_somebody_else_answers(paper, left):
    # Arrange
    ada, bob = _asked(paper)
    bob.locator(".annot-answer-it").click()
    bob.locator(REPLY).fill("Seven days are")
    bob.evaluate("left => left && document.activeElement.blur()", left)
    _answer(ada, "Somebody there?")
    bob.locator(".annot-answer").wait_for()
    # Act
    bob.keyboard.type(" one cycle.")
    # Assert: who left the box types nowhere, the others where they were
    words = "Seven days are" if left else "Seven days are one cycle."
    assert bob.locator(REPLY).input_value() == words


@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
def test_on_a_phone_the_box_to_answer_fits(answered, locale):
    # Arrange
    phone = answered.open("1", viewport=PHONE, locale=locale)
    phone.locator(PDF_BUTTON).click()
    # Act
    phone.locator(".annot-answer-it").click()
    phone.locator(REPLY).fill("Thank you. I add it to the legend.")
    phone.locator(".annot-reply").scroll_into_view_if_needed()
    _picture(phone, f"reply-phone-{locale}")
    send = phone.locator(".annot-reply button").bounding_box()
    # Assert
    assert send["x"] + send["width"] <= PHONE["width"]


def test_on_a_phone_an_answer_is_read_without_moving_sideways(answered):
    # Arrange
    phone = answered.open("1", viewport=PHONE)
    phone.locator(PDF_BUTTON).click()
    # Act
    phone.locator(".annot-answer").scroll_into_view_if_needed()
    _picture(phone, "answer-phone")
    wide = phone.evaluate("document.documentElement.scrollWidth")
    # Assert
    assert wide <= PHONE["width"]


@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
def test_who_writes_on_a_phone_sees_at_the_pdf_that_somebody_answered(answered, locale):
    # Arrange: the text is open, and the comments are not
    phone = answered.open("1", viewport=PHONE, locale=locale)
    # Act
    phone.locator(NEW).wait_for()
    _picture(phone, f"new-phone-{locale}")
    # Assert
    assert phone.locator(NEW).inner_text() == "1"


def test_a_reply_reaches_the_phone_that_posted_without_reloading(paper):
    # Arrange
    ada, bob = _asked(paper)
    ada.set_viewport_size(PHONE)
    ada.locator('#writer-mobile-panes [data-mobile-pane="editor"]').click()

    # Act
    _answer(bob, "Seven days are one cycle.")
    ada.locator(NEW).wait_for(timeout=10_000)
    count = ada.locator(NEW).inner_text()
    _picture(ada, "new-reply-open-phone")
    ada.locator(PDF_BUTTON).click()
    ada.locator(".annot-answer").wait_for()
    ada.locator(NEW).wait_for(state="hidden")

    # Assert
    assert (count, _said(ada)) == ("1", ["Seven days are one cycle."])


def test_the_number_goes_when_the_comments_have_been_seen(answered):
    # Arrange
    phone = answered.open("1", viewport=PHONE)
    phone.locator(NEW).wait_for()
    phone.locator(PDF_BUTTON).click()
    phone.locator(NEW).wait_for(state="hidden")
    # Act: the next visit
    phone.reload()
    phone.locator(".annot-row").wait_for(state="attached")
    phone.wait_for_timeout(1000)
    # Assert
    assert not phone.locator(NEW).is_visible()


def test_words_marked_in_an_answer_stay_marked_while_nothing_new_comes(answered):
    # Arrange
    page = answered.open("1")
    page.locator(".annot-answer .annot-words").wait_for()
    page.evaluate(
        "getSelection().selectAllChildren(document.querySelector('.annot-answer .annot-words'))"
    )
    # Act: the page asks twice whether there is something new
    for _ in range(2):
        with page.expect_response("**/api/comments*"):
            pass
    page.wait_for_timeout(200)
    # Assert
    assert "one cycle" in page.evaluate("getSelection().toString()")
