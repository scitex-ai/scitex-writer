"""Who comes back to a section sees what others changed meanwhile."""

from __future__ import annotations

import os
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import HOST
from .test_views_two_editors_in_chromium import (
    CONTENTS,
    PATIENCE_MS,
    TEXT,
    arrive,
    browser,  # noqa: F401 - a fixture
    make_manuscript,
    wait_saved,
    write,
    writer_server,
)

LINE = ".since-read-line"
PANE = ".since-read-pane"
pytestmark = pytest.mark.timeout(400)


@pytest.fixture
def site(tmp_path, browser):  # noqa: F811
    """A shared project; ``open`` is one visit of an account."""
    project = tmp_path / "project"
    section = make_manuscript(project / ".scitex" / "writer")
    (tmp_path / "since_host.py").write_text(
        f"from pathlib import Path\nROOT = Path({str(project)!r})\n"
        + HOST.replace("in_use_host", "since_host")
    )
    contexts = []
    with writer_server(project, "since_host", str(tmp_path)) as address:

        def visit(account, locale="en-US", width=1440, height=900):
            context = browser.new_context(
                locale=locale,
                color_scheme="light",
                viewport={"width": width, "height": height},
            )
            contexts.append(context)
            context.add_cookies([{"name": "account", "value": account, "url": address}])
            page = context.new_page()
            page.set_default_timeout(PATIENCE_MS)
            with page.expect_response(lambda answer: "api/history" in answer.url):
                arrive(page, address + "?project=17")
            page.wait_for_load_state("networkidle")
            return page

        yield SimpleNamespace(visit=visit, section=section)
        for context in contexts:
            context.close()


def _bob_changes_while_ada_is_away(site, text="Bob adds this."):
    site.visit("1").context.close()
    bob = site.visit("2")
    write(bob, text)
    wait_saved(bob)
    bob.context.close()


def test_nobody_is_told_of_changes_at_the_first_visit(site):
    # Arrange
    site.section.write_text(TEXT + "Changed before.")
    # Act
    ada = site.visit("1")
    # Assert
    assert ada.locator(LINE).is_hidden()


def test_who_comes_back_is_told_how_much_others_changed(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    # Act
    ada = site.visit("1")
    ada.locator(LINE).wait_for()
    # Assert
    assert ada.locator(f"{LINE} span").inner_text() == "1 change since you last read"


def test_the_own_changes_are_no_news(site):
    # Arrange
    ada = site.visit("1")
    write(ada, "My own words.")
    wait_saved(ada)
    ada.context.close()
    # Act
    again = site.visit("1")
    # Assert
    assert again.locator(LINE).is_hidden()


def test_the_pane_shows_the_new_words_and_who_wrote_them(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    # Act
    ada.locator(f"{LINE} button").click()
    ada.locator(f"{PANE} ins").first.wait_for()
    seen = ada.locator(f"{PANE} .since-read-list").inner_text()
    # Assert
    assert "Bob adds this." in seen and "Bob" in seen.splitlines()[-1]


def test_read_up_to_here_holds_at_the_next_visit(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    ada.locator(f"{LINE} button").click()
    # Act
    ada.get_by_role("button", name="Read up to here").click()
    ada.locator(LINE).wait_for(state="hidden")
    ada.context.close()
    # Assert
    assert site.visit("1").locator(LINE).is_hidden()


def _list(page):
    page.locator("#insert-bar [data-pane=history]").click()
    page.locator(f"{PANE} .since-read-step").first.wait_for()
    return page.locator(f"{PANE} .since-read-step")


def test_the_pane_opens_with_who_changed_it(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    # Act
    rows = _list(ada)
    # Assert
    assert "Bob" in rows.first.inner_text()


def test_the_list_holds_no_words_of_the_text(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    # Act
    _list(ada)
    # Assert
    assert ada.locator(f"{PANE} ins").count() == 0


def test_a_change_that_is_chosen_shows_its_words(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    # Act
    _list(ada).first.click()
    ada.locator(f"{PANE} ins").first.wait_for()
    # Assert
    assert "Bob adds this." in ada.locator(f"{PANE} .since-read-list").inner_text()


def test_one_change_is_shown_without_the_others(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    write(ada, "Ada adds that.")
    wait_saved(ada)
    # Act
    _list(ada).nth(1).click()
    ada.locator(f"{PANE} .since-read-list ins").first.wait_for()
    # Assert
    assert "Bob" in ada.locator(f"{PANE} h3").inner_text()


def test_a_chosen_change_leads_back_to_the_list(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1")
    _list(ada).first.click()
    # Act
    ada.locator(".since-read-all").click()
    ada.locator(f"{PANE} .since-read-step").first.wait_for()
    # Assert
    assert ada.locator(f"{PANE} h3").inner_text() == "Changes of this section"


def test_on_a_phone_everything_fits(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    phone = site.visit("1", "ja-JP", width=390, height=844)
    pictures = os.environ.get("SCITEX_WRITER_TEST_PICTURES")
    phone.locator(LINE).wait_for()
    if pictures:
        phone.screenshot(path=f"{pictures}/since-line.png")
    # Act
    phone.locator(f"{LINE} button").click()
    phone.locator(f"{PANE} ins").first.wait_for()
    if pictures:
        phone.screenshot(path=f"{pictures}/since-pane.png")
    # Assert
    assert phone.evaluate("() => document.documentElement.scrollWidth") <= 390


def _history_on_a_phone(site):
    _bob_changes_while_ada_is_away(site)
    phone = site.visit("1", width=390, height=844)
    phone.locator(f"{LINE} button").click()
    phone.locator(f"{PANE} ins").first.wait_for()
    return phone


def test_on_a_phone_the_pdf_comes_back_with_its_own_button(site):
    # Arrange
    phone = _history_on_a_phone(site)
    # Act
    phone.locator("#writer-mobile-panes [data-mobile-pane=preview]").click()
    phone.locator(PANE).wait_for(state="hidden")
    # Assert
    assert phone.locator("#pdf-view").is_visible()


def test_on_a_phone_the_bar_does_not_call_the_history_a_pdf(site):
    # Arrange
    phone = _history_on_a_phone(site)
    # Act
    marked = phone.locator("#writer-mobile-panes [aria-current=true]")
    # Assert
    assert marked.get_attribute("data-mobile-pane") == "more"


def test_on_a_phone_the_history_opens_without_any_news(site):
    # Arrange
    phone = site.visit("1", width=390, height=844)
    phone.locator("#writer-mobile-panes [data-mobile-pane=more]").click()
    # Act
    phone.locator("#btn-what-changed").click()
    nothing = phone.locator(PANE).get_by_text("Nothing has changed")
    nothing.wait_for()
    # Assert
    assert nothing.is_visible()


def _ada_goes_back(site, **more):
    _bob_changes_while_ada_is_away(site)
    ada = site.visit("1", **more)
    ada.locator(f"{LINE} button").click()
    ada.locator(PANE).get_by_role("button", name="Go back to the text of").click()
    ada.locator(PANE).get_by_text("The text you left is still in the list").wait_for()
    wait_saved(ada)
    return ada


def test_a_text_somebody_removed_or_changed_comes_back_with_one_button(site):
    # Arrange
    before = site.section.read_text()
    # Act
    _ada_goes_back(site)
    # Assert
    assert site.section.read_text() == before


def test_the_text_that_was_left_can_be_reached_again(site):
    # Arrange
    ada = _ada_goes_back(site)
    ada.wait_for_load_state("networkidle")
    # Act
    ada.locator(".since-read-all").click()
    ada.locator(f"{PANE} .since-read-step").first.click()
    gone = ada.locator(f"{PANE} del").get_by_text("Bob adds this.")
    gone.wait_for()
    # Assert
    assert gone.is_visible()


def test_on_a_phone_the_button_to_go_back_fits(site):
    # Arrange
    _bob_changes_while_ada_is_away(site)
    phone = site.visit("1", "ja-JP", width=390, height=844)
    phone.locator(f"{LINE} button").click()
    button = phone.locator(PANE).get_by_role("button", name="の文章に戻す")
    # Act
    button.wait_for()
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        phone.screenshot(path=f"{pictures}/go-back.png")
    # Assert
    assert phone.evaluate("() => document.documentElement.scrollWidth") <= 390
