"""The fields of the title while somebody else edits it: they are closed too.

The fields write into the editor's text. The editor takes nothing while another
person has the section, so words typed into an open field would be lost.
"""

from __future__ import annotations

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import come_back, line, shared, wait_free  # noqa: F401
from .test_views_two_editors_in_chromium import browser  # noqa: F401

TITLE = "00_shared/title.tex"
FIELD = ".front-matter-input"

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.usefixtures("one_at_a_time"),
]


@pytest.fixture
def bob(shared):  # noqa: F811
    """Bob's page on the title, which an agent of Ada's has."""
    page = shared.open("2")
    (shared.paper / TITLE).write_text("\\title{Light and lettuce}\n")
    shared.program("1", hold="go on", hold_on=TITLE, path=None, holder="a" * 32)
    documents = page.locator("#doc-type-select")
    documents.select_option(value="supplementary")
    documents.select_option(value="manuscript")
    page.locator(FIELD).wait_for()
    line(page)
    yield page


def test_the_field_is_closed_while_somebody_else_has_the_title(bob):
    # Arrange
    field = bob.locator(FIELD)
    # Act
    seen = (field.input_value(), field.is_disabled())
    # Assert
    assert seen == ("Light and lettuce", True)


def test_the_field_opens_when_the_title_is_free(bob, shared):  # noqa: F811
    # Arrange
    shared.program("1", hold="end", hold_on=TITLE, path=None, holder="a" * 32)
    # Act
    come_back(bob)
    wait_free(bob)
    # Assert
    assert bob.locator(FIELD).is_enabled()
