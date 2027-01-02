"""PDF and text open at the same section when one is exchanged for the other."""

import os
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from pypdf import PdfReader, PdfWriter  # noqa: E402

from . import test_views_phone_in_chromium as phones  # noqa: E402
from .test_views_two_editors_in_chromium import browser  # noqa: E402, F401

pytestmark = pytest.mark.timeout(400)
SWITCH = "#writer-pane-switch [data-mobile-pane={}]"
#: The page in the middle of the pane, from 1.
PAGE_SHOWN = """() => {
  const pane = document.querySelector("#pdf-container").getBoundingClientRect();
  const middle = pane.top + pane.height / 2;
  return [...document.querySelectorAll(".stx-pdf-page")]
    .findIndex((page) => page.getBoundingClientRect().bottom >= middle) + 1;
}"""


def _paper(root):
    """A paper whose PDF has the abstract, the methods and the results on a page each."""
    phones._long_paper(root)
    path = root / "01_manuscript/manuscript.pdf"
    phones._pdf(path)
    pdf = PdfWriter(clone_from=PdfReader(path))
    for page, title in enumerate(("Abstract", "Methods", "Results")):
        pdf.add_outline_item(title, page)
    pdf.write(path)


@pytest.fixture(scope="module")
def writer(tmp_path_factory):
    root = tmp_path_factory.mktemp("same") / "manuscript"
    _paper(root)
    with phones.two.writer_server(root) as address:
        yield SimpleNamespace(root=root, address=address)


@pytest.fixture(params=[(390, 844, True), (1280, 800, False)], ids=["phone", "wide"])
def page(request, browser, writer):  # noqa: F811
    width, height, phone = request.param
    with phones._page(browser, writer, width, height, phone=phone) as opened:
        yield opened


def _picture(page, name):
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        width = page.viewport_size["width"]
        page.screenshot(path=f"{pictures}/{name}-{width}.png")


def test_the_pdf_opens_at_the_section_that_was_edited(page):
    # Arrange
    results = f"{phones.CONTENTS}/results.tex"
    preview_requests = []

    def is_results_preview(request):
        return (
            "/api/preview?" in request.url
            and request.method == "POST"
            and request.post_data_json.get("section_path") == results
        )

    def pause_results_preview(route):
        if is_results_preview(route.request):
            preview_requests.append(route)
        else:
            route.continue_()

    page.route("**/api/preview?*", pause_results_preview)
    with page.expect_request(is_results_preview):
        page.locator("#section-tabs select").select_option(results)
    page.locator(".view-line", has_text="Results").first.wait_for()
    # Act
    page.locator(SWITCH.format("preview")).click()
    page.evaluate("() => new Promise(resolve => setTimeout(resolve, 0))")
    preview_requests[0].continue_()
    page.wait_for_function(f"() => ({PAGE_SHOWN})() === 3")
    third_page = page.locator(".stx-pdf-page").nth(2)
    third_page.locator('[data-stx-pdf-layer="text"] span').first.wait_for()
    _picture(page, "same-section-pdf")
    # Assert
    assert page.evaluate(PAGE_SHOWN) == 3


def test_the_text_opens_at_the_section_that_was_read(page):
    # Arrange
    page.locator(SWITCH.format("preview")).click()
    page.locator(".stx-pdf-page").nth(1).wait_for(state="attached")
    page.locator(".stx-pdf-page").nth(1).evaluate(
        "page => page.scrollIntoView({ block: 'start' })"
    )
    page.wait_for_function(f"() => ({PAGE_SHOWN})() === 2")
    # Act
    page.locator(SWITCH.format("editor")).click()
    page.locator(".view-line", has_text="Methods").first.wait_for()
    _picture(page, "same-section-text")
    # Assert
    assert page.locator("#section-tabs select").input_value().endswith("methods.tex")
