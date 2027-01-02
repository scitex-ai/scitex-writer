"""The editor on a phone, in a real browser on the real page.

One bar above and one below, nothing over the text, the sections as a paper has
them, the PDF as wide as the screen, and every control still there under "More".
"""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace

import re

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from . import test_views_two_editors_in_chromium as two  # noqa: E402
from .test_views_two_editors_in_chromium import browser  # noqa: E402, F401

pytestmark = pytest.mark.timeout(400)

CONTENTS = two.CONTENTS
#: The pages are open already; what is not there after this does not come.
PATIENCE_MS = 20_000
SENTENCE = "The shelf lamps were lit for eight, ten or twelve hours and nothing else changed. "
SECTIONS = (
    "abstract", "additional_info", "data_availability", "discussion", "highlights",
    "introduction", "methods", "results", "wordcount",
)
SIZES = {"phone": (390, 844), "small": (320, 568)}
UNDER_MORE = (
    "#btn-compile", "#doc-type-select",
    "#paper-language-select", "#btn-toggle-theme", '[data-mobile-pane="details"]',
)
MORE = '[data-mobile-pane="more"]'
TEXT = '[data-mobile-pane="editor"]'
WORDS = '.stx-pdf-page [data-stx-pdf-layer="text"] span'


def _long_paper(root):
    """Nine sections of a real length, and their Japanese introduction."""
    two.make_manuscript(root)
    for name in SECTIONS:
        body = "\n\n".join(SENTENCE * 6 for _ in range(12))
        title = name.replace("_", " ").title()
        (root / CONTENTS / f"{name}.tex").write_text(f"\\section{{{title}}}\n{body}\n")
    (root / "config.yaml").write_text("languages: {original: en, others: [ja]}\n")
    japanese = root / "languages/ja" / CONTENTS
    japanese.mkdir(parents=True)
    (japanese / "introduction.tex").write_text(
        "\\section{はじめに}\n棚の照明をつける時間だけを変えた。\n", encoding="utf-8"
    )


def _pdf(path):
    """A sheet as the Writer makes it: numbered lines, and a mark in the margin."""
    pymupdf = pytest.importorskip("pymupdf")
    document = pymupdf.open()
    for _ in range(3):
        page = document.new_page(width=612, height=792)
        for line in range(40):
            y = 90 + line * 15
            page.insert_text((95, y), str(line + 1), fontsize=5)
            page.insert_text((110, y), SENTENCE[:78], fontsize=10.5)
        page.insert_text((566, 780), "v2.30", fontsize=8)
    document.save(path)


@pytest.fixture(scope="module")
def writer(tmp_path_factory):
    root = tmp_path_factory.mktemp("phone") / "manuscript"
    _long_paper(root)
    _pdf(root / "01_manuscript/manuscript.pdf")
    with two.writer_server(root) as address:
        yield SimpleNamespace(root=root, address=address)


#: The English text, also on a page in another language.
ENGLISH = "?text_lang=en"


@contextmanager
def _page(browser, writer, width, height, locale="en-US", phone=True):  # noqa: F811
    context = browser.new_context(
        viewport={"width": width, "height": height}, locale=locale,
        color_scheme="light", has_touch=phone, is_mobile=phone,
    )
    page = context.new_page()
    page.set_default_timeout(PATIENCE_MS)
    two.arrive(page, writer.address + ENGLISH, "shelf lamps")
    page.wait_for_timeout(500)
    try:
        yield page
    finally:
        context.close()


@pytest.fixture(params=sorted(SIZES))
def phone(request, browser, writer):  # noqa: F811
    with _page(browser, writer, *SIZES[request.param]) as page:
        yield page


def _box(page, selector):
    return page.locator(selector).first.bounding_box()


def _visible(page, selectors):
    return [one for one in selectors if page.locator(one).first.is_visible()]


# --- the text ----------------------------------------------------------------


def test_the_text_begins_at_60_px_or_higher(phone):
    # Arrange
    first = ".editor-container .view-line"
    # Act
    top = phone.evaluate(
        "s => Math.min(...[...document.querySelectorAll(s)].map((e) => e.getBoundingClientRect().top))",
        first,
    )
    # Assert
    assert 0 < top <= 60


def test_nothing_lies_over_the_text(phone):
    # Arrange
    box = _box(phone, "#editor-panel")
    # Act
    strangers = phone.evaluate(
        """box => {
          const found = new Set();
          for (let x = box.x + 4; x < box.x + box.width - 4; x += 12)
            for (let y = box.y + 4; y < box.y + box.height - 4; y += 12) {
              const top = document.elementFromPoint(x, y);
              if (!top?.closest('#editor-panel')) found.add(top?.outerHTML.slice(0, 80));
            }
          return [...found];
        }""",
        box,
    )
    # Assert
    assert strangers == []


def test_the_text_reaches_down_to_the_bar_below(phone):
    # Arrange
    text = _box(phone, "#editor-panel")
    bar = _box(phone, "#writer-mobile-panes")
    # Act
    gap = bar["y"] - (text["y"] + text["height"])
    # Assert
    assert abs(gap) <= 1


def test_the_page_is_not_wider_than_the_phone(phone):
    # Arrange
    width = phone.viewport_size["width"]
    # Act
    page_width = phone.evaluate("() => document.documentElement.scrollWidth")
    # Assert
    assert page_width <= width


# --- the bars ----------------------------------------------------------------


def test_the_bar_below_ends_at_the_edge_of_the_screen(phone):
    # Arrange
    height = phone.viewport_size["height"]
    # Act
    bar = _box(phone, "#writer-mobile-panes")
    # Assert
    assert abs(bar["y"] + bar["height"] - height) <= 1


def test_the_switch_and_the_bar_below_have_places_of_44_px(phone):
    # Arrange
    buttons = phone.locator("#writer-pane-switch button, #writer-mobile-panes button")
    # Act
    sizes = [box for box in (one.bounding_box() for one in buttons.all()) if box]
    # Assert
    assert [min(box["width"], box["height"]) >= 44 for box in sizes] == [True] * 4


def test_the_bar_above_fits_beside_the_state(phone):
    # Arrange
    width = phone.viewport_size["width"]
    parts = ("#section-tabs select", "#writer-pane-switch", "#save-status")
    # Act
    edges = [edge for one in parts for box in [_box(phone, one)]
             for edge in (box["x"], box["x"] + box["width"])]
    # Assert
    assert edges == sorted(edges) and edges[-1] <= width


def test_the_sections_are_listed_as_a_paper_has_them(phone):
    # Arrange
    phone.locator('[data-mobile-pane="files"]').click()
    # Act
    names = phone.locator(".writer-section-item").evaluate_all(
        "rows => rows.map((row) => row.firstChild.textContent)"
    )
    # Assert
    assert names == [
        "Abstract", "Introduction", "Methods", "Results", "Discussion",
        "Highlights", "Data Availability", "Additional Info", "Wordcount",
    ]


# --- where one was -------------------------------------------------------------


def _opened(page):
    """The name of the open section, once the page has one."""
    page.locator("#section-tabs select option").first.wait_for(state="attached")
    page.locator(".editor-container .view-line", has_text="shelf lamps").first.wait_for()
    return page.locator("#section-tabs select option:checked").inner_text()


def test_a_paper_opens_where_one_was(phone):
    # Arrange
    phone.locator("#section-tabs select").select_option(f"{CONTENTS}/methods.tex")
    phone.locator(".editor-container .view-line", has_text="Methods").first.wait_for()
    # Act
    phone.reload()
    # Assert
    assert _opened(phone) == "Methods"


def test_a_paper_opens_at_its_beginning_when_that_section_is_gone(phone, writer):
    # Arrange
    gone = writer.root / CONTENTS / "highlights.tex"
    kept = gone.read_text()
    phone.locator("#section-tabs select").select_option(f"{CONTENTS}/highlights.tex")
    phone.locator(".editor-container .view-line", has_text="Highlights").first.wait_for()
    gone.unlink()
    # Act
    phone.reload()
    name = _opened(phone)
    gone.write_text(kept)
    # Assert
    assert name == "Abstract"


def test_an_address_with_a_section_goes_before_the_last_place(phone):
    # Arrange
    phone.locator("#section-tabs select").select_option(f"{CONTENTS}/methods.tex")
    phone.locator(".editor-container .view-line", has_text="Methods").first.wait_for()
    # Act
    phone.goto(phone.url.split("?")[0] + "?section=results")
    # Assert
    assert _opened(phone) == "Results"


# --- what left the bar -------------------------------------------------------


def test_every_control_that_left_the_bar_is_under_more(phone):
    # Arrange
    phone.locator(MORE).click()
    # Act
    for one in UNDER_MORE:
        phone.locator(one).first.scroll_into_view_if_needed()
    # Assert
    assert _visible(phone, UNDER_MORE) == list(UNDER_MORE)


def test_the_text_shows_none_of_them(phone):
    # Arrange
    phone.locator(MORE).click()
    # Act
    phone.locator(TEXT).click()
    # Assert
    assert _visible(phone, UNDER_MORE) == []


def test_the_bars_of_the_site_come_back_under_more(phone):
    # Arrange
    header = phone.locator("[data-stx-app-header]").first
    before = header.is_visible()
    # Act
    phone.locator(MORE).click()
    # Assert
    assert (before, header.is_visible()) == (False, True)


def test_the_bars_of_the_site_leave_with_the_text(phone):
    # Arrange
    phone.locator(MORE).click()
    # Act
    phone.locator(TEXT).click()
    # Assert
    assert not phone.locator("[data-stx-app-header]").first.is_visible()


def test_a_dock_of_the_site_covers_no_place_of_the_bar_below(phone):
    # Arrange: a dock as a host lays it over the bottom of every page.
    phone.evaluate(
        """() => document.body.insertAdjacentHTML('beforeend',
          '<nav data-site-dock style="position:fixed;bottom:6px;left:30%;width:40%;height:44px;z-index:9999"></nav>')"""
    )
    # Act
    phone.locator(MORE).click()
    dock, bar = _box(phone, "[data-site-dock]"), _box(phone, "#writer-mobile-panes")
    # Assert
    assert bar["y"] + bar["height"] <= dock["y"]


def test_a_japanese_page_has_japanese_bars(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 390, 844, locale="ja-JP") as page:
        # Act
        bar = page.locator("#writer-mobile-panes button").all_text_contents()
    # Assert
    assert bar == ["目次", "その他"]


JAPANESE_CONTROLS = {
    "#btn-compile": "PDF にする",
    "#btn-toggle-log": "ログ",
    "#doc-type-select option:checked": "本文",
}


@pytest.mark.parametrize("control", JAPANESE_CONTROLS)
def test_a_japanese_page_has_japanese_controls(browser, writer, control):  # noqa: F811
    # Arrange
    with _page(browser, writer, 390, 844, locale="ja-JP") as page:
        # Act
        words = page.locator(control).text_content().strip()
    # Assert
    assert words == JAPANESE_CONTROLS[control]


RAIL = ["PDF", "引用", "図", "表", "共著者", "変更", "詳細"]


def test_a_japanese_desktop_page_has_a_japanese_rail(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, locale="ja-JP", phone=False) as page:
        # Act
        words = page.locator(".insert-bar-btn span:not([data-hints-count])").all_inner_texts()
    # Assert
    assert words == RAIL


def test_the_words_of_a_japanese_rail_stay_inside_it(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, locale="ja-JP", phone=False) as page:
        # Act
        wide = page.evaluate(
            "() => [...document.querySelectorAll('.insert-bar-btn')]"
            ".filter((button) => button.scrollWidth > button.clientWidth).length"
        )
    # Assert
    assert wide == 0


def test_the_menu_of_the_pdf_is_japanese_on_a_japanese_page(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, locale="ja-JP", phone=False) as page:
        # Act
        words = page.locator("#pdf-menu-list button span").all_text_contents()
    # Assert
    assert [word for word in words if word.isascii()] == []


def test_a_japanese_desktop_page_says_saved_in_japanese(browser, tmp_path):  # noqa: F811
    # Arrange
    root = tmp_path / "manuscript"
    _long_paper(root)
    with two.writer_server(root) as address:
        paper = SimpleNamespace(root=root, address=address)
        with _page(browser, paper, 1440, 900, locale="ja-JP", phone=False) as page:
            # Act
            two.write(page, " More.")
            page.wait_for_function(
                "() => document.querySelector('#save-status').classList.contains('saved')"
            )
            words = page.locator(STATE).text_content().strip()
    # Assert
    assert words == "保存済み"


def test_a_japanese_page_names_an_unwritten_section_in_japanese(browser, tmp_path):  # noqa: F811
    # Arrange
    root = tmp_path / "manuscript"
    _long_paper(root)
    (root / CONTENTS / "discussion.tex").write_text("\\section{Discussion}\n")
    (root / "01_manuscript" / "base.tex").write_text(
        "\\begin{document}\n\\input{./01_manuscript/contents/discussion}\n\\end{document}\n"
    )
    with two.writer_server(root) as address:
        paper = SimpleNamespace(root=root, address=address)
        with _page(browser, paper, 1440, 900, locale="ja-JP", phone=False) as page:
            # Act
            page.locator(".left-out-line").wait_for()
            names = page.locator(".left-out-line .left-out-name").all_text_contents()
    # Assert
    assert names == ["考察"]


def test_a_japanese_page_counts_in_japanese(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 390, 844, locale="ja-JP") as page:
        # Act
        length = page.locator(".writer-section-length").first.text_content()
    # Assert
    assert re.fullmatch(r"[1-9][\d,]*語", length), length


# --- icons, and words that can be read ---------------------------------------

STATE, LINE = "#save-status", ".in-use-line .changed-file-words"
NOTICE = "#compile-status-text"
#: What is measured in each state: the size and the contrast of its words.
STATES = {
    "saved": STATE, "saving": STATE, "error": STATE, "not saved": STATE,
    "in use": LINE, "pdf": NOTICE,
}
READ = """selector => {
  const paint = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const over = (colour, below) => {
    paint.fillStyle = `rgb(${below.join(' ')})`;
    paint.fillRect(0, 0, 1, 1);
    paint.fillStyle = colour;
    paint.fillRect(0, 0, 1, 1);
    return [...paint.getImageData(0, 0, 1, 1).data].slice(0, 3);
  };
  const light = (rgb) => rgb.map((v) => v / 255)
    .map((v) => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
    .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0);
  return [...document.querySelectorAll(selector)].filter((e) => e.getClientRects().length).map((e) => {
    const layers = [];
    for (let up = e; up; up = up.parentElement) layers.unshift(getComputedStyle(up).backgroundColor);
    const ground = layers.reduce((below, colour) => over(colour, below), [255, 255, 255]);
    const [a, b] = [light(over(getComputedStyle(e).color, ground)), light(ground)].sort((x, y) => y - x);
    const icon = e.querySelector('svg')?.getBoundingClientRect();
    return {
      words: e.textContent.trim(), size: parseFloat(getComputedStyle(e).fontSize),
      contrast: (a + 0.05) / (b + 0.05), icon: icon ? Math.min(icon.width, icon.height) : 0,
      cut: e.scrollWidth > e.clientWidth + 1,
    };
  });
}"""


def _bring(page, state, root, browser, address):  # noqa: F811
    """The page as a person sees it in this state."""
    if state == "pdf":
        page.locator('[data-mobile-pane="preview"]').click()
        page.locator(NOTICE).wait_for()
        return
    if state == "in use":
        page.locator(".in-use-line").wait_for()
        return
    if state == "saved":
        return
    if state == "error":
        page.route("**/api/file*", lambda r: r.abort() if r.request.method == "POST" else r.continue_())
    if state == "saving":
        page.route("**/api/file*", lambda r: None if r.request.method == "POST" else r.continue_())
    if state == "not saved":
        file = root / CONTENTS / "abstract.tex"

        def somebody_else(route):
            # Just before the save, never earlier: a page without a text of its
            # own would only show the new one, and there is nothing to refuse.
            if "Typed." in (route.request.post_data or ""):
                file.write_text(file.read_text() + "Somebody else.\n")
            route.continue_()

        page.route("**/api/file*", somebody_else)
    page.locator(".editor-container .view-line").nth(1).click()
    page.keyboard.type("Typed.")
    shown = {"error": "error", "saving": "saving", "not saved": "error"}[state]
    page.locator(f"{STATE}.{shown}").wait_for()


@contextmanager
def _in_state(browser, tmp_path, state, scheme, locale, width=390):  # noqa: F811
    root = tmp_path / "manuscript"
    _long_paper(root)
    _pdf(root / "01_manuscript/manuscript.pdf")
    with two.writer_server(root) as address:
        writer = SimpleNamespace(root=root, address=address)
        other = None
        if state == "in use":
            other = browser.new_context().new_page()
            other.goto(address)
            other.locator(".editor-container .view-line").nth(1).click()
            other.keyboard.type("Mine now.")
            two.wait_saved(other)
        context = browser.new_context(
            viewport={"width": width, "height": 844}, locale=locale, color_scheme=scheme,
            has_touch=True, is_mobile=True,
        )
        page = context.new_page()
        page.set_default_timeout(PATIENCE_MS)
        page.goto(writer.address)
        page.evaluate("s => localStorage.setItem('scitex-theme-preference', s)", scheme)
        page.evaluate("s => localStorage.setItem('stx-theme', s)", scheme)
        page.goto(writer.address + ENGLISH)
        page.wait_for_function(
            "s => document.documentElement.dataset.theme === s"
            " && document.querySelector('.view-lines')?.textContent.includes('lamps')",
            arg=scheme,
        )
        try:
            _bring(page, state, root, browser, address)
            yield page
        finally:
            context.close()
            if other:
                other.context.close()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("state", STATES)
def test_the_words_of_a_state_can_be_read(one_at_a_time, browser, tmp_path, state, scheme):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, state, scheme, "en-US") as page:
        # Act
        [seen] = page.evaluate(READ, STATES[state])
    # Assert
    assert seen["words"] and seen["size"] >= 13 and seen["contrast"] >= 4.5, seen


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_places_of_the_bars_can_be_read(browser, tmp_path, scheme):  # noqa: F811
    # Arrange
    places = "#writer-pane-switch button, #writer-mobile-panes button, #section-tabs select"
    with _in_state(browser, tmp_path, "saved", scheme, "en-US") as page:
        # Act
        seen = page.evaluate(READ, places)
    # Assert
    assert len(seen) == 5 and [s for s in seen if s["size"] < 13 or s["contrast"] < 4.5] == []


@pytest.mark.parametrize("state", ["saved", "saving", "error", "not saved", "in use"])
def test_a_state_has_an_icon_beside_its_words(one_at_a_time, browser, tmp_path, state):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, state, "light", "en-US") as page:
        # Act
        [seen] = page.evaluate(READ, STATES[state])
    # Assert
    assert seen["words"] and seen["icon"] >= 14, seen


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
def test_each_place_of_the_bar_below_has_an_icon_and_its_whole_word(browser, tmp_path, locale, width):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, "saved", "light", locale, width) as page:
        # Act
        seen = page.evaluate(READ, "#writer-mobile-panes button")
    # Assert
    assert [(bool(s["words"]), s["icon"] >= 14, s["cut"]) for s in seen] == [(True, True, False)] * 2


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
def test_that_no_pdf_is_made_now_is_said_whole(browser, tmp_path, locale, width):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, "pdf", "light", locale, width) as page:
        # Act
        [seen] = page.evaluate(READ, NOTICE)
    # Assert
    assert seen["words"] and not seen["cut"], seen


#: How far the icon and the words of the state stand out of their place.
OUTSIDE = """selector => {
  const state = document.querySelector(selector), box = state.getBoundingClientRect();
  const words = document.createRange();
  words.selectNodeContents(state);
  const parts = [...words.getClientRects(), state.querySelector('svg').getBoundingClientRect()];
  return Math.round(Math.max(...parts.map((p) => Math.max(box.left - p.left, p.right - box.right))));
}"""


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
@pytest.mark.parametrize("state", ["saved", "saving", "error", "not saved"])
def test_the_state_is_not_cut_beside_an_english_text(browser, tmp_path, state, locale, width):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, state, "light", locale, width) as page:
        # Act
        outside = page.evaluate(OUTSIDE, STATE)
    # Assert
    assert outside <= 0


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("locale", ["en-US", "ja-JP"])
def test_the_state_is_not_cut_beside_a_japanese_text(browser, tmp_path, locale, width):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, "saved", "light", locale, width) as page:
        page.locator("#section-tabs select").select_option(f"{CONTENTS}/introduction.tex")
        page.locator("#paper-language-select").select_option("ja", force=True)
        page.locator(".editor-container .view-line", has_text="照明").first.wait_for()
        page.locator(f"{STATE}.saved").wait_for()
        # Act
        outside = page.evaluate(OUTSIDE, STATE)
    # Assert
    assert outside <= 0


@pytest.mark.parametrize("width", [390, 320])
@pytest.mark.parametrize("state", ["saved", "error"])
def test_beside_the_pdf_the_state_of_the_text_is_an_icon_that_is_not_cut(browser, tmp_path, state, width):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, state, "light", "ja-JP", width) as page:
        # Act
        page.locator('[data-mobile-pane="preview"]').click()
        page.locator(".stx-pdf-page").first.wait_for()
        seen = page.evaluate("""s => {
          const state = document.querySelector(s), box = state.getBoundingClientRect();
          const icon = state.querySelector('svg').getBoundingClientRect();
          const word = state.querySelector('span');
          return { whole: icon.width >= 14 && icon.left >= box.left && icon.right <= box.right,
            beside: icon.left >= document.querySelector('#section-tabs select').getBoundingClientRect().right,
            wide: word.getBoundingClientRect().width, spoken: word.textContent !== '' };
        }""", STATE)
    # Assert
    assert seen["whole"] and seen["beside"] and seen["wide"] <= 1 and seen["spoken"], seen


def test_the_language_can_still_be_heard_and_chosen(phone):
    # Arrange
    choice = phone.locator("#paper-language-select")
    # Act
    said = choice.get_attribute("aria-label"), choice.locator("option").all_text_contents()
    # Assert
    assert said == ("Language of the text", ["English", "日本語"])


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_section_looks_like_a_choice(browser, tmp_path, scheme):  # noqa: F811
    # Arrange
    with _in_state(browser, tmp_path, "saved", scheme, "en-US") as page:
        # Act
        seen = page.locator("#section-tabs select").evaluate("""e => {
          const own = getComputedStyle(e), bar = getComputedStyle(e.closest('.writer-toolbar'));
          return [own.borderTopColor !== own.backgroundColor, own.backgroundColor !== bar.backgroundColor,
            own.backgroundColor !== 'rgba(0, 0, 0, 0)'];
        }""")
    # Assert: a box of its own.
    assert seen == [True, True, True]


def test_the_bars_have_no_letters_of_an_icon_font(phone):
    # Arrange
    letters = ".writer-toolbar i[class*='fa-'], #writer-mobile-panes i[class*='fa-']"
    # Act
    seen = []
    for pane in ("editor", "preview"):
        phone.locator(f'[data-mobile-pane="{pane}"]').click()
        seen += [one for one in phone.locator(letters).all() if one.is_visible()]
    # Assert
    assert seen == []


def test_a_button_with_an_icon_alone_has_a_spoken_name(phone):
    # Arrange
    phone.locator('[data-mobile-pane="preview"]').click()
    # Act
    button = phone.locator("#btn-pdf-menu")
    # Assert
    assert button.get_attribute("aria-label")


def test_a_wide_screen_keeps_its_words_alone(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, phone=False) as wide:
        # Act
        icons = [one for one in wide.locator(".writer-icon").all() if one.is_visible()]
    # Assert
    assert icons == []


# --- turning the phone -------------------------------------------------------


def _toolbar(page):
    """The controls of the toolbar, in their order."""
    return page.evaluate(
        "() => [...document.querySelectorAll('.writer-toolbar [id]')].map((e) => e.id)"
    )


def test_a_wide_screen_gets_its_toolbar_back_as_it_was(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, phone=False) as wide:
        usual = _toolbar(wide)
        wide.set_viewport_size({"width": 390, "height": 844})
        wide.wait_for_timeout(300)
        # Act
        wide.set_viewport_size({"width": 1440, "height": 900})
        wide.wait_for_timeout(300)
        again = _toolbar(wide)
    # Assert
    assert again == usual


def test_a_wide_screen_never_asks_the_host_for_the_whole_screen(browser, writer):  # noqa: F811
    # Arrange
    with _page(browser, writer, 1440, 900, phone=False) as wide:
        # Act
        asked = wide.evaluate("() => document.documentElement.dataset.stxImmersive ?? null")
    # Assert
    assert asked is None


# --- the PDF -----------------------------------------------------------------


def test_the_pdf_is_as_wide_as_the_phone(phone):
    # Arrange
    phone.locator('[data-mobile-pane="preview"]').click()
    phone.locator(WORDS).first.wait_for(state="attached")
    phone.wait_for_timeout(1500)
    # Act
    left, right = phone.evaluate(
        """words => {
          const lines = [...document.querySelectorAll(words)]
            .map((e) => e.getBoundingClientRect()).filter((r) => r.width > 100);
          return [Math.min(...lines.map((r) => r.left)), Math.max(...lines.map((r) => r.right))];
        }""",
        WORDS,
    )
    # Assert
    assert left <= 24 and 0 <= phone.viewport_size["width"] - right <= 12


def test_the_pdf_begins_below_the_bar(phone):
    # Arrange
    phone.locator('[data-mobile-pane="preview"]').click()
    phone.locator(".stx-pdf-page").first.wait_for()
    # Act
    top = _box(phone, "#pdf-container")["y"]
    # Assert
    assert top <= 60


def test_the_menu_of_the_pdf_is_in_the_bar_above(phone):
    # Arrange
    phone.locator('[data-mobile-pane="preview"]').click()
    # Act
    phone.locator("#btn-pdf-menu").click()
    # Assert
    assert _visible(phone, ("#btn-pdf-download", "#btn-pdf-fit")) == [
        "#btn-pdf-download", "#btn-pdf-fit",
    ]


# --- saving ------------------------------------------------------------------


@pytest.fixture(params=sorted(SIZES))
def alone(request, browser, tmp_path):  # noqa: F811
    """A paper nobody else has open: a page that typed holds its section for a while."""
    root = tmp_path / "manuscript"
    _long_paper(root)
    with two.writer_server(root) as address:
        writer = SimpleNamespace(root=root, address=address)
        with _page(browser, writer, *SIZES[request.param]) as page:
            yield page, root


def test_a_text_typed_on_the_phone_is_saved(alone):
    # Arrange
    phone, root = alone
    text = f"Typed on {phone.viewport_size['width']} px."
    phone.locator(".editor-container .view-line").nth(1).click()
    phone.keyboard.press("Home")
    # Act
    phone.keyboard.type(text)
    two.wait_shown(phone, text)
    two.wait_saved(phone)
    # Assert
    assert text in (root / CONTENTS / "abstract.tex").read_text()


def test_a_text_changed_elsewhere_is_not_written_over_from_the_phone(alone):
    # Arrange
    phone, root = alone
    file = root / CONTENTS / "abstract.tex"
    theirs = file.read_text() + f"Another person at {phone.viewport_size['width']}.\n"
    file.write_text(theirs)
    phone.locator(".editor-container .view-line").nth(1).click()
    # Act
    phone.keyboard.type("Too late.")
    two.wait_line(phone, "keepCopy")
    # Assert
    assert file.read_text() == theirs


# ---- the row above the text, when saving has stopped and the PDF is turned off

ROW = """() => {
  const words = document.querySelector("#save-status");
  words.className = "save-status error"; words.textContent = "未保存";
  const line = document.querySelector(".compile-status-text");
  line.hidden = false; line.textContent = "このサーバーでは、いま PDF の作成を止めています";
  const parts = ["#doc-type-select", "#section-tabs select", "#save-status",
    "#compile-lamp", ".compile-status-text", "#btn-compile", "#btn-toggle-log"];
  const boxes = parts.map((s) => [s, document.querySelector(s).getBoundingClientRect()])
    .filter(([, b]) => b.width && b.height);
  const over = [];
  boxes.forEach(([a, x], i) => boxes.slice(i + 1).forEach(([b, y]) => {
    if (Math.min(x.right, y.right) - Math.max(x.left, y.left) > 1
      && Math.min(x.bottom, y.bottom) - Math.max(x.top, y.top) > 1) over.push(`${a} ${b}`); }));
  return { over, height: words.getBoundingClientRect().height };
}"""


@pytest.fixture(params=[1440, 1060, 800], ids=["wide", "beside a chat", "small"])
def full_row(request, browser, writer):  # noqa: F811
    with _page(browser, writer, request.param, 900, locale="ja-JP", phone=False) as page:
        yield page


def test_nothing_in_the_row_lies_over_something_else(full_row):
    # Arrange
    page = full_row
    # Act
    row = page.evaluate(ROW)
    # Assert
    assert row["over"] == []


def test_the_state_of_the_text_stands_on_one_line(full_row):
    # Arrange
    page = full_row
    # Act
    row = page.evaluate(ROW)
    # Assert
    assert row["height"] < 24
