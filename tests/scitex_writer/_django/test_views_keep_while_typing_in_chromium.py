"""A typed word outlives a page that ends without a goodbye, in a real browser.

The page's process is killed, so no "the page is left" is ever heard. What was
typed has to be there by itself when the section is opened again.
"""

from __future__ import annotations

import os
import signal

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import (  # noqa: F401 - two are fixtures
    CONTENTS,
    browser,
    open_methods,
    shared,
)
from .test_views_two_editors_in_chromium import shown, wait_file, wait_saved, write

pytestmark = pytest.mark.timeout(400)

LINE = ".changed-file-line:not(.new-page-line, .kept-words-line, .in-use-line)"
KEPT = """() => Object.entries(localStorage)
    .filter(([key]) => key.startsWith("writer-unsaved:"))
    .map(([, value]) => JSON.parse(value).text)"""
FULL = """() => {
    Storage.prototype.setItem = () => {
        throw new DOMException("full", "QuotaExceededError");
    };
}"""


def kill_pages(browser):  # noqa: F811
    """End the processes of all pages, as a crash or the system does."""
    devtools = browser.new_browser_cdp_session()
    processes = devtools.send("SystemInfo.getProcessInfo")["processInfo"]
    for process in processes:
        if process["type"] == "renderer":
            os.kill(process["id"], signal.SIGKILL)


def open_again_here(page, address=None):
    page.goto(address or page.url)
    page.wait_for_function(
        "() => document.querySelector('.view-lines')?.textContent.includes('Introduction')"
    )


def open_again(page):
    """The same browser, the same address, a new page."""
    again = page.context.new_page()
    open_again_here(again, page.url)
    return again


#: What happens to a save on its way: it arrives, it hangs, there is no network.
NETWORKS = {
    "normal": lambda route: route.continue_(),
    "slow": lambda route: None,
    "none": lambda route: route.abort(),
}


@pytest.mark.parametrize("network", NETWORKS)
@pytest.mark.parametrize("after_ms", [200, 1000, 3000])
def test_a_word_outlives_the_killed_page(shared, browser, network, after_ms):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS[network])
    write(page, "Zugvogel.")
    page.wait_for_timeout(after_ms)
    # Act
    kill_pages(browser)
    again = open_again(page)
    again.wait_for_timeout(4000)
    # Assert
    assert shared.section.read_text().count("Zugvogel.") == 1


def test_a_second_tab_leaves_the_word_with_the_living_one(shared, browser):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS["slow"])
    write(page, "Zugvogel.")
    page.wait_for_timeout(400)
    # Act
    second = open_again(page)
    second.wait_for_timeout(3000)
    # Assert
    assert "Zugvogel." not in shown(second)


def test_a_full_browser_says_that_the_text_is_only_here(shared, browser):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS["slow"])
    page.evaluate(FULL)
    # Act
    write(page, "Zugvogel.")
    page.locator(LINE).wait_for()
    # Assert
    assert "only on this screen" in page.locator(LINE).inner_text()


def refuse_saves(route):
    if "content" in (route.request.post_data_json or {}):
        route.fulfill(status=500, body="{}")
    else:
        route.continue_()


def put_back(page, answer):
    """Remove a saved word, and put it back; the answer to the removal is missing."""
    write(page, "Zugvogel.")
    wait_saved(page)
    removals = []

    def without_answer(route):
        if removals or "content" not in (route.request.post_data_json or {}):
            return route.continue_()
        removals.append(route.fetch())  # it arrives
        return route.abort() if answer == "lost" else None

    page.route("**/api/file?*", without_answer)
    for _ in "Zugvogel.":
        page.keyboard.press("Backspace")
    page.wait_for_timeout(1300)
    page.keyboard.insert_text("Zugvogel.")
    page.wait_for_timeout(300)


@pytest.mark.parametrize("answer", ["slow", "lost"])
def test_nothing_is_called_saved_that_the_server_lacks(shared, answer):  # noqa: F811
    # Arrange
    page = shared.open("1")
    # Act
    put_back(page, answer)
    said = page.locator("#save-status").inner_text()
    page.unroute_all(behavior="ignoreErrors")
    # Assert
    assert said != "Saved"


@pytest.mark.parametrize("answer", ["slow", "lost"])
def test_a_word_that_was_put_back_outlives_a_closed_tab(shared, answer):  # noqa: F811
    # Arrange
    page = shared.open("1")
    put_back(page, answer)
    page.unroute_all(behavior="ignoreErrors")
    # Act
    page.close(run_before_unload=True)
    again = open_again(page)
    again.wait_for_timeout(4000)
    # Assert
    assert shared.section.read_text().count("Zugvogel.") == 1


def test_a_section_is_not_left_while_its_text_is_only_on_the_screen(shared):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", refuse_saves)
    page.evaluate(FULL)
    write(page, "Zugvogel.")
    page.wait_for_timeout(1500)
    # Act
    page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")
    page.wait_for_timeout(1500)
    # Assert
    assert "Zugvogel." in shown(page)


@pytest.mark.parametrize("network", ["normal", "none"])
def test_a_pause_in_a_converted_word_sends_no_half(shared, network):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS[network])
    write(page, "Zugvogel.")
    page.wait_for_timeout(400)
    devtools = page.context.new_cdp_session(page)
    # Act
    devtools.send(
        "Input.imeSetComposition",
        {"text": "すいm", "selectionStart": 3, "selectionEnd": 3},
    )
    page.wait_for_timeout(2500)
    # Assert
    assert "すいm" not in shared.section.read_text()


def test_half_a_converted_word_is_kept_with_what_was_before(shared):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS["slow"])
    write(page, "Zugvogel.")
    page.wait_for_timeout(400)
    devtools = page.context.new_cdp_session(page)
    # Act
    devtools.send(
        "Input.imeSetComposition",
        {"text": "すいm", "selectionStart": 3, "selectionEnd": 3},
    )
    page.wait_for_timeout(400)
    # Assert
    assert ["Zugvogel.すいm" in text for text in page.evaluate(KEPT)] == [True]


@pytest.fixture
def lost_in_methods(shared, browser):  # noqa: F811
    """A word typed into the methods, the page killed; the paper opens elsewhere."""
    page = shared.open("1")
    open_methods(page)
    page.route("**/api/file?*", NETWORKS["none"])
    write(page, "Zugvogel.")
    page.wait_for_timeout(1000)
    kill_pages(browser)

    def again(kept_for="", moved_to="", address="?section=introduction"):
        opened = page.context.new_page()
        if moved_to:  # as if it had been typed there
            opened.add_init_script(
                f"""for (const key of Object.keys(localStorage)) {{
                    if (!key.includes("{kept_for}")) continue;
                    localStorage.setItem(key.replace("{kept_for}", "{moved_to}"), localStorage[key]);
                    localStorage.removeItem(key);
                }}"""
            )
        # Without a section in its address the page goes where the person was last.
        opened.goto(f"{page.url.split('?')[0]}{address}")
        opened.locator(LINE).wait_for(timeout=30_000)
        return opened

    yield again


def test_the_paper_opens_where_the_word_was_typed_and_shows_it(lost_in_methods):
    # Arrange
    # Act
    page = lost_in_methods(address="")
    # Assert
    assert ("Methods" in shown(page), "Zugvogel." in shown(page)) == (True, True)


def test_a_word_kept_for_another_section_is_named(lost_in_methods):
    # Arrange
    # Act
    page = lost_in_methods()
    # Assert
    assert "methods.tex" in page.locator(LINE).inner_text()


def test_the_line_says_until_when_the_word_is_kept(lost_in_methods):
    # Arrange
    page = lost_in_methods()
    day = page.evaluate(
        """() => new Date(Date.now() + 7 * 86400000).toLocaleDateString(
            document.documentElement.lang, { month: "long", day: "numeric" })"""
    )
    # Act
    said = page.locator(LINE).inner_text()
    # Assert
    assert f"until {day}" in said


def test_the_named_word_is_opened_with_its_section(shared, lost_in_methods):  # noqa: F811
    # Arrange
    page = lost_in_methods()
    # Act
    page.locator(f'{LINE} [data-choice="openCopy"]').click()
    page.wait_for_timeout(4000)
    # Assert
    assert "Zugvogel." in shared.section.with_name("methods.tex").read_text()


def test_the_word_of_a_file_that_is_gone_is_saved_as_a_copy(shared, lost_in_methods):  # noqa: F811
    # Arrange
    shared.section.with_name("methods.tex").rename(shared.section.with_name("mice.tex"))
    page = lost_in_methods()
    # Act
    page.locator(f'{LINE} [data-choice="keepCopy"]').click()
    copy = wait_file(page, shared.section.with_name("methods (2).tex"), bool)
    # Assert
    assert "Zugvogel." in (copy or "")


def test_the_word_of_another_document_opens_no_file_of_the_same_name(
    shared,  # noqa: F811
    lost_in_methods,
):
    # Arrange: the word belongs to the methods of the supplement
    own = shared.section.with_name("methods.tex")
    before = own.read_text()
    supplement = "02_supplementary/contents/methods.tex"
    (shared.section.parents[2] / supplement).write_text("Supplement.")
    page = lost_in_methods(f"{CONTENTS}/methods.tex", supplement)
    # Act
    page.locator(f'{LINE} [data-choice]:not([data-choice="close"])').first.click()
    page.wait_for_timeout(4000)
    # Assert
    assert ("Methods" in shown(page), own.read_text()) == (False, before)


def test_a_page_opened_unseen_shows_the_word_when_it_is_looked_at(shared, browser):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.route("**/api/file?*", NETWORKS["none"])
    write(page, "Zugvogel.")
    page.wait_for_timeout(1000)
    kill_pages(browser)
    unseen = page.context.new_page()
    unseen.add_init_script(
        """window.seen = "hidden";
        Object.defineProperty(document, "visibilityState", { get: () => window.seen });"""
    )
    open_again_here(unseen, page.url)
    unseen.wait_for_timeout(3000)
    before = "Zugvogel." in shown(unseen)
    # Act
    unseen.evaluate(
        """() => { window.seen = "visible"; document.dispatchEvent(new Event("visibilitychange")); }"""
    )
    unseen.wait_for_timeout(3000)
    # Assert
    assert (before, "Zugvogel." in shown(unseen)) == (False, True)


def test_a_section_opened_again_as_the_page_is_hidden_keeps_both_words(shared):  # noqa: F811
    # Arrange: left while the server takes nothing
    page = shared.open("1")
    page.route("**/api/file?*", refuse_saves)
    write(page, "Zugvogel.")
    page.wait_for_timeout(1000)
    open_methods(page)
    page.evaluate(
        """() => {
            window.seen = "hidden";
            Object.defineProperty(document, "visibilityState", { get: () => window.seen });
            document.dispatchEvent(new Event("visibilitychange"));
        }"""
    )
    page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/introduction.tex")
    page.wait_for_function(
        "() => document.querySelector('.view-lines').textContent.includes('Introduction')"
    )
    write(page, "Taube.")
    page.wait_for_timeout(400)
    # Act
    page.unroute("**/api/file?*")
    page.evaluate(
        """() => { window.seen = "visible"; document.dispatchEvent(new Event("visibilitychange")); }"""
    )
    wait_saved(page)
    # Assert
    written = shared.section.read_text()
    assert (written.count("Zugvogel."), written.count("Taube.")) == (1, 1)


def test_a_copy_in_another_document_has_no_button_that_does_nothing(
    shared,  # noqa: F811
    lost_in_methods,
):
    # Arrange
    supplement = "02_supplementary/contents/methods.tex"
    (shared.section.parents[2] / supplement).write_text("Supplement.")
    page = lost_in_methods(f"{CONTENTS}/methods.tex", supplement)
    # Act
    page.locator(f'{LINE} [data-choice="openCopy"]').click()
    page.wait_for_timeout(4000)
    # Assert
    line = page.locator(LINE)
    assert ("supplementary/methods (2).tex" in line.inner_text(), line.locator("button").count()) == (True, 1)


def test_a_hidden_tab_takes_no_word_of_a_closed_one(shared):  # noqa: F811
    # Arrange
    hidden = shared.open("1")
    hidden.evaluate(
        """() => {
            Object.defineProperty(document, "visibilityState", { get: () => "hidden" });
            document.dispatchEvent(new Event("visibilitychange"));
        }"""
    )
    second = open_again(hidden)
    second.route("**/api/file?*", NETWORKS["none"])
    write(second, "Zugvogel.")
    second.wait_for_timeout(1000)
    # Act
    second.close()
    hidden.wait_for_timeout(18_000)
    # Assert
    assert "Zugvogel." not in shown(hidden)


def test_a_page_that_knows_nobody_says_when_a_text_is_only_here(shared):  # noqa: F811
    # Arrange
    page = shared.open("1")
    page.add_init_script(
        """new MutationObserver((_, seen) => {
            const root = document.querySelector("[data-person]");
            if (root) { root.dataset.person = ""; seen.disconnect(); }
        }).observe(document, { childList: true, subtree: true });"""
    )
    open_again_here(page)
    page.route("**/api/file?*", refuse_saves)
    # Act
    write(page, "Zugvogel.")
    page.locator(LINE).wait_for()
    # Assert
    assert "only on this screen" in page.locator(LINE).inner_text()


def test_without_locks_the_word_stays_with_the_living_tab(shared):  # noqa: F811
    # Arrange: as on a plain http address of a network
    page = shared.open("1")
    page.context.add_init_script(
        "Object.defineProperty(Navigator.prototype, 'locks', { value: undefined });"
    )
    open_again_here(page)
    page.route("**/api/file?*", NETWORKS["none"])
    write(page, "Zugvogel.")
    page.wait_for_timeout(1000)
    # Act
    second = open_again(page)
    second.wait_for_timeout(4000)
    # Assert
    assert "Zugvogel." not in shown(second)
