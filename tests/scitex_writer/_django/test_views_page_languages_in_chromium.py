"""One paper in two languages, in a real browser on the real page."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from . import test_views_two_editors_in_chromium as two  # noqa: E402

pytestmark = pytest.mark.timeout(400)

JAPANESE = "\\section{はじめに}\nマウスの眠りを測った。\n"
CHOICE = "#paper-language-select"


@pytest.fixture(scope="module")
def browser():
    with two.chromium() as opened:
        yield opened


@pytest.fixture
def paper(tmp_path, browser):
    """The page with an English paper; its introduction is there in Japanese."""
    root = tmp_path / "manuscript"
    english = two.make_manuscript(root)
    (root / two.CONTENTS / "methods.tex").write_text("\\section{Methods}\nWe looked.\n")
    (root / "config.yaml").write_text("languages: {original: en, others: [ja]}\n")
    japanese = root / "languages/ja" / two.CONTENTS / "introduction.tex"
    japanese.parent.mkdir(parents=True)
    japanese.write_text(JAPANESE, encoding="utf-8")
    with two.writer_server(root) as address:
        page = two.open_editor(browser, address)
        yield SimpleNamespace(page=page, english=english, japanese=japanese)
        page.context.close()


def _choose(page, language, shows):
    page.locator(CHOICE).select_option(language)
    _wait_for(page, shows)


def _wait_for(page, text):
    page.wait_for_function(
        "text => document.querySelector('.editor-container .view-lines')"
        "?.textContent.replaceAll('\\u00a0', ' ').includes(text)",
        arg=text,
    )


def test_the_same_section_opens_in_japanese(paper):
    # Arrange
    page = paper.page
    # Act
    _choose(page, "ja", "マウスの眠り")
    # Assert
    assert page.locator("#section-tabs option").all_text_contents() == [
        "1. Introduction",
        "2. Methods (not translated)",
    ]


def test_what_is_typed_in_japanese_is_saved_beside_the_original(paper):
    # Arrange
    _choose(paper.page, "ja", "マウスの眠り")
    # Act
    two.write(paper.page, "夜も測った。")
    two.wait_saved(paper.page)
    # Assert
    assert (paper.japanese.read_text(encoding="utf-8"), paper.english.read_text()) == (
        JAPANESE + "夜も測った。",
        two.TEXT,
    )


def test_text_typed_just_before_the_change_is_not_lost(paper):
    # Arrange
    two.write(paper.page, "And at night.")
    # Act
    _choose(paper.page, "ja", "マウスの眠り")
    # Assert
    assert (paper.english.read_text(), paper.japanese.read_text(encoding="utf-8")) == (
        two.TEXT + "And at night.",
        JAPANESE,
    )


def test_the_page_opens_in_japanese_the_next_time(paper):
    # Arrange
    _choose(paper.page, "ja", "マウスの眠り")
    # Act
    paper.page.reload()
    _wait_for(paper.page, "マウスの眠り")
    # Assert
    assert paper.page.locator(CHOICE).input_value() == "ja"


def test_the_pdf_pane_asks_for_the_pdf_of_the_language_shown(paper):
    # Arrange
    page = paper.page
    # Act
    with page.expect_request("**/api/pdf?*language=ja*") as asked:
        _choose(page, "ja", "マウスの眠り")
    # Assert
    assert "doc_type=manuscript&" in asked.value.url


def test_back_to_the_original(paper):
    # Arrange
    _choose(paper.page, "ja", "マウスの眠り")
    # Act
    _choose(paper.page, "", "We measured sleep")
    # Assert
    assert "マウス" not in two.shown(paper.page)


# EOF
