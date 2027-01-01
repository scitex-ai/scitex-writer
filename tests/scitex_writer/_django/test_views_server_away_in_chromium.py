"""The server is away for a moment, for example while it starts anew."""

from __future__ import annotations

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import shared  # noqa: E402, F401
from .test_views_two_editors_in_chromium import (  # noqa: E402
    browser,  # noqa: F401
    wait_shown,
)

pytestmark = pytest.mark.timeout(400)

LINE = ".changed-file-line:not(.in-use-line)"


def _no_answer(route):
    route.abort("connectionrefused")


def _nobody_behind(route):
    route.fulfill(status=502, content_type="text/html", body="<h1>Bad gateway</h1>")


def _page_without_a_server(shared, address, way):  # noqa: F811
    """The page itself has come; what it asks for next has no answer."""
    page = shared.open("1")
    page.route(address, way)
    page.reload()
    page.get_by_text("does not answer just now").wait_for()
    return page


@pytest.mark.parametrize("way", [_no_answer, _nobody_behind])
@pytest.mark.parametrize(
    "address", ["**/api/project-info*", "**/api/sections?*", "**/api/file?*"]
)
def test_a_page_opened_while_the_server_was_away_finds_its_text(shared, address, way):  # noqa: F811
    # Arrange
    page = _page_without_a_server(shared, address, way)
    # Act
    page.unroute(address)
    wait_shown(page, "Introduction")
    # Assert
    assert page.locator(".changed-file-line:visible").count() == 0


def test_a_part_of_the_editor_that_did_not_come_is_fetched_again(shared):  # noqa: F811
    # Arrange
    page, missed = shared.open("1"), []

    def once(route):
        if missed:
            return route.continue_()
        missed.append(route.request.url)
        route.abort("connectionrefused")

    page.route("**/assets/index-*.js*", once)
    # Act
    page.reload()
    page.locator(".view-lines").first.wait_for()
    wait_shown(page, "Introduction")
    # Assert
    assert len(missed) == 1
