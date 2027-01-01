"""The server has a newer build of the page than the one that is open.

A real browser on the real server; only the name of the build in its answer is another.
"""

from __future__ import annotations

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_two_editors_in_chromium import (  # noqa: E402
    KEPT_TEXTS,
    browser,  # noqa: F401
    chromium,  # noqa: F401
    make_manuscript,
    open_editor,
    shown,
    wait_saved,
    write,
    writer_server,
)

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.usefixtures("one_at_a_time"),
]

LOAD = '.new-page-line [data-choice="loadAgain"]'


@pytest.fixture
def opened(tmp_path, browser):  # noqa: F811
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    with writer_server(root) as address:
        page = open_editor(browser, address)
        page.saves = True

        def answer(route):
            sent = route.request.post_data_json if route.request.post_data else {}
            if "hold" not in sent and "content" in sent and not page.saves:
                return route.abort()
            response = route.fetch()
            if "hold" not in sent or not response.ok:
                return route.fulfill(response=response)
            route.fulfill(response=response, json={**response.json(), "build": "newer"})

        page.newer = lambda: page.route("**/api/file*", answer)
        yield page, section
        page.context.close()


def _load_again(page):
    before = page.evaluate("performance.timeOrigin")
    page.locator(LOAD).click()
    page.wait_for_function("(before) => performance.timeOrigin !== before", arg=before)
    page.locator(".editor-container .view-line", has_text="Introduction").wait_for()


def test_the_page_tells_of_a_newer_one(opened):
    # Arrange
    page, _ = opened
    page.newer()
    # Act
    write(page, " Mine.")
    # Assert
    page.locator(LOAD).wait_for(timeout=30_000)
    assert "Mine." in shown(page)


def test_the_same_build_is_no_news(opened):
    # Arrange
    page, _ = opened
    # Act
    write(page, " Mine.")
    page.wait_for_timeout(18_000)
    # Assert
    assert not page.locator(LOAD).count()


def test_it_is_loaded_when_the_words_are_saved(opened):
    # Arrange
    page, section = opened
    page.newer()
    write(page, " Mine.")
    page.locator(LOAD).wait_for(timeout=30_000)
    # Act
    _load_again(page)
    # Assert
    assert "Mine." in section.read_text()


def test_words_that_cannot_be_saved_are_kept_over_the_load(opened):
    # Arrange
    page, section = opened
    page.newer()
    page.saves = False
    write(page, " Mine.")
    page.locator(LOAD).wait_for(timeout=30_000)
    # Act
    _load_again(page)
    # Assert
    kept = " ".join(page.evaluate(KEPT_TEXTS))
    assert ("Mine." in section.read_text(), "Mine." in kept + shown(page)) == (False, True)


def test_who_stays_when_the_browser_asks_can_go_on_writing(opened):
    # Arrange
    page, _ = opened
    page.newer()
    write(page, " Mine.")
    page.locator(LOAD).wait_for(timeout=30_000)
    page.evaluate("() => addEventListener('beforeunload', (event) => event.preventDefault())")
    page.on("dialog", lambda dialog: dialog.dismiss())
    with page.expect_event("dialog"):
        page.locator(LOAD).click()
    # Act
    write(page, " More.")
    # Assert
    assert "More." in shown(page)


def test_who_puts_it_off_is_not_told_again(opened):
    # Arrange
    page, _ = opened
    page.newer()
    write(page, " Mine.")
    page.locator('.new-page-line [data-choice="close"]').click(timeout=30_000)
    # Act
    page.wait_for_timeout(18_000)
    wait_saved(page)
    # Assert
    assert not page.locator(".new-page-line:visible").count()
