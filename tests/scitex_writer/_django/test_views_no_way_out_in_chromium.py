"""The browser of these tests reaches this machine's test server and nothing else."""

from __future__ import annotations

import pytest

playwright_api = pytest.importorskip("playwright.sync_api")

from .test_views_two_editors_in_chromium import (  # noqa: E402, F401
    browser,
    make_manuscript,
    writer_server,
)


@pytest.fixture
def address(tmp_path):
    root = tmp_path / "manuscript"
    make_manuscript(root)
    with writer_server(root) as served:
        yield served


def _open(browser, address) -> str:  # noqa: F811
    """What opening ``address`` ended with: "answered", or the browser's error."""
    page = browser.new_context().new_page()
    try:
        page.goto(address, wait_until="commit")
    except playwright_api.Error as error:
        return error.message
    return "answered"


def test_the_test_server_answers(browser, address):  # noqa: F811
    # Arrange
    served = address
    # Act
    result = _open(browser, served)
    # Assert
    assert result == "answered"


def test_a_name_leads_nowhere(browser, address):  # noqa: F811
    # Arrange
    named = address.replace("127.0.0.1", "localhost")
    # Act
    result = _open(browser, named)
    # Assert
    assert "ERR_NAME_NOT_RESOLVED" in result
