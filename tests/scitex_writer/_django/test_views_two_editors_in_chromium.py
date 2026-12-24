"""Two people with one section open, in real browsers on the real server.

The built page, the standalone server as its own process, a disposable
manuscript. Skipped where Playwright or its Chromium is not installed.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
playwright_api = pytest.importorskip("playwright.sync_api")

REPO = Path(__file__).resolve().parents[3]
CONTENTS = "01_manuscript/contents"
TEXT = "\\section{Introduction}\nWe measured sleep in mice.\n"
PATIENCE_MS = 60_000

pytestmark = pytest.mark.timeout(400)


def make_manuscript(root: Path) -> Path:
    """A workspace with one section; returns the section's file."""
    for folder in ("00_shared/bib_files", CONTENTS, "02_supplementary/contents"):
        (root / folder).mkdir(parents=True)
    (root / "03_revision/contents").mkdir(parents=True)
    section = root / CONTENTS / "introduction.tex"
    section.write_text(TEXT)
    return section


#: A host with accounts: who is signed in stands in a cookie.
ACCOUNTS = """
from types import SimpleNamespace
from scitex_sdk.ui import project_scope
from scitex_writer._django.settings import *

SCITEX_APP_MODE = "hub"
SCITEX_PROJECT_PROVIDER = "accounts_host.projects"
SCITEX_PROJECT_STORAGE = "accounts_host.storage"
MIDDLEWARE = [*MIDDLEWARE, "accounts_host.SignedIn"]


class SignedIn:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        account = request.COOKIES.get("account")
        request.user = SimpleNamespace(is_authenticated=bool(account), pk=account)
        return self.get_response(request)


class Projects:
    def list_projects(self, request):
        return [project_scope.ProjectEntry("17", "Shared project")]

    def last_visited(self, request):
        return "17"

    def remember(self, request, project_id):
        pass


class Storage:
    def project_path(self, project_id, request):
        return ROOT

    def can_write(self, project_id, request):
        return True


projects, storage = Projects(), Storage()
"""


@contextmanager
def writer_server(root: Path, settings="scitex_writer._django.settings", path=""):
    """The editor for the manuscript at ``root``, its own process; its address."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": settings,
        "SCITEX_WRITER_WORKING_DIR": str(root),
        "SCITEX_WRITER_COMPILE_OFF": "1",
        "PYTHONPATH": os.pathsep.join(
            [str(REPO / "src"), path, os.environ.get("PYTHONPATH", "")]
        ),
    }
    command = [sys.executable, "-m", "django", "runserver", f"127.0.0.1:{port}"]
    with (root.parent / "server.log").open("wb") as log:
        process = subprocess.Popen(
            [*command, "--noreload", "--insecure"], env=env, stdout=log, stderr=log
        )
    address = f"http://127.0.0.1:{port}/"
    try:
        for _ in range(240):
            try:
                urllib.request.urlopen(address, timeout=30).close()
                break
            except urllib.error.HTTPError:
                break  # it answers: sign in first
            except (urllib.error.URLError, OSError):
                assert process.poll() is None, (root.parent / "server.log").read_text()
                time.sleep(0.25)
        yield address
    finally:
        process.terminate()
        process.wait(30)


@contextmanager
def chromium():
    with playwright_api.sync_playwright() as runtime:
        if not Path(runtime.chromium.executable_path).is_file():
            pytest.skip("Chromium is not installed")
        browser = runtime.chromium.launch(args=["--no-sandbox"])
        try:
            yield browser
        finally:
            browser.close()


def open_editor(browser, address, **options):
    """One person's own browser with the section open."""
    options = {"viewport": {"width": 1440, "height": 900}, "locale": "en-US", **options}
    page = browser.new_context(color_scheme="light", **options).new_page()
    page.set_default_timeout(PATIENCE_MS)
    # Chromium drops what it is loading when the machine's network changes, for
    # example when a container starts there. That says nothing about the page.
    dropped = []
    page.on(
        "requestfailed",
        lambda r: "NETWORK_CHANGED" in (r.failure or "") and dropped.append(r.url),
    )
    page.goto(address)
    while dropped:
        dropped.clear()
        page.reload()
    page.wait_for_function(
        "() => document.querySelector('.view-lines')?.textContent.includes('Introduction')"
    )
    return page


def shown(page) -> str:
    """The text on the screen, line by line."""
    lines = page.evaluate(
        """() => [...document.querySelectorAll('.editor-container .view-line')]
          .sort((a, b) => parseFloat(a.style.top) - parseFloat(b.style.top))
          .map((line) => line.textContent)"""
    )
    return "\n".join(lines).replace("\xa0", " ")


def write(page, text, delay=20):
    """Click into the last line and type; the text must arrive."""
    page.locator(".editor-container .view-line").last.click()
    page.keyboard.press("End")
    page.keyboard.type(text, delay=delay)
    page.wait_for_function(
        "text => document.querySelector('.editor-container .view-lines')"
        ".textContent.replaceAll('\\u00a0', ' ').includes(text)",
        arg=text,
    )


def wait_saved(page):
    page.wait_for_function(
        "() => document.querySelector('#save-status').textContent === 'Saved'"
    )


def wait_line(page, choice="takeTheirs"):
    page.locator(f'.stx-app-file-saving__line [data-choice="{choice}"]').wait_for()


def choose(page, choice):
    page.locator(f'[data-choice="{choice}"]').click()


@pytest.fixture(scope="module")
def browser():
    with chromium() as opened:
        yield opened


@pytest.fixture
def two_editors(tmp_path, browser):
    """A and B have the section open, then B saves, then A types."""
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    with writer_server(root) as address:
        a, b = open_editor(browser, address), open_editor(browser, address)
        write(b, "B wrote this.")
        wait_saved(b)
        write(a, "A wrote that.")
        wait_line(a)
        yield SimpleNamespace(a=a, b=b, section=section, address=address)
        a.context.close()
        b.context.close()


def test_what_b_saved_is_not_overwritten_by_a(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    write(a, " And more.")
    a.wait_for_timeout(2000)
    # Assert
    assert two_editors.section.read_text() == TEXT + "B wrote this."


def test_a_still_sees_the_own_text(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    write(a, " And more.")
    # Assert
    assert "A wrote that. And more." in shown(a)


def test_a_finds_the_own_text_after_a_reload(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    a.reload()
    wait_line(a)
    # Assert
    assert "A wrote that." in shown(a)


def test_a_can_keep_the_own_text_as_a_copy(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    choose(a, "keepCopy")
    a.locator("#section-tabs option", has_text="copy 2").wait_for(state="attached")
    # Assert
    copy = two_editors.section.with_name("introduction (2).tex")
    assert (copy.read_text(), "B wrote this." in shown(a)) == (
        TEXT + "A wrote that.",
        True,
    )


def test_a_can_put_both_together_and_save(two_editors):
    # Arrange
    a = two_editors.a
    choose(a, "compare")
    mine = a.locator(".stx-app-file-saving__compare .modified .view-line")
    mine.last.wait_for()
    # Act
    mine.last.click()
    a.keyboard.press("End")
    a.keyboard.type(" B wrote this.", delay=20)
    choose(a, "saveThis")
    wait_saved(a)
    # Assert
    assert two_editors.section.read_text() == TEXT + "A wrote that. B wrote this."


def test_the_comparison_marks_what_is_different(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    choose(a, "compare")
    a.locator(".stx-app-file-saving__compare .line-insert").first.wait_for(state="attached")
    # Assert
    assert a.locator(".stx-app-file-saving__compare .line-delete").count() > 0


def test_a_phone_shows_both_texts_in_the_comparison(two_editors, browser):
    # Arrange
    phone = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
    page = open_editor(browser, two_editors.address, **phone)
    two_editors.section.write_text(TEXT + "Written by a program.")
    write(page, " On the phone.")
    wait_line(page)
    # Act
    choose(page, "compare")
    page.locator(".stx-app-file-saving__compare .view-zones .view-line").first.wait_for()
    # Assert
    both = page.locator(".stx-app-file-saving__compare").inner_text().replace("\xa0", " ")
    assert "Written by a program." in both and "On the phone." in both


def test_taking_theirs_asks_once_more(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    choose(a, "takeTheirs")
    a.locator('[data-choice="sureYes"]').wait_for()
    # Assert
    assert "A wrote that." in shown(a)


def test_after_taking_theirs_a_writes_on_the_newer_text(two_editors):
    # Arrange
    a = two_editors.a
    choose(a, "takeTheirs")
    choose(a, "sureYes")
    a.wait_for_function(
        "() => document.querySelector('.view-lines').textContent.includes('B')"
    )
    # Act
    write(a, " Then A.")
    wait_saved(a)
    # Assert
    assert two_editors.section.read_text() == TEXT + "B wrote this. Then A."


def test_a_newer_text_is_shown_when_nothing_was_typed(two_editors):
    # Arrange
    b = two_editors.b
    two_editors.section.write_text(TEXT + "Written by a program.")
    b.wait_for_timeout(2100)
    # Act
    b.evaluate("() => window.dispatchEvent(new Event('focus'))")
    wait_line(b, "close")
    # Assert
    assert "Written by a program." in shown(b)


@pytest.fixture
def shared_browser(tmp_path, browser):
    """A shared project, and one browser profile that two people use in turn."""
    project = tmp_path / "project"
    section = make_manuscript(project / ".scitex" / "writer")
    (tmp_path / "accounts_host.py").write_text(
        f"from pathlib import Path\nROOT = Path({str(project)!r})\n{ACCOUNTS}"
    )
    context = browser.new_context(locale="en-US")

    def sign_in(account):
        """Signing in replaces the cookies; the browser's storage stays."""
        context.clear_cookies()
        context.add_cookies([{"name": "account", "value": account, "url": address}])
        page = context.new_page()
        page.set_default_timeout(PATIENCE_MS)
        page.goto(address + "?project=17")
        page.wait_for_function(
            "() => document.querySelector('.view-lines')?.textContent"
            ".includes('Introduction')"
        )
        return page

    with writer_server(project, "accounts_host", str(tmp_path)) as address:
        # The first person types while the network is gone, and leaves.
        page = sign_in("1")
        context.set_offline(True)
        write(page, "Private words of the first person.")
        page.wait_for_function(
            "() => document.querySelector('#save-status').textContent === 'Save failed'"
        )
        page.close()
        context.set_offline(False)
        yield SimpleNamespace(sign_in=sign_in, section=section)
        context.close()


def test_the_next_person_on_a_shared_browser_does_not_see_the_text(shared_browser):
    # Arrange
    second = shared_browser.sign_in("2")
    # Act
    second.wait_for_timeout(2000)
    # Assert
    assert "Private words" not in shown(second)


def test_the_text_is_not_saved_in_the_next_persons_name(shared_browser):
    # Arrange
    second = shared_browser.sign_in("2")
    # Act
    write(second, "Words of the second.")
    wait_saved(second)
    # Assert
    assert shared_browser.section.read_text() == TEXT + "Words of the second."


def test_the_first_person_finds_the_own_text_again(shared_browser):
    # Arrange
    shared_browser.sign_in("2").close()
    # Act
    first = shared_browser.sign_in("1")
    wait_saved(first)
    # Assert
    assert "Private words of the first person." in shown(first)


def test_a_single_author_on_a_slow_line_is_never_refused(tmp_path, browser):
    # Arrange
    section = make_manuscript(tmp_path / "manuscript")
    sentence = "The mice slept for seven hours and we counted every minute. " * 3
    with writer_server(tmp_path / "manuscript") as address:
        page = open_editor(browser, address)
        network = page.context.new_cdp_session(page)
        slow = {"offline": False, "latency": 1500}
        slow |= {"downloadThroughput": -1, "uploadThroughput": -1}
        network.send("Network.emulateNetworkConditions", slow)
        # Act
        for number, word in enumerate(sentence.split(" ")):
            page.keyboard.type(word + " ") if number else write(page, word + " ")
            page.wait_for_timeout(1000 if number % 5 == 4 else 60)
        page.wait_for_timeout(1000)
        wait_saved(page)
        # Not the line that names what a server lacks for the PDF.
        line = page.locator(".stx-app-file-saving__line:not(.missing-part-line)")
        refused = line.is_visible()
        page.context.close()
    # Assert
    assert (section.read_text(), refused) == (TEXT + sentence + " ", False)


def test_text_a_browser_kept_before_the_update_is_found(tmp_path, browser):
    # Arrange
    root = tmp_path / "manuscript"
    make_manuscript(root)
    with writer_server(root) as address:
        page = open_editor(browser, address)
        # As every version since 2.58.0 names it: person, project, file, page.
        page.evaluate(
            """([path, text]) => {
              const { person, projectId, projectDir } =
                document.querySelector('.writer-app').dataset;
              const owner = JSON.stringify([person, projectId || projectDir, path]);
              localStorage.setItem(`writer-unsaved:${owner}:earlier-page`,
                JSON.stringify({ text, sent: [], at: Date.now() }));
            }""",
            [f"{CONTENTS}/introduction.tex", TEXT + "Kept before the update."],
        )
        # Act
        page.reload()
        page.locator(".editor-container .view-line").first.wait_for()
        page.wait_for_function(
            "() => document.querySelector('.editor-container .view-lines')"
            ".textContent.includes('Kept')"
        )
        text = shown(page)
        page.context.close()
    # Assert
    assert "Kept before the update." in text
