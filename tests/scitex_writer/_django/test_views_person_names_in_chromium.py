"""The key of the site changes while words lie unsaved in the browser: they are found again.

A real browser on the real server; the host has accounts, and names its people.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_two_editors_in_chromium import (  # noqa: E402
    ACCOUNTS,
    BESIDE,
    KEPT_TEXTS,
    PATIENCE_MS,
    arrive,
    browser,  # noqa: F401
    chromium,  # noqa: F401
    make_manuscript,
    wait_saved,
    wait_shown,
    write,
    writer_server,
)

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.usefixtures("one_at_a_time"),
]

#: The host reads what it is like just now with each request.
HOST = """
import json
import time
from django.conf import settings

MIDDLEWARE = ["accounts_host.KeyOfNow", *MIDDLEWARE]


def now():
    return json.loads((ROOT.parent / "host.json").read_text())


class KeyOfNow:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        settings.SECRET_KEY = now()["key"]
        settings.SCITEX_WRITER_PERSON_NAMES = now()["names"] and "accounts_host.names"
        return self.get_response(request)


def names(request):
    host = now()
    if host["fails"]:
        raise RuntimeError("no answer")
    time.sleep(host["waits"])
    return host["names"].get(request.user.pk, [])
"""

WORDS = "Words nobody saved."
WORD = {"1": "a-random-word-of-the-first", "2": "a-random-word-of-the-second"}


@pytest.fixture
def site(tmp_path, browser):  # noqa: F811
    """The first person's words lie in the browser, under the name made from the old key."""
    project = tmp_path / "project"
    section = make_manuscript(project / ".scitex" / "writer")
    (tmp_path / "accounts_host.py").write_text(
        f"from pathlib import Path\nROOT = Path({str(project)!r})\n{ACCOUNTS}\n{HOST}"
    )
    context = browser.new_context(locale="en-US")

    def host(key="the old key of this site", names=None, fails=False, waits=0):
        """Without names it is a site without the setting."""
        said = {"key": key, "names": names, "fails": fails, "waits": waits}
        (tmp_path / "host.json").write_text(json.dumps(said))

    def sign_in(account):
        context.clear_cookies()
        context.add_cookies([{"name": "account", "value": account, "url": address}])
        page = context.new_page()
        page.set_default_timeout(PATIENCE_MS)
        arrive(page, address + "?project=17")
        return page

    host()
    with writer_server(project, "accounts_host", str(tmp_path)) as address:
        page = sign_in("1")
        old_name = page.locator(".writer-app").get_attribute("data-person")
        context.set_offline(True)
        write(page, WORDS)
        page.wait_for_function(
            "() => document.querySelector('#save-status').textContent === 'Save failed'"
        )
        page.close()
        context.set_offline(False)
        assert WORDS not in section.read_text(), "saved: then nothing is kept"

        def change_the_key(first=(WORD["1"],), **more):
            """The host knows the names of before, and gives them."""
            names = {"1": [*first, old_name], "2": [WORD["2"]]}
            host("quite another key", names, **more)

        yield SimpleNamespace(
            sign_in=sign_in, section=section, change_the_key=change_the_key
        )
        context.close()


def test_after_the_key_changed_the_unsaved_words_are_asked_about(site):
    # Arrange
    site.change_the_key()
    # Act
    page = site.sign_in("1")
    page.locator(BESIDE).wait_for()
    # Assert
    assert WORDS not in site.section.read_text()


def test_after_the_key_changed_the_unsaved_words_can_be_saved(site):
    # Arrange
    site.change_the_key()
    page = site.sign_in("1")
    page.locator(BESIDE).click()
    # Act
    page.locator('.compare-texts [data-choice="saveThis"]').click()
    wait_shown(page, WORDS)
    page.wait_for_timeout(2500)
    # Assert
    assert WORDS in site.section.read_text()


def test_words_under_a_word_that_is_not_the_first_any_more_are_asked_about(site):
    # Arrange: the first visit brings them under the name of that word
    site.change_the_key()
    site.sign_in("1").close()
    site.change_the_key(first=["a-newer-word-of-the-first", WORD["1"]])
    # Act
    page = site.sign_in("1")
    page.locator(BESIDE).wait_for()
    # Assert
    assert any(WORDS in text for text in page.evaluate(KEPT_TEXTS))


@pytest.mark.parametrize("trouble", [{"fails": True}, {"waits": 5}], ids=["fails", "waits"])
def test_the_page_says_that_nothing_can_be_kept_just_now(site, trouble):
    # Arrange
    site.change_the_key(**trouble)
    # Act
    page = site.sign_in("1")
    page.wait_for_timeout(2000)
    # Assert
    said = page.locator(".changed-file-line:visible").all_inner_texts()
    assert "cannot be kept" in " ".join(said)


def test_another_person_at_the_same_browser_sees_nothing_of_them(site):
    # Arrange
    site.change_the_key()
    # Act
    page = site.sign_in("2")
    page.wait_for_timeout(3000)
    # Assert
    kept = [text for text in page.evaluate(KEPT_TEXTS) if WORDS in text]
    assert (page.locator(".changed-file-line:visible").count(), len(kept)) == (0, 1)


@pytest.mark.parametrize("trouble", [{"fails": True}, {"waits": 5}], ids=["fails", "waits"])
def test_a_host_without_an_answer_does_not_stop_the_work(site, trouble):
    # Arrange
    site.change_the_key(**trouble)
    page = site.sign_in("1")
    # Act
    write(page, " Newer.")
    wait_saved(page)
    # Assert
    assert "Newer." in site.section.read_text()


def test_words_are_found_after_a_visit_without_an_answer_of_the_host(site):
    # Arrange
    site.change_the_key(fails=True)
    site.sign_in("1").close()
    site.change_the_key()
    # Act
    page = site.sign_in("1")
    page.locator(BESIDE).wait_for()
    # Assert
    assert any(WORDS in text for text in page.evaluate(KEPT_TEXTS))
