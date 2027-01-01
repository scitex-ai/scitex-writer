"""The details column in a real browser: open, and counted before it is pressed."""

from __future__ import annotations

import pytest

from . import test_views_two_editors_in_chromium as two
from .test_views_page_languages_in_chromium import (  # noqa: F401
    compiling_paper,
    paper,
)
from .test_views_two_editors_in_chromium import browser  # noqa: F401

pytestmark = pytest.mark.timeout(400)

RAIL = "#insert-bar [data-pane=details]"
COUNT = f"{RAIL} [data-hints-count]"
PHONE = {"viewport": {"width": 390, "height": 844}, "is_mobile": True, "has_touch": True}


def _card(page, name):
    return page.locator(f'#details-panel [data-id="{name}"]')


@pytest.fixture
def opened(paper):  # noqa: F811
    page = paper.open()
    page.locator(RAIL).click()
    page.wait_for_selector('#details-panel [data-id="paper"] .details-row')
    yield page


def test_the_number_of_hints_is_there_before_the_click(paper):  # noqa: F811
    # Arrange
    page = paper.open()
    # Act
    page.wait_for_selector(COUNT)
    # Assert
    assert page.locator(COUNT).inner_text() == "0"


@pytest.mark.parametrize("card", ["hints", "record", "paper", "shortcuts"])
def test_every_card_is_open(opened, card):
    # Arrange
    # Act
    words = _card(opened, card).inner_text().splitlines()
    # Assert
    assert len(words) > 1


def test_the_paper_is_told_without_a_path(opened, paper):  # noqa: F811
    # Arrange
    root = str(paper.root)
    # Act
    words = _card(opened, "paper").inner_text()
    # Assert
    assert root not in words


def test_the_details_take_the_place_of_the_pdf(opened):
    # Arrange
    # Act
    seen = opened.locator("#preview-panel").is_visible()
    # Assert
    assert not seen


def test_the_record_opens_from_its_card(opened):
    # Arrange
    # Act
    opened.locator(".details-open-record").click()
    # Assert
    assert opened.locator("#log-panel").is_visible()


def test_the_shortcuts_are_one_click_away(paper):  # noqa: F811
    # Arrange
    page = paper.open()
    # Act
    page.locator("#btn-show-shortcuts").click()
    # Assert
    assert _card(page, "shortcuts").is_visible()


def test_a_second_click_brings_the_pdf_back(opened):
    # Arrange
    # Act
    opened.locator(RAIL).click()
    # Assert
    assert opened.locator("#preview-panel").is_visible()


def test_the_phone_counts_the_hints_under_more(paper):  # noqa: F811
    # Arrange
    page = paper.open(**PHONE)
    # Act
    page.locator('[data-mobile-pane="more"]').click()
    # Assert
    assert page.locator('[data-mobile-pane="details"] [data-hints-count]').inner_text() == "0"


def test_the_phone_shows_the_details_in_one_pane(paper):  # noqa: F811
    # Arrange
    page = paper.open(**PHONE)
    page.locator('[data-mobile-pane="more"]').click()
    # Act
    page.locator('[data-mobile-pane="details"]').click()
    # Assert
    assert _card(page, "hints").is_visible()


LIST = "#section-tabs select"


def _whole(paper, **options):  # noqa: F811
    page = paper.open(locale="ja-JP", shows="マウスの眠り", **options)
    page.locator(LIST).select_option("*")
    return page


def test_the_list_of_sections_begins_with_the_whole_paper(paper):  # noqa: F811
    # Arrange
    page = paper.open(locale="ja-JP", shows="マウスの眠り")
    # Act
    first = page.locator(f"{LIST} option").first.text_content()
    # Assert
    assert first == "論文全体"


def test_the_whole_paper_shows_its_sections_to_choose_from(paper):  # noqa: F811
    # Arrange
    page = _whole(paper)
    # Act
    rows = page.locator(".whole-paper-row").count()
    # Assert
    assert rows == page.locator(f"{LIST} option").count() - 1


def test_a_section_of_the_whole_paper_opens_its_text(paper):  # noqa: F811
    # Arrange
    page = _whole(paper)
    # Act
    page.locator(".whole-paper-row").first.click()
    page.locator(".whole-paper").wait_for(state="hidden")
    # Assert
    assert page.locator(LIST).input_value().endswith(".tex")


def test_the_whole_paper_is_made_when_it_is_chosen(paper):  # noqa: F811
    # Arrange
    page = _whole(paper)
    # Act
    made = page.locator("#compile-mode-select").input_value()
    # Assert
    assert made == "full"


def test_the_section_is_made_when_it_is_chosen_again(paper):  # noqa: F811
    # Arrange
    page = _whole(paper)
    section = page.locator(f"{LIST} option").nth(1).get_attribute("value")
    # Act
    page.locator(LIST).select_option(section)
    # Assert
    assert page.locator("#compile-mode-select").input_value() == "preview"


@pytest.mark.parametrize("light", ["ok", "idle"])
def test_nothing_is_lit_while_all_is_well(paper, light):  # noqa: F811
    # Arrange
    page = paper.open()
    # Act
    page.evaluate(
        "c => { document.querySelector('#compile-lamp').className = c }",
        f"writer-lamp lamp-{light}",
    )
    # Assert
    assert not page.locator("#compile-lamp").is_visible()


@pytest.mark.parametrize("light", ["compiling", "error"])
def test_a_light_is_lit_while_it_works_and_when_it_fails(paper, light):  # noqa: F811
    # Arrange
    page = paper.open()
    # Act
    page.evaluate(
        "c => { document.querySelector('#compile-lamp').className = c }",
        f"writer-lamp lamp-{light}",
    )
    # Assert
    assert page.locator("#compile-lamp").is_visible()


def test_a_whole_paper_without_a_pdf_shows_no_other_one(compiling_paper):  # noqa: F811
    # Arrange: the PDF of the section is on the screen.
    page = compiling_paper.open(locale="ja-JP", shows="マウスの眠り")
    page.locator("#pdf-container canvas").first.wait_for()
    # Act
    page.locator(LIST).select_option("*")
    page.locator("#pdf-container .pdf-placeholder").wait_for()
    # Assert
    assert page.locator("#pdf-container").inner_text().startswith("PDF はまだありません")
