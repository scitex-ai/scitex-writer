"""One paper in two languages, in a real browser on the real page.

The first tests are the reason for the others: Japanese that is typed while
Japanese is chosen never lands in the English file.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from . import test_views_two_editors_in_chromium as two  # noqa: E402
from .test_views_in_use_in_chromium import (  # noqa: E402, F401 - and fixtures
    LINE as IN_USE,
)
from .test_views_in_use_in_chromium import (  # noqa: E402, F401
    browser,
    shared,
)

#: The first entry is the whole paper.
ONE_SECTION = "#section-tabs option:not([value='*'])"

pytestmark = pytest.mark.timeout(400)

CONTENTS = two.CONTENTS
JAPANESE = "\\section{はじめに}\nマウスの眠りを測った。\n"
METHODS = "\\section{Methods}\nWe looked at mice.\n% A remark.\n"
FIRST_LINE = "% Lines that begin with % are the English text: "
CHOICE = "#paper-language-select"
NO_TEXT = ".paper-language-line"
MAKE = f'{NO_TEXT} [data-choice="makeText"]'


def _with_japanese(root, config="languages: {original: en, others: [ja]}\n"):
    """The paper gets a second section, and a Japanese introduction."""
    (root / CONTENTS / "methods.tex").write_text(METHODS)
    if config:
        (root / "config.yaml").write_text(config)
    japanese = root / "languages/ja" / CONTENTS / "introduction.tex"
    japanese.parent.mkdir(parents=True)
    japanese.write_text(JAPANESE, encoding="utf-8")
    return japanese


@contextmanager
def _paper(tmp_path, browser, compiling=False):  # noqa: F811
    """The paper on its server; ``open`` opens the page, ``asked`` is what it asks."""
    root = tmp_path / "manuscript"
    english = two.make_manuscript(root)
    japanese = _with_japanese(root)
    contexts, asked = [], []

    def open_page(query="", shows=None, **options):
        options = {"viewport": {"width": 1440, "height": 900}, **options}
        options = {"locale": "en-US", "color_scheme": "light", **options}
        contexts.append(browser.new_context(**options))
        page = contexts[-1].new_page()
        page.set_default_timeout(two.PATIENCE_MS)
        page.on("request", lambda request: asked.append(request))
        if shows is None:
            two.arrive(page, address + query)
        else:
            page.goto(address + query)
            _wait_for(page, shows)
        return page

    with two.writer_server(root, compiling=compiling) as address:
        yield SimpleNamespace(
            open=open_page,
            root=root,
            english=english,
            japanese=japanese,
            methods=root / CONTENTS / "methods.tex",
            japanese_methods=japanese.with_name("methods.tex"),
            asked=asked,
        )
        for context in contexts:
            context.close()


@pytest.fixture
def paper(tmp_path, browser):  # noqa: F811
    with _paper(tmp_path, browser) as paper:
        yield paper


@pytest.fixture
def compiling_paper(tmp_path, browser):  # noqa: F811
    """The same on a server where compiling is on."""
    with _paper(tmp_path, browser, compiling=True) as paper:
        yield paper


def _choose(page, language, shows):
    page.locator(CHOICE).select_option(language, force=True)
    _wait_for(page, shows)


def _wait_for(page, text):
    page.wait_for_function(
        "text => document.querySelector('.editor-container .view-lines')"
        "?.textContent.replaceAll('\\u00a0', ' ').includes(text)",
        arg=text,
    )


def _section(page, name, shows):
    page.locator("#section-tabs select").select_option(label=name)
    _wait_for(page, shows)


def _japanese_methods(paper, query="", **options):
    """Japanese is chosen, and a section that has no Japanese text is open."""
    page = paper.open(query, **options)
    _choose(page, "ja", "マウスの眠り")
    second = page.locator(ONE_SECTION).nth(1).text_content()
    _section(page, second, "We looked at mice.")
    return page


def _type(page, text):
    page.locator(".editor-container .view-line").last.click()
    page.keyboard.press("Control+End")
    page.keyboard.insert_text(text)


def _long_enough_to_save(page):
    page.wait_for_timeout(2500)


def _drop(page, text):
    page.evaluate(
        """text => {
          const data = new DataTransfer();
          data.setData('application/x-scitex-insert', text);
          const host = document.querySelector('#monaco-host');
          const { x, y } = host.getBoundingClientRect();
          host.dispatchEvent(new DragEvent('drop', {
            bubbles: true, cancelable: true, dataTransfer: data,
            clientX: x + 200, clientY: y + 10,
          }));
        }""",
        text,
    )


# --------------------------------------- Japanese never lands in the English file


def test_japanese_typed_where_no_japanese_text_is_does_not_change_the_original(paper):
    # Arrange
    page = _japanese_methods(paper)
    # Act
    _type(page, "マウスを見た。")
    _long_enough_to_save(page)
    # Assert
    assert paper.methods.read_bytes() == METHODS.encode()


def test_a_dropped_citation_does_not_change_the_original(paper):
    # Arrange
    page = _japanese_methods(paper)
    # Act
    _drop(page, "\\cite{rivers}")
    _long_enough_to_save(page)
    # Assert
    assert paper.methods.read_bytes() == METHODS.encode()


def test_a_citation_of_the_panel_does_not_change_the_original(paper):
    # Arrange
    bib = "@article{rivers, title={Rivers}, author={A. Person}, year={2020}}\n"
    (paper.root / "00_shared/bib_files/bibliography.bib").write_text(bib)
    page = _japanese_methods(paper)
    page.locator('.insert-bar-btn[data-pane="cite"]').click()
    # Act
    page.locator(".citation-card").first.click()
    _long_enough_to_save(page)
    # Assert
    assert paper.methods.read_bytes() == METHODS.encode()


def _linking(page):
    """Whether the menu of a selected word has "Link to source"."""
    line = page.locator(".editor-container .view-line", has_text="We looked").first
    line.dblclick(position={"x": 30, "y": 8})
    line.click(button="right", position={"x": 30, "y": 8})
    page.get_by_role("menuitem", name="Copy", exact=False).first.wait_for()
    return page.get_by_role("menuitem", name="Link to source").count()


def test_only_a_text_that_can_be_changed_offers_to_link_a_number(paper):
    # Arrange
    page = _japanese_methods(paper)
    shown_only = _linking(page)
    page.keyboard.press("Escape")
    # Act
    with page.expect_response(lambda answer: "api/file?" in answer.url):
        page.locator(CHOICE).select_option("", force=True)
    # The same words stood there before: nothing on the page says when it is open.
    page.wait_for_timeout(1000)
    # Assert
    assert (shown_only, _linking(page)) == (0, 1)


def test_what_only_shows_the_original_asks_for_no_save_of_it(paper):
    # Arrange
    page = _japanese_methods(paper)
    before = len(paper.asked)
    # Act
    _type(page, "マウスを見た。")
    page.keyboard.press("Control+s")
    _long_enough_to_save(page)
    # Assert
    posts = [r.url for r in paper.asked[before:] if r.method == "POST"]
    # How far this person has read is kept, and is no save of the text.
    no_save = ("api/preview", "api/history")
    assert [url for url in posts if not any(way in url for way in no_save)] == []


def test_text_typed_just_before_the_change_goes_to_the_original(paper):
    # Arrange
    page = paper.open()
    two.write(page, "And at night.")
    # Act
    _choose(page, "ja", "マウスの眠り")
    # Assert
    assert (paper.english.read_text(), paper.japanese.read_text(encoding="utf-8")) == (
        two.TEXT + "And at night.",
        JAPANESE,
    )


def _no_sign_arrives(page):
    """Only the save itself tells the page about another version of the file.

    The answer to a sign tells it too, sometimes before the choice is made.
    """

    def lose(route):
        signs = '"hold_on"' in (route.request.post_data or "")
        route.abort() if signs else route.continue_()

    page.route("**/api/file*", lose)
    page.reload()
    _wait_for(page, "Introduction")


def test_when_that_save_is_refused_the_page_stays_with_the_original(paper):
    # Arrange
    page = paper.open()
    _no_sign_arrives(page)
    paper.english.write_text(two.TEXT + "Somebody else.")
    page.keyboard.press("Control+End")
    two.write(page, "And at night.", delay=0)
    # Act
    page.locator(CHOICE).select_option("ja", force=True)
    two.wait_line(page)
    # The line is on the page a moment before the choice goes back.
    page.wait_for_function(
        "choice => document.querySelector(choice).value === ''", arg=CHOICE
    )
    # Assert
    assert (page.locator(CHOICE).input_value(), "And at night." in two.shown(page)) == (
        "",
        True,
    )


# --------------------------------------------------- a section without a translation


def _reading_fails(route):
    if route.request.method == "GET":
        route.fulfill(status=500, body="")
    else:
        route.continue_()


def test_when_the_other_language_does_not_open_the_original_is_still_saved(paper):
    # Arrange: Methods has no Japanese text, and just its reading fails
    page = paper.open()
    methods = page.locator(ONE_SECTION).nth(1).text_content()
    _section(page, methods, "We looked at mice.")
    page.route("**/api/file?*", _reading_fails)
    with page.expect_response("**/api/file?*"):
        page.locator(CHOICE).select_option("ja", force=True)
    page.wait_for_timeout(500)
    # Act
    _type(page, "And at rats.")
    two.wait_saved(page)
    # Assert
    assert paper.methods.read_text(encoding="utf-8").endswith("And at rats.")


def test_the_page_says_that_there_is_no_japanese_text(paper):
    # Arrange
    # Act
    page = _japanese_methods(paper)
    # Assert
    assert page.locator(f"{NO_TEXT} [role=status]").inner_text() == (
        "No Japanese text yet. The English text is shown and cannot be changed here."
    )


def test_the_same_in_japanese(paper):
    # Arrange
    # Act
    page = _japanese_methods(paper, "?text_lang=en", locale="ja-JP")
    # Assert
    assert page.locator(NO_TEXT).inner_text().split() == [
        "日本語の文がまだありません。英語の文を表示しています。ここでは変更できません。",
        "日本語のファイルを作る",
    ]


def test_the_button_puts_the_original_in_as_comments(paper):
    # Arrange
    page = _japanese_methods(paper)
    # Act
    page.locator(MAKE).click()
    _wait_for(page, FIRST_LINE)
    # Assert
    made = paper.japanese_methods.read_text().split("\n")
    assert made[1:] == [
        "",
        "% \\section{Methods}",
        "% We looked at mice.",
        "% % A remark.",
        "",
    ]


@pytest.mark.parametrize(
    "locale, text, chosen",
    [("ja-JP", "マウスの眠り", "ja"), ("en-US", "Introduction", "")],
)
def test_a_paper_opens_in_the_language_of_the_page(paper, locale, text, chosen):
    # Arrange
    page = paper.open(locale=locale, shows=text)
    # Act
    language = page.locator(CHOICE).input_value()
    # Assert
    assert language == chosen


def test_another_language_chosen_in_the_menu_holds_for_this_visit(paper):
    # Arrange
    page = paper.open(locale="ja-JP", shows="マウスの眠り")
    _choose(page, "", "Introduction")
    page.wait_for_timeout(500)
    # Act
    page.reload()
    _wait_for(page, "マウスの眠り")
    # Assert
    assert page.locator(CHOICE).input_value() == "ja"


def test_the_row_above_the_text_has_no_choice_of_a_language(paper):
    # Arrange
    page = paper.open()
    # Act
    seen = page.locator(CHOICE).is_visible()
    # Assert
    assert not seen


def test_the_details_have_the_choice_of_a_language(paper):
    # Arrange
    page = paper.open()
    # Act
    page.locator("[data-pane=details]").click()
    # Assert
    assert page.locator(CHOICE).is_visible()


def test_making_the_pdf_stands_in_the_middle(paper):
    # Arrange
    page = paper.open()
    # Act
    box = page.locator(".writer-toolbar-right").bounding_box()
    # Assert
    assert abs(box["x"] + box["width"] / 2 - 720) <= 2


def test_after_the_button_the_person_writes_in_japanese(paper):
    # Arrange
    page = _japanese_methods(paper)
    page.locator(MAKE).click()
    _wait_for(page, FIRST_LINE)
    _type(page, "マウスを見た。")
    two.wait_saved(page)
    # Act
    page.reload()  # it opens where the person was: Methods
    _wait_for(page, "We looked at mice.")
    _choose(page, "ja", "マウスを見た。")
    # Assert
    assert (
        paper.japanese_methods.read_text(encoding="utf-8").endswith("マウスを見た。"),
        paper.methods.read_bytes(),
    ) == (True, METHODS.encode())


def test_a_file_with_only_comments_is_open_and_marked(paper):
    # Arrange
    page = _japanese_methods(paper)
    # Act
    page.locator(MAKE).click()
    _wait_for(page, FIRST_LINE)
    # Assert
    assert (
        page.locator(NO_TEXT).is_visible(),
        page.locator(ONE_SECTION).all_text_contents(),
    ) == (False, ["1. Introduction · 11 characters", "2. Methods (still in English) · 0 characters"])


def test_when_somebody_was_faster_their_file_is_opened(paper):
    # Arrange
    page = _japanese_methods(paper)
    paper.japanese_methods.write_text("ほかの人の文。\n", encoding="utf-8")
    # Act
    page.locator(MAKE).click()
    _wait_for(page, "ほかの人の文。")
    # Assert
    assert paper.japanese_methods.read_text(encoding="utf-8") == "ほかの人の文。\n"


# -------------------------------------------------------------- the choice, the list


def test_the_same_section_opens_in_japanese(paper):
    # Arrange
    page = paper.open()
    # Act
    _choose(page, "ja", "マウスの眠り")
    # Assert
    assert page.locator(ONE_SECTION).all_text_contents() == [
        "1. Introduction · 11 characters",
        "2. Methods (still in English) · 4 words",
    ]


def test_what_is_typed_in_japanese_is_saved_beside_the_original(paper):
    # Arrange
    page = paper.open()
    _choose(page, "ja", "マウスの眠り")
    # Act
    two.write(page, "夜も測った。")
    two.wait_saved(page)
    # Assert
    assert (paper.japanese.read_text(encoding="utf-8"), paper.english.read_text()) == (
        JAPANESE + "夜も測った。",
        two.TEXT,
    )


def test_back_to_the_original(paper):
    # Arrange
    page = paper.open()
    _choose(page, "ja", "マウスの眠り")
    # Act
    _choose(page, "", "We measured sleep")
    _type(page, "And at night.")
    two.wait_saved(page)
    # Assert
    assert paper.english.read_text() == two.TEXT + "And at night."


def test_the_folder_of_a_language_is_enough(paper):
    # Arrange
    (paper.root / "config.yaml").write_text("other: 1\n")
    page = paper.open()
    # Act
    _choose(page, "ja", "マウスの眠り")
    # Assert
    assert page.locator(f"{CHOICE} option").all_text_contents() == ["English", "日本語"]


@pytest.mark.parametrize(
    "locale, expected", [("en-US", " · 11 characters"), ("ja-JP", " · 11字")]
)
def test_japanese_is_counted_in_characters(paper, locale, expected):
    # Arrange
    paper.japanese.write_text("% 注。\n\\section{節}\nマウスの眠りを測った。\n")
    page = paper.open("?text_lang=en", locale=locale)
    # Act
    _choose(page, "ja", "マウスの眠り")
    # Assert
    assert page.locator(ONE_SECTION).first.text_content().endswith(expected)


def test_a_japanese_text_has_its_own_preview(paper):
    # Arrange
    page = paper.open()
    # Act
    with page.expect_request("**/api/preview*") as asked:
        _choose(page, "ja", "マウスの眠り")
    # Assert
    assert asked.value.post_data_json["section_path"].startswith("languages/ja/")


def test_the_whole_paper_is_asked_for_in_the_language_shown(compiling_paper):
    # Arrange
    page = compiling_paper.open()
    _choose(page, "ja", "マウスの眠り")
    # The choice is locked while the section's preview is being made.
    page.wait_for_selector("#compile-mode-select:not([disabled])", state="attached")
    page.locator("#compile-mode-select").select_option("full", force=True)
    # Act
    with page.expect_request("**/api/compile*") as asked:
        page.evaluate("document.querySelector('#btn-compile').click()")
    # Assert
    assert asked.value.post_data_json["language"] == "ja"


# ------------------------------------------------------------------- the address


def test_an_address_opens_one_section_in_one_language(paper):
    # Arrange
    paper.japanese_methods.write_text("マウスを見た。\n", encoding="utf-8")
    # Act
    page = paper.open("?section=methods&text_lang=ja", shows="マウスを見た。")
    # Assert
    assert page.locator(CHOICE).input_value() == "ja"


def test_such_an_address_leaves_the_language_of_the_page(paper):
    # Arrange
    query = "?section=introduction&text_lang=ja"
    # Act
    page = paper.open(query, shows="マウスの眠り")
    # Assert
    assert page.evaluate("document.documentElement.lang").startswith("en")


@pytest.mark.parametrize(
    "query, words",
    [
        ("?section=rivers", "There is no section “rivers”."),
        ("?text_lang=fr", "This paper has no text in the language “fr”."),
        ("?text_lang=../..", "This paper has no text in the language “../..”."),
    ],
)
def test_an_address_that_names_nothing_opens_the_page_and_says_so(paper, query, words):
    # Arrange
    # Act
    page = paper.open(query)
    # Assert
    page.locator(".paper-address-line").wait_for()
    assert page.locator(".paper-address-line [role=status]").inner_text() == words


# --------------------------------------------------- a paper in one language, a phone


def test_a_paper_in_one_language_asks_for_nothing_new(paper):
    # Arrange
    (paper.root / "config.yaml").rename(paper.root / "config-before.yaml")
    (paper.root / "languages").rename(paper.root / "kept")
    # Act
    page = paper.open()
    page.wait_for_timeout(1500)
    # Assert
    urls = [re.sub(r"working_dir=[^&]*", "", r.url) for r in paper.asked]
    assert (
        page.locator(CHOICE).is_visible(),
        len([url for url in urls if "api/sections" in url]),
        [url for url in urls if "lang" in url],
    ) == (False, 1, [])


def test_the_line_fits_a_phone(paper):
    # Arrange
    page = _open_on_a_phone(paper)
    # Act
    _choose(page, "ja", "マウスの眠り")
    page.locator('[data-mobile-pane="files"]').click()
    page.locator(".writer-section-item").nth(1).click()
    page.locator(MAKE).wait_for()
    # Assert
    right = [
        page.locator(place).bounding_box()["x"]
        + page.locator(place).bounding_box()["width"]
        for place in (NO_TEXT, MAKE)
    ]
    assert max(right) <= 390


def _open_on_a_phone(paper):
    return paper.open(viewport={"width": 390, "height": 844}, has_touch=True)


# -------------------------------------------------------------------- two people


def _both_languages(shared):  # noqa: F811
    return _with_japanese(shared.paper)


def test_two_people_write_one_section_in_two_languages(shared):  # noqa: F811
    # Arrange
    japanese = _both_languages(shared)
    ada, bob = shared.open("1"), shared.open("2")
    two.write(ada, "Ada wrote this.")
    two.wait_saved(ada)
    # Act
    _choose(bob, "ja", "マウスの眠り")
    two.write(bob, "夜も測った。")
    two.wait_saved(bob)
    # Assert
    assert (shared.section.read_text(), japanese.read_text(encoding="utf-8")) == (
        two.TEXT + "Ada wrote this.",
        JAPANESE + "夜も測った。",
    )


def test_the_japanese_text_has_one_writer_at_a_time(one_at_a_time, shared):  # noqa: F811
    # Arrange
    _both_languages(shared)
    ada, bob = shared.open("1"), shared.open("2")
    _choose(ada, "ja", "マウスの眠り")
    two.write(ada, "夜も測った。")
    two.wait_saved(ada)
    # Act
    _choose(bob, "ja", "マウスの眠り")
    bob.locator(IN_USE).wait_for()
    # Assert
    words = bob.locator(f"{IN_USE} [role=status]").inner_text()
    assert words.startswith("In use by Ada since")


def test_a_language_chosen_while_a_section_opens_is_shown_in_that_section(paper):
    # Arrange
    paper.japanese_methods.write_text("マウスを見た。\n", encoding="utf-8")
    page = paper.open()
    # Act: one choice right after the other
    page.evaluate(
        """(language) => {
          const choose = (place, value) => {
            place.value = value;
            place.dispatchEvent(new Event('change', { bubbles: true }));
          };
          const sections = document.querySelector('#section-tabs select');
          choose(sections, [...sections.options].find((o) => o.value.includes('methods')).value);
          choose(document.querySelector(language), 'ja');
        }""",
        CHOICE,
    )
    # Assert
    _wait_for(page, "マウスを見た。")
    assert "methods" in page.locator("#section-tabs select").input_value()


# EOF
