"""The original that no person edits, on the real page: shown, and the way to the own text."""

from __future__ import annotations

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from . import test_views_page_languages_in_chromium as languages  # noqa: E402
from .test_views_in_use_in_chromium import browser  # noqa: E402, F401

pytestmark = pytest.mark.timeout(400)

CHOICE = languages.CHOICE
LINE = languages.NO_TEXT
OWN = f"languages/en-x-author/{languages.CONTENTS}"


@pytest.fixture
def paper(tmp_path, browser):  # noqa: F811
    with languages._paper(tmp_path, browser) as paper:
        config = "languages: {original: en, others: [ja], master: ai}\n"
        (paper.root / "config.yaml").write_text(config)
        yield paper


def _names(page):
    return page.locator(f"{CHOICE} option").all_text_contents()


@pytest.mark.parametrize(
    "locale, shows, names",
    [
        ("en-US", "We measured", ["English", "日本語", "SSOT (read only)"]),
        ("ja-JP", "マウスの眠り", ["English", "日本語", "SSOT（見るだけ）"]),
    ],
)
def test_the_choice_has_the_languages_and_the_ssot(paper, locale, shows, names):
    # Arrange
    page = paper.open(locale=locale, shows=shows)
    # Act
    said = _names(page)
    # Assert
    assert said == names


def test_an_english_page_opens_the_own_text_and_not_the_original(paper):
    # Arrange
    page = paper.open(shows="We measured")
    # Act
    chosen = page.locator(CHOICE).input_value()
    # Assert
    assert chosen == "en-x-author"


def test_the_original_takes_no_letter(paper):
    # Arrange
    before = paper.english.read_bytes()
    page = paper.open("?text_lang=en", shows="We measured")
    # Act
    languages._type(page, "By hand.")
    languages._long_enough_to_save(page)
    # Assert
    assert (paper.english.read_bytes(), "By hand." in languages.two.shown(page)) == (
        before,
        False,
    )


def test_from_the_original_one_button_leads_to_the_own_text(paper):
    # Arrange
    page = paper.open("?text_lang=en", shows="We measured")
    # Act
    page.locator(LINE).get_by_role("button", name="Go to English").click()
    page.locator(LINE).wait_for(state="hidden")
    # Assert
    assert page.locator(CHOICE).input_value() == "en-x-author"


def test_the_own_text_begins_with_the_words_of_the_original(paper):
    # Arrange
    before = paper.english.read_text()
    page = paper.open(shows="We measured")
    # Act
    languages._type(page, "My words.")
    languages.two.wait_saved(page)
    # Assert
    own = (paper.root / OWN / "introduction.tex").read_text()
    assert (own, paper.english.read_text()) == (before + "My words.", before)


def test_a_look_at_the_own_text_makes_no_file(paper):
    # Arrange
    page = paper.open(shows="We measured")
    # Act
    page.locator(".editor-container .view-line").last.click()
    languages._long_enough_to_save(page)
    # Assert
    assert not (paper.root / OWN).exists()


def test_the_letters_after_the_first_save_are_saved_too(paper):
    # Arrange
    page = paper.open(shows="We measured")
    languages._type(page, "One.")
    languages.two.wait_saved(page)
    # Act
    languages._type(page, "Two.")
    languages._long_enough_to_save(page)
    # Assert
    assert (paper.root / OWN / "introduction.tex").read_text().endswith("One.Two.")


def test_a_section_not_yet_changed_is_not_called_untranslated(paper):
    # Arrange
    page = paper.open(shows="We measured")
    # Act
    names = page.locator("#section-tabs option:not([value='*'])").all_text_contents()
    # Assert
    assert not [name for name in names if "translated" in name]


def test_japanese_is_written_as_before(paper):
    # Arrange
    page = paper.open(locale="ja-JP", shows="マウスの眠り")
    # Act
    languages._type(page, "よく眠った。")
    page.locator("#save-status", has_text="保存済み").wait_for()
    # Assert
    assert paper.japanese.read_text(encoding="utf-8").endswith("よく眠った。")


MISSING = "Not in it yet"


def test_the_original_says_whose_changes_it_has_not_got(paper):
    # Arrange
    writing = paper.open(shows="We measured")
    languages._type(writing, "My words.")
    languages.two.wait_saved(writing)
    # Act
    page = paper.open("?text_lang=en", shows="We measured")
    page.locator(LINE, has_text=MISSING).wait_for()
    # Assert
    assert f"{MISSING}: changes in English." in page.locator(LINE).inner_text()


def test_the_original_of_an_unchanged_section_says_nothing_of_it(paper):
    # Arrange
    page = paper.open("?text_lang=en", shows="We measured")
    page.locator(LINE).wait_for()
    # Act
    page.wait_for_load_state("networkidle")
    # Assert
    assert MISSING not in page.locator(LINE).inner_text()
