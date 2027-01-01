"""Two people in one section of a server that holds nobody out.

Nobody is told "in use" and nobody waits. What keeps their texts is the version
of the file: who saves second is told, and both texts are still there.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from scitex_writer._utils._in_use import all_below  # noqa: E402

from .test_views_two_editors_in_chromium import (  # noqa: E402
    TEXT,
    browser,  # noqa: F401
    choose,
    into_last_line,
    make_manuscript,
    open_editor,
    shown,
    wait_line,
    wait_saved,
    write,
    writer_server,
)

pytestmark = pytest.mark.timeout(400)


@pytest.fixture
def two_in_one_section(tmp_path, browser):  # noqa: F811
    """A and B have the same section open; B has written and saved."""
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    with writer_server(root) as address:
        a, b = open_editor(browser, address), open_editor(browser, address)
        write(b, "B wrote this.")
        wait_saved(b)
        yield SimpleNamespace(a=a, b=b, section=section, root=root)
        a.context.close()
        b.context.close()


def test_nobody_is_told_that_the_section_is_in_use(two_in_one_section):
    # Arrange
    a = two_in_one_section.a
    # Act
    a.wait_for_timeout(18_000)  # a page asks every 15 seconds
    # Assert
    assert a.locator(".in-use-line:visible").count() == 0


def test_the_second_person_can_write_at_once(two_in_one_section):
    # Arrange
    a = two_in_one_section.a
    # Act
    write(a, "A wrote that.")
    # Assert
    assert "A wrote that." in shown(a)


def test_the_second_person_is_told_and_both_texts_are_kept(two_in_one_section):
    # Arrange
    a = two_in_one_section.a
    # Act
    write(a, "A wrote that.")
    wait_line(a)
    choose(a, "keepCopy")
    a.locator("#section-tabs option", has_text="copy 2").wait_for(state="attached")
    # Assert
    section = two_in_one_section.section
    copy = section.with_name("introduction (2).tex")
    assert (section.read_text(), copy.read_text()) == (
        TEXT + "B wrote this.",
        TEXT + "A wrote that.",
    )


def test_the_server_still_knows_that_somebody_is_editing(two_in_one_section):
    # Arrange
    root = two_in_one_section.root
    # Act
    holds = all_below(root)
    # Assert
    assert len(holds) == 1


def test_a_page_opened_again_at_once_takes_the_first_letters(tmp_path, browser):  # noqa: F811
    # Arrange: a page that goes without a sign, as when a phone closes it
    root = tmp_path / "manuscript"
    make_manuscript(root)
    with writer_server(root) as address:
        gone = open_editor(browser, address)
        write(gone, "Before.")
        wait_saved(gone)
        gone.context.set_offline(True)
        gone.context.close()
        # Act
        again = open_editor(browser, address)
        into_last_line(again)
        again.keyboard.press("End")
        again.keyboard.type(" After.", delay=20)
        again.wait_for_timeout(500)
        text = shown(again)
        again.context.close()
    # Assert
    assert "Before. After." in text
