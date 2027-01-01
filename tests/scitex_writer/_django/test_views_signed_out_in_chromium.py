"""The sign-in ends while somebody writes: said at once, and nothing is lost."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import CONTENTS, shared  # noqa: E402, F401
from .test_views_two_editors_in_chromium import (  # noqa: E402
    browser,  # noqa: F401
    shown,
    wait_saved,
    write,
)

pytestmark = pytest.mark.timeout(400)

LINE = ".in-use-line"
SIGN_IN = f'{LINE} [data-choice="signIn"]'
SENTENCE = "You are signed out. To save your text, sign in again."


def _sent_to_sign_in(route):
    """A host sends to its sign-in page; the browser follows that by itself."""
    route.fulfill(status=302, headers={"Location": route.request.frame.url})


def _token_refused(route):
    route.fulfill(status=403, content_type="text/html", body="<h1>Forbidden</h1>")


def _not_signed_in(route):
    route.fulfill(status=401, content_type="application/json", body="{}")


REFUSALS = [_sent_to_sign_in, _token_refused, _not_signed_in]


def _goes_out(page, refusal=_sent_to_sign_in):
    """From now on the server knows this person no more."""
    page.route("**/api/**", refusal)


def _choose_methods(page):
    page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")


def _said(page) -> str:
    # Sooner than the page would ask by itself, every 15 seconds.
    page.locator(SIGN_IN).wait_for(timeout=5000)
    return page.locator(f"{LINE} [role=status]").inner_text()


def _can_write(page, text) -> bool:
    write(page, text)
    return text in shown(page)


@pytest.fixture(params=[1440, 390], ids=["desktop", "phone"])
def ada(shared, request):  # noqa: F811
    """Ada's page, on a wide screen and on a phone; one sentence is saved."""
    # In this size from the start: a click while the editor draws its lines anew misses them.
    page = shared.open("1", viewport={"width": request.param, "height": 844})
    write(page, "Ada wrote this.")
    wait_saved(page)
    yield SimpleNamespace(page=page, shared=shared)


@pytest.mark.parametrize("choices", [["keepCopy"], ["compare", "saveThis"]])
def test_a_choice_without_a_sign_in_says_so(ada, choices):
    # Arrange
    page = ada.page
    section = ada.shared.section
    section.write_text(section.read_text() + "Written elsewhere.")
    write(page, " And more.")
    page.locator('.changed-file-line [data-choice="compare"]').wait_for()
    _open = choices[:-1]
    for choice in _open:
        page.locator(f'[data-choice="{choice}"]').click()
    _goes_out(page, _not_signed_in)
    # Act
    page.locator(f'[data-choice="{choices[-1]}"]').click()
    said = _said(page)
    # Assert
    words = page.locator(".changed-file-words").filter(visible=True).all_inner_texts()
    failed = [one for one in words if "did not work" in one]
    assert ("signed out" in said, failed, "And more." in shown(page)) == (True, [], True)


@pytest.mark.parametrize("refusal", REFUSALS)
def test_a_save_without_a_sign_in_says_so_at_once(ada, refusal):
    # Arrange
    _goes_out(ada.page, refusal)
    # Act
    write(ada.page, " In the middle of")
    # Assert
    assert _said(ada.page) == SENTENCE


def test_the_sentence_in_japanese(shared):  # noqa: F811
    # Arrange
    page = shared.open("1", "ja-JP")
    _goes_out(page)
    # Act
    write(page, "途中")
    # Assert
    assert (_said(page), page.locator(SIGN_IN).inner_text()) == (
        "サインアウトしています。文章を保存するには、もう一度サインインしてください。",
        "サインイン",
    )


@pytest.mark.parametrize("refusal", REFUSALS)
def test_a_section_not_opened_without_a_sign_in_says_so(ada, refusal):
    # Arrange
    _goes_out(ada.page, refusal)
    # Act
    _choose_methods(ada.page)
    # Assert
    assert _said(ada.page) == SENTENCE


def test_then_the_page_is_in_the_section_of_before_and_can_be_written(ada):
    # Arrange
    _goes_out(ada.page)
    _choose_methods(ada.page)
    _said(ada.page)
    # Act
    can_write = _can_write(ada.page, " And more.")
    # Assert
    chosen = ada.page.locator("#section-tabs select").input_value()
    assert (can_write, chosen) == (True, f"{CONTENTS}/introduction.tex")


def test_a_section_the_server_fails_to_give_locks_nothing_either(ada):
    # Arrange
    ada.page.route("**/api/file?*", lambda route: route.fulfill(status=500, body=""))
    # Act
    _choose_methods(ada.page)
    ada.page.locator(".changed-file-line [role=status]:visible").wait_for()
    said = ada.page.locator(".changed-file-line [role=status]:visible").inner_text()
    # Assert
    assert (said, _can_write(ada.page, " And more.")) == (
        "The other section could not be opened. You are still in this one.",
        True,
    )


def test_another_document_does_not_empty_the_list_of_sections(ada):
    # Arrange
    _goes_out(ada.page)
    # Act: as from the menu, which the phone has under More
    ada.page.locator("#doc-type-select").evaluate(
        """(select) => {
          select.selectedIndex = 1;
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }"""
    )
    _said(ada.page)
    # Assert
    assert (
        ada.page.locator("#doc-type-select").input_value(),
        ada.page.locator("#section-tabs option").count() > 1,
    ) == ("manuscript", True)


def test_a_document_whose_section_is_refused_gives_way_to_the_open_one(ada):
    # Arrange: its list still arrives, its text does not
    folder = ada.shared.paper / "02_supplementary/contents"
    (folder / "methods.tex").write_text("\\section{Methods}\nMore on mice.\n")
    ada.page.route("**/api/file?*", _not_signed_in)
    # Act
    ada.page.locator("#doc-type-select").evaluate(
        """(select) => {
          select.value = "supplementary";
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }"""
    )
    _said(ada.page)
    ada.page.wait_for_timeout(1000)
    # Assert
    assert (
        ada.page.locator("#doc-type-select").input_value(),
        ada.page.locator("#section-tabs select").input_value(),
    ) == ("manuscript", f"{CONTENTS}/introduction.tex")


def _stays(page):
    """The refused save is all that happens."""


def _wants_the_introduction(page):
    page.locator("#section-tabs select").select_option(
        value=f"{CONTENTS}/introduction.tex"
    )
    page.wait_for_timeout(1500)


@pytest.mark.parametrize(
    "then", [_stays, _wants_the_introduction], ids=["saving", "opening"]
)
def test_after_signing_in_the_same_section_is_there_with_the_text(ada, then):
    # Arrange: in the second section, so that it is not the one a page begins with
    page = ada.page
    _choose_methods(page)
    page.wait_for_function(
        "() => document.querySelector('.view-lines').textContent.includes('Mice')"
    )
    _goes_out(page)
    write(page, " In the middle of")
    _said(page)
    then(page)
    # Act
    page.unroute("**/api/**")
    with page.expect_navigation():
        page.locator(SIGN_IN).click()
    page.wait_for_function(
        "() => document.querySelector('.view-lines')?.textContent.includes('middle')"
    )
    wait_saved(page)
    # Assert
    methods = ada.shared.section.with_name("methods.tex")
    assert methods.read_text().rstrip().endswith("In the middle of")


def test_the_sentence_goes_when_a_save_arrives_again(ada):
    # Arrange
    _goes_out(ada.page)
    write(ada.page, " More.")
    _said(ada.page)
    # Act
    ada.page.unroute("**/api/**")
    write(ada.page, " And more.")
    wait_saved(ada.page)
    # Assert
    assert ada.page.locator(LINE).is_hidden()


def test_after_signing_in_the_same_document_is_there(shared):  # noqa: F811
    # Arrange: both documents have a section "methods"
    more = shared.paper / "02_supplementary/contents/methods.tex"
    more.write_text("\\section{Methods}\nMore on mice.\n")
    page = shared.open("1")
    page.locator("#doc-type-select").select_option("supplementary")
    in_supplement = (
        "() => document.querySelector('.view-lines')?.textContent.includes('More')"
    )
    page.wait_for_function(in_supplement)
    _goes_out(page)
    write(page, " Not saved yet.")
    _said(page)
    # Act
    page.unroute("**/api/**")
    with page.expect_navigation():
        page.locator(SIGN_IN).click()
    page.wait_for_function(in_supplement)
    wait_saved(page)
    # Assert
    assert more.read_text().rstrip().endswith("Not saved yet.")


def test_a_section_on_its_way_does_not_name_the_text_of_before(ada):
    # Arrange: Methods is still loading when another document fails to be listed
    page, late = ada.page, []
    page.route("**/api/file?*methods.tex*", late.append)
    page.route("**/api/sections?*", lambda route: route.fulfill(status=500, body=""))
    _choose_methods(page)
    page.wait_for_timeout(500)
    # Act
    page.locator("#doc-type-select").evaluate(
        """(select) => {
          select.selectedIndex = 1;
          select.dispatchEvent(new Event("change", { bubbles: true }));
        }"""
    )
    page.wait_for_timeout(1000)
    for route in late:
        route.continue_()
    page.wait_for_timeout(1000)
    # Assert
    assert page.locator("#section-tabs select").input_value() == (
        f"{CONTENTS}/introduction.tex"
    )


def _keeps_nothing(page):
    """A browser with no room left for a text."""
    page.evaluate(
        "() => { Storage.prototype.setItem = () => { throw Error(\"full\") } }"
    )


def _saves_end_in(page, refusal):
    """Reading goes on; the way back is what is returned."""

    def answer(route):
        if route.request.method == "POST":
            refusal(route)
        else:
            route.continue_()

    page.route("**/api/file?*", answer)
    return lambda: page.unroute("**/api/file?*", answer)


def _no_answer(route):
    route.abort()


@pytest.mark.parametrize(
    "refusal", [_not_signed_in, _no_answer], ids=["signed out", "no answer"]
)
def test_a_text_that_nothing_can_keep_is_not_left(ada, refusal):
    # Arrange
    page = ada.page
    _keeps_nothing(page)
    _saves_end_in(page, refusal)
    write(page, " Only here.")
    # Act
    _choose_methods(page)
    page.get_by_text("copy it before you go on").wait_for()
    # Assert
    assert (
        "Only here." in shown(page),
        page.locator("#section-tabs select").input_value(),
    ) == (True, f"{CONTENTS}/introduction.tex")


def test_a_text_that_was_kept_after_all_lets_the_page_go_on(ada):
    # Arrange
    page = ada.page
    _keeps_nothing(page)
    saves_again = _saves_end_in(page, _no_answer)
    write(page, " Only here.")
    _choose_methods(page)
    page.get_by_text("copy it before you go on").wait_for()
    # Act
    saves_again()
    _choose_methods(page)
    page.wait_for_function(
        "() => document.querySelector('.view-lines').textContent.includes('Mice')"
    )
    # Assert
    assert "Only here." in ada.shared.section.read_text()


def test_no_text_goes_into_a_file_that_was_chosen_only_for_a_moment(shared):  # noqa: F811
    # Arrange: Methods answers late, and Results, chosen meanwhile, is refused
    methods = shared.section.with_name("methods.tex")
    before = methods.read_text()
    shared.section.with_name("results.tex").write_text("\\section{Results}\nNone.\n")
    page = shared.open("1")
    late = []
    page.route("**/api/file?*methods.tex*", late.append)
    page.route("**/api/file?*results.tex*", _not_signed_in)
    _choose_methods(page)
    page.wait_for_timeout(500)
    page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/results.tex")
    page.wait_for_timeout(500)
    page.unroute("**/api/file?*methods.tex*")
    for route in late:
        route.continue_()
    _said(page)
    # Act
    write(page, "Of the introduction.")
    wait_saved(page)
    # Assert
    assert (
        methods.read_text(),
        "Of the" in shared.section.read_text(),
        page.locator("#section-tabs select").input_value(),
    ) == (before, True, f"{CONTENTS}/introduction.tex")
