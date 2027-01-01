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
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
playwright_api = pytest.importorskip("playwright.sync_api")

REPO = Path(__file__).resolve().parents[3]
CONTENTS = "01_manuscript/contents"
TEXT = "\\section{Introduction}\nWe measured sleep in mice.\n"
PATIENCE_MS = 60_000

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.usefixtures("one_at_a_time"),
]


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


def free_port():
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def _answers(process, address, log) -> bool:
    """Whether the server answers within a minute; False at once when it lost its port."""
    for _ in range(240):
        try:
            urllib.request.urlopen(address, timeout=30).close()
            return True
        except urllib.error.HTTPError:
            return True  # it answers: sign in first
        except (urllib.error.URLError, OSError):
            words = log.read_text(errors="replace")
            if process.poll() is not None or "Listen failure" in words:
                return False
            time.sleep(0.25)
    return False


def _end(process):
    process.terminate()
    try:
        process.wait(10)
    except subprocess.TimeoutExpired:
        # daphne ends its event loop when the first broken-off request has
        # ended. A thread with another one then waits for ever.
        process.kill()
        process.wait(10)


@contextmanager
def writer_server(
    root: Path, settings="scitex_writer._django.settings", path="", compiling=False, *, port=None
):
    """The editor for the manuscript at ``root``, its own process; its address."""
    # Another program can take a free port before the server has it: then the next one.
    ports = [port] if port is not None else [free_port() for _ in range(3)]
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": settings,
        "SCITEX_WRITER_WORKING_DIR": str(root),
        "SCITEX_WRITER_COMPILE_OFF": "" if compiling else "1",
        "PYTHONPATH": os.pathsep.join(
            [str(REPO / "src"), path, os.environ.get("PYTHONPATH", "")]
        ),
    }
    log = root.parent / "server.log"
    for port in ports:
        command = [sys.executable, "-m", "django", "runserver", f"127.0.0.1:{port}"]
        with log.open("wb") as said:
            process = subprocess.Popen(
                [*command, "--noreload", "--insecure"], env=env, stdout=said, stderr=said
            )
        address = f"http://127.0.0.1:{port}/"
        try:
            if _answers(process, address, log):
                yield address
                return
        finally:
            _end(process)
    raise AssertionError(f"The server did not start: {log.read_text(errors='replace')}")


@contextmanager
def chromium():
    with playwright_api.sync_playwright() as runtime:
        if not Path(runtime.chromium.executable_path).is_file():
            pytest.skip("Chromium is not installed")
        # No name leads anywhere: a test page never asks a real site.
        here = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"
        browser = runtime.chromium.launch(args=["--no-sandbox", here])
        try:
            yield browser
        finally:
            browser.close()


def arrive(page, address, text="Introduction"):
    """Open ``address`` until ``text`` is there.

    Chromium drops requests, also to this machine, while another program here
    adds or removes a network interface (``ERR_NETWORK_CHANGED``).
    """
    for patience in (10_000, 10_000, PATIENCE_MS):
        page.goto(address)
        try:
            page.wait_for_function(
                "text => document.querySelector('.editor-container .view-lines')"
                "?.textContent.replaceAll('\\u00a0', ' ').includes(text)",
                arg=text,
                timeout=patience,
            )
            return
        except playwright_api.TimeoutError:
            if patience == PATIENCE_MS:
                raise


def open_editor(browser, address, **options):
    """One person's own browser with the section open."""
    options = {"viewport": {"width": 1440, "height": 900}, "locale": "en-US", **options}
    page = browser.new_context(color_scheme="light", **options).new_page()
    page.set_default_timeout(PATIENCE_MS)
    arrive(page, address)
    return page


def shown(page) -> str:
    """The text on the screen, line by line, however wide the screen and its font.

    Monaco draws a line that is too long in several rows. Only a row at the
    place where a line of the text begins is a new line here.
    """
    text = page.evaluate(
        """() => {
          const editor = window.monaco?.editor.getEditors()
            .find((one) => one.getDomNode()?.closest('.editor-container'));
          const begins = new Set();
          for (let n = 1; n <= (editor?.getModel()?.getLineCount() ?? 0); n++)
            begins.add(editor.getTopForLineNumber(n));
          return [...document.querySelectorAll('.editor-container .view-line')]
            .map((row) => [parseFloat(row.style.top), row.textContent])
            .sort(([a], [b]) => a - b)
            .map(([top, text], n) =>
              (n && (!begins.size || begins.has(top)) ? '\\n' : '') + text)
            .join('');
        }"""
    )
    return text.replace("\xa0", " ")


def wait_shown(page, text):
    page.wait_for_function(
        "text => document.querySelector('.editor-container .view-lines')"
        "?.textContent.replaceAll('\\u00a0', ' ').includes(text)",
        arg=text,
    )


def wait_file(page, file, text):
    """Until ``text`` is in ``file``; what is there in the end, for the test to judge."""
    for _ in range(100):
        if file.exists() and text(file.read_text()):
            break
        page.wait_for_timeout(200)
    return file.read_text() if file.exists() else None


def into_last_line(page):
    """Click where the last line is drawn."""
    # Not on the line itself: Monaco draws its lines anew at any moment, and keeps
    # its own text field over the line of the cursor.
    place = page.wait_for_function(
        """() => {
          const line = [...document.querySelectorAll('.editor-container .view-line')].at(-1);
          const { x, y, width, height } = line?.getBoundingClientRect() ?? {};
          const seen = Math.min(width, window.innerWidth - x);
          return seen > 0 && height > 0 ? [x + seen / 2, y + height / 2] : null;
        }"""
    )
    page.mouse.click(*place.json_value())


def write(page, text, delay=20):
    """Click into the last line and type; the text must arrive."""
    into_last_line(page)
    page.keyboard.press("End")
    page.keyboard.type(text, delay=delay)
    wait_shown(page, text)


def wait_saved(page):
    page.wait_for_function(
        "() => document.querySelector('#save-status').textContent === 'Saved'"
    )


def wait_line(page, choice="takeTheirs"):
    page.locator(f'.changed-file-line [data-choice="{choice}"]').wait_for()


def choose(page, choice):
    page.locator(f'[data-choice="{choice}"]').click()


def take_over(page):
    """B is still there and has the section: A decides to go on."""
    choose(page, "takeOver")
    choose(page, "sureYes")
    page.locator(".in-use-line").wait_for(state="hidden")


@pytest.fixture(scope="module")
def browser():
    with chromium() as opened:
        yield opened


@pytest.fixture
def two_editors(tmp_path, browser):
    """A and B have the section open, B saves, A types and takes over."""
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    section.with_name("methods.tex").write_text("Mice slept.\n")
    with writer_server(root) as address:
        a, b = open_editor(browser, address), open_editor(browser, address)
        write(b, "B wrote this.")
        wait_saved(b)
        write(a, "A wrote that.")
        wait_line(a)
        take_over(a)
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


def _wait_asked(page):
    """The text of now is on the screen, and the question about the own words beside it."""
    page.locator('.kept-words-line [data-choice="compare"]').wait_for()
    wait_shown(page, "B wrote this.")


def test_a_finds_the_own_text_after_a_reload(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    a.reload()
    _wait_asked(a)
    choose(a, "keepCopy")
    a.locator("#section-tabs option", has_text="copy 2").wait_for(state="attached")
    # Assert
    copy = two_editors.section.with_name("introduction (2).tex")
    assert copy.read_text() == TEXT + "A wrote that."


def _load(page):
    page.reload()


def _go_away_and_back(page):
    """The list of sections may be folded away."""
    for name, words in (("methods", "Mice slept."), ("introduction", "B wrote this.")):
        section = page.locator(f".writer-section-item[data-path$='{name}.tex']")
        section.evaluate("item => item.click()")
        wait_shown(page, words)


@pytest.mark.parametrize("again", [_load, _go_away_and_back])
@pytest.mark.parametrize("once", [_load, _go_away_and_back])
def test_a_page_that_comes_back_twice_still_asks(two_editors, once, again):
    # Arrange
    a = two_editors.a
    once(a)
    _wait_asked(a)
    # Act
    again(a)
    _wait_asked(a)
    a.wait_for_timeout(2000)
    # Assert: B's file is as it was, and the words of A are still in this browser
    kept = a.evaluate("() => Object.values(localStorage).join().split('A wrote that.').length > 1")
    assert (two_editors.section.read_text(), kept) == (TEXT + "B wrote this.", True)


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
    mine = a.locator(".compare-texts .modified .view-line")
    mine.last.wait_for()
    # Act
    mine.last.click()
    a.keyboard.press("End")
    a.keyboard.type(" Both agree.", delay=20)
    choose(a, "saveThis")
    wait_saved(a)
    # Assert: the own side has their words too
    said = "B wrote this. A wrote that. Both agree."
    assert two_editors.section.read_text() == TEXT + said


def test_both_texts_are_kept_when_a_only_agrees(two_editors):
    # Arrange
    a = two_editors.a
    choose(a, "compare")
    a.locator(".compare-texts .modified .view-line").last.wait_for()
    # Act
    a.keyboard.press("Enter")
    a.locator(".compare-texts").wait_for(state="detached")
    wait_shown(a, "B wrote this.")
    # Assert
    copy = two_editors.section.with_name("introduction (2).tex")
    assert (two_editors.section.read_text(), copy.read_text()) == (
        TEXT + "B wrote this.",
        TEXT + "A wrote that.",
    )


def test_the_own_side_is_never_the_choice_that_is_offered_first(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    choose(a, "compare")
    a.locator(".compare-texts .modified .view-line").last.wait_for()
    buttons = ".compare-texts-actions button"
    order = a.locator(buttons).evaluate_all("(all) => all.map((b) => b.dataset.choice)")
    lit = a.locator(".compare-texts-actions .btn-primary").evaluate_all(
        "(all) => all.map((b) => b.dataset.choice)"
    )
    ready = a.evaluate("document.activeElement.dataset.choice")
    # Assert
    assert (order, lit, ready) == (["keepBoth", "saveThis", "back"], ["keepBoth"], "keepBoth")


#: What a site around the page says about the same button, in its own style.
SITE_RULES = """
.btn-primary { background-color: #3b82f6; color: white; border: 1px solid #3b82f6; }
[data-theme="dark"] .btn-primary { background-color: #238636; border-color: #238636; }
.btn-primary:focus { background-color: #60a5fa; color: white; }
"""


@pytest.mark.parametrize("site", ["", SITE_RULES], ids=["alone", "in a site"])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_choice_that_keeps_both_looks_different(two_editors, theme, site):
    # Arrange: the style of a site comes before the one of the page
    a = two_editors.a
    a.evaluate(
        """([theme, rules]) => {
          document.head.prepend(Object.assign(document.createElement('style'), {textContent: rules}));
          const themed = document.querySelectorAll('html, [data-theme]');
          themed.forEach((one) => (one.dataset.theme = theme));
        }""",
        [theme, site],
    )
    # Act
    choose(a, "compare")
    a.locator(".compare-texts .modified .view-line").last.wait_for()
    a.wait_for_timeout(500)  # the colour of a button changes slowly
    faces = a.locator(".compare-texts-actions button").evaluate_all(
        "(all) => all.map((one) => getComputedStyle(one).backgroundColor)"
    )
    # Assert: the other two look the same
    assert (faces[0] != faces[1], faces[1] == faces[2]) == (True, True), faces


def test_the_choice_that_is_ready_keeps_its_colour_in_a_site(two_editors):
    # Arrange: the site has a paler colour for the button with the focus
    a = two_editors.a
    a.evaluate(
        "rules => document.head.prepend(Object.assign("
        "document.createElement('style'), {textContent: rules}))",
        SITE_RULES,
    )
    face = "(one) => getComputedStyle(one).backgroundColor"
    without = a.locator('.changed-file-line [data-choice="keepCopy"]').evaluate(face)
    # Act
    choose(a, "compare")
    ready = a.locator('.compare-texts [data-choice="keepBoth"]:focus')
    ready.wait_for()
    a.wait_for_timeout(500)
    # Assert
    assert ready.evaluate(face) == without


@pytest.mark.parametrize("size", [(1440, 900), (390, 844)], ids=["laptop", "phone"])
def test_the_comparison_opens_at_the_first_difference(tmp_path, browser, size):
    # Arrange: a long section, and only its end is different
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    long = TEXT + "".join(f"Sentence number {n}.\n\n" for n in range(150))
    section.write_text(long)
    with writer_server(root) as address:
        page = open_editor(browser, address, viewport=dict(zip(("width", "height"), size)))
        section.write_text(long + "Theirs.")
        into_last_line(page)
        page.keyboard.press("Control+End")
        page.keyboard.type("Mine.", delay=20)
        wait_line(page)
        # Act
        choose(page, "compare")
        page.locator(".compare-texts .view-line").first.wait_for()
        page.wait_for_timeout(1500)
        seen = page.locator(".compare-texts .modified .view-line").evaluate_all(
            """(lines) => {
              const frame = document.querySelector('.compare-texts-editor').getBoundingClientRect();
              return lines.filter((line) => {
                const { top, bottom } = line.getBoundingClientRect();
                return top >= frame.top && bottom <= frame.bottom;
              }).map((line) => line.textContent);
            }"""
        )
        page.context.close()
    # Assert
    assert "Mine." in "".join(seen), seen[:3]


def test_the_comparison_says_when_each_text_was_written(two_editors):
    # Arrange: theirs is from another day
    a = two_editors.a
    yesterday = time.time() - 24 * 60 * 60
    os.utime(two_editors.section, (yesterday, yesterday))
    # Act
    choose(a, "compare")
    times = a.locator(".compare-texts-names time")
    times.last.wait_for()
    said = [
        datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()
        for at in times.evaluate_all("(all) => all.map((one) => one.dateTime)")
    ]
    # Assert
    assert [abs(said[0] - yesterday) < 2, abs(said[1] - time.time()) < 120] == [True, True]


def test_the_comparison_marks_what_is_different(two_editors):
    # Arrange
    a = two_editors.a
    # Act
    choose(a, "compare")
    a.locator(".compare-texts .line-insert").first.wait_for(state="attached")
    # Assert
    assert a.locator(".compare-texts .line-delete").count() > 0


def test_a_phone_shows_both_texts_in_the_comparison(two_editors, browser):
    # Arrange
    phone = {"viewport": {"width": 390, "height": 844}, "has_touch": True}
    page = open_editor(browser, two_editors.address, **phone)
    take_over(page)
    two_editors.section.write_text(TEXT + "Written by a program.")
    write(page, " On the phone.")
    wait_line(page)
    # Act
    choose(page, "compare")
    page.locator(".compare-texts .view-zones .view-line").first.wait_for()
    # Assert
    # A narrow screen breaks the lines anywhere between two words.
    both = " ".join(page.locator(".compare-texts").inner_text().split())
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
        arrive(page, address + "?project=17")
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
        refused = page.locator(".changed-file-line:visible").count() > 0
        page.context.close()
    # Assert
    assert (section.read_text(), refused) == (TEXT + sentence + " ", False)


BLOCKS = """() => {
  window.blocks = [0];
  new PerformanceObserver((list) => {
    for (const one of list.getEntries()) window.blocks.push(one.duration);
  }).observe({ type: 'longtask' });
}"""


def _long_text(share, count=5000):
    """5000 words in paragraphs; of 100 words `share` are somebody else's."""
    words = [f"word{(n * 7919) % 907}" for n in range(count)]
    words = [
        f"other{n}" if (n * 31) % 100 < share else word for n, word in enumerate(words)
    ]
    return "\n\n".join(" ".join(words[n : n + 120]) for n in range(0, count, 120))


def _no_save(route):
    route.abort() if route.request.method == "POST" else route.continue_()


@pytest.fixture
def long_text_with_kept_words(tmp_path, browser):
    """5000 words; own words never reached the server, and others changed 30 of 100."""
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    section.write_text("Introduction\n\n" + _long_text(0))
    with writer_server(root) as address:
        page = open_editor(browser, address)
        page.route("**/api/file*", _no_save)
        page.locator(".editor-container .view-line").first.click(force=True)
        page.keyboard.press("End")
        page.keyboard.type(" Mine.")
        page.wait_for_timeout(1500)
        assert "Mine." not in section.read_text(), "saved: then nothing is kept"
        section.write_text("Introduction\n\n" + _long_text(30))
        page.unroute("**/api/file*")
        page.reload()
        page.locator('.kept-words-line [data-choice="compare"]').wait_for()
        yield page
        page.context.close()


def test_a_long_text_does_not_freeze_beside_the_question(long_text_with_kept_words):
    # Arrange
    page = long_text_with_kept_words
    page.evaluate(BLOCKS)
    page.locator(".editor-container .view-line").first.click(force=True)
    page.keyboard.press("End")
    # Act
    page.keyboard.type(" One more sentence of a person who types.", delay=60)
    page.wait_for_timeout(2500)
    # Assert
    assert page.evaluate("() => Math.max(...window.blocks)") < 200


PASTE = """text => {
  const clipboardData = new DataTransfer();
  clipboardData.setData('text/plain', text);
  document.activeElement.dispatchEvent(
    new ClipboardEvent('paste', { clipboardData, bubbles: true, cancelable: true }));
}"""


def _paste(page, text):
    page.evaluate(PASTE, text)


@pytest.mark.parametrize("words", [1500, 5000])
def test_many_words_at_once_do_not_freeze_the_page(tmp_path, browser, words):
    # Arrange
    root = tmp_path / "manuscript"
    make_manuscript(root)
    with writer_server(root) as address:
        page = open_editor(browser, address)
        into_last_line(page)
        page.keyboard.press("Control+End")
        page.evaluate(BLOCKS)
        # Act
        _paste(page, " " + " ".join(f"w{n}" for n in range(words)) + " END")
        wait_shown(page, "END")
        page.wait_for_timeout(2500)
        longest = page.evaluate("() => Math.max(...window.blocks)")
        page.context.close()
    # Assert
    assert longest < 200


def _letters_at_once(folder, browser, text=""):
    """How long the page stands still for 300 words of a program that types for
    somebody: the editor takes each letter by itself."""
    words = " " + " ".join(f"w{n}" for n in range(300)) + " END"
    make_manuscript(folder).write_text(f"Introduction\n\n{text}")
    with writer_server(folder) as address:
        page = open_editor(browser, address)
        page.wait_for_timeout(1000)
        page.locator(".editor-container .view-line").first.click(force=True)
        page.keyboard.press("End")
        page.evaluate(BLOCKS)
        page.keyboard.insert_text(words)
        wait_shown(page, "END")
        page.wait_for_timeout(2500)
        longest = page.evaluate("() => Math.max(...window.blocks)")
        page.context.close()
    return longest


def test_a_letter_costs_no_more_in_a_long_section(tmp_path, browser):
    """Against a short section in the same run, so a slow or busy machine does not count.

    Measured on 1 January 2027: 1.26 to 1.44 times as long in 16 runs, at a load of
    7 to 53. While every letter had the whole text counted: 3.31 to 3.64 times in 8.
    """
    # Arrange
    short = [_letters_at_once(tmp_path / f"short{n}", browser) for n in range(2)]
    # Act
    long = _letters_at_once(tmp_path / "long", browser, _long_text(0, 20_000))
    # Assert
    assert long / (sum(short) / 2) < 2.2



BESIDE = '.kept-words-line [data-choice="compare"]'
KEPT_TEXTS = """() => Object.entries(localStorage)
  .filter(([key]) => key.startsWith('writer-unsaved')).map(([, kept]) => JSON.parse(kept).text)"""


def _go_on_here(page):
    """The page from before the load may still have the section: then this one takes it over."""
    page.wait_for_timeout(700)
    if page.locator('.in-use-line [data-choice="takeOver"]').is_visible():
        take_over(page)


@pytest.fixture
def asked_about(tmp_path, browser):
    """Own work never reached the server, another program changed the file, and the page is loaded."""
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    begun = "Introduction here.\nMice slept and dreamt.\nThe end.\n"
    section.write_text(begun)
    pages = []

    def play(work):
        page = open_editor(browser, address)
        pages.append(page)
        page.route("**/api/file*", _no_save)
        page.locator(".editor-container .view-line").nth(1).click(force=True)
        page.keyboard.press("End")
        work(page)
        page.wait_for_timeout(1500)
        assert section.read_text() == begun, "saved: then nothing is kept"
        section.write_text(begun.replace("The end", "New. The end"))
        page.unroute("**/api/file*")
        page.reload()
        page.locator(BESIDE).wait_for()
        _go_on_here(page)
        return page, section

    with writer_server(root) as address:
        yield play
        for page in pages:
            page.context.close()


def _delete_and_dreamt(page):
    for _ in " and dreamt.":
        page.keyboard.press("Backspace")


def _type_in_the_comparison(page, words):
    page.locator(BESIDE).click()
    line = page.locator(".compare-texts .modified .view-line", has_text="Mice")
    line.click()
    page.keyboard.press("End")
    page.keyboard.type(words)


def _everywhere(page, section):
    files = [path.read_text() for path in section.parent.glob("introduction*.tex")]
    return "\n".join([*files, *page.evaluate(KEPT_TEXTS)])


def _load_and_wait(page):
    page.reload()
    page.locator(BESIDE).wait_for()


def _answer(choice):
    def leave(page):
        choose(page.locator(".compare-texts"), choice)
        page.wait_for_timeout(2500)

    return leave


@pytest.mark.parametrize(
    "leave",
    [
        pytest.param(_answer("keepBoth"), id="keepBoth"),
        pytest.param(_answer("back"), id="back"),
        pytest.param(_answer("saveThis"), id="saveThis"),
        pytest.param(_load_and_wait, id="load"),
    ],
)
def test_words_typed_in_the_comparison_of_kept_words_stay(asked_about, leave):
    # Arrange
    page, section = asked_about(lambda page: page.keyboard.type(" Kept."))
    _type_in_the_comparison(page, " Inside.")
    # Act
    leave(page)
    # Assert
    assert "dreamt. Kept. Inside." in _everywhere(page, section)


def test_after_going_back_the_comparison_has_the_typed_words_again(asked_about):
    # Arrange
    page, _ = asked_about(lambda page: page.keyboard.type(" Kept."))
    _type_in_the_comparison(page, " Inside.")
    choose(page.locator(".compare-texts"), "back")
    # Act
    page.locator(BESIDE).click()
    page.locator(".compare-texts .modified .view-line", has_text="Mice").wait_for()
    # Assert
    line = page.locator(".compare-texts .modified .view-line", has_text="Mice")
    assert "dreamt. Kept. Inside." in line.inner_text().replace("\xa0", " ")


def test_a_deletion_that_was_not_saved_is_asked_about_and_can_be_saved(asked_about):
    # Arrange
    page, section = asked_about(_delete_and_dreamt)
    page.locator(BESIDE).click()
    page.locator(".compare-texts .modified .view-line", has_text="Mice").wait_for()
    # Act
    choose(page.locator(".compare-texts"), "saveThis")
    saved = wait_file(page, section, lambda text: "dreamt" not in text)
    # Assert
    assert saved == "Introduction here.\nMice slept\nNew. The end.\n", (
        page.locator("#save-status").text_content(),
        shown(page),
        page.evaluate(KEPT_TEXTS),
        page.locator(".changed-file-line:visible").all_inner_texts(),
    )


#: As a copy of an earlier build, which does not say what it began from.
FORGET_THE_BEGINNING = """() => {
  for (const [key, kept] of Object.entries(localStorage)) {
    if (!key.startsWith('writer-unsaved')) continue;
    const { began, ...rest } = JSON.parse(kept);
    localStorage.setItem(key, JSON.stringify({ ...rest, ask: true }));
  }
}"""


SHORTER = '.kept-words-line [data-choice="keepCopy"]:visible'


def test_kept_words_that_arrived_are_not_said_to_be_missing_without_a_beginning(asked_about):
    # Arrange: they are in the file by now, and somebody wrote behind them
    page, section = asked_about(lambda page: page.keyboard.type(" Kept."))
    page.evaluate(FORGET_THE_BEGINNING)
    section.write_text("Introduction here.\nMice slept and dreamt. Kept. Bobs.\nThe end.\n")
    # Act
    page.reload()
    wait_shown(page, "Bobs.")
    page.wait_for_timeout(3000)
    # Assert
    assert not page.locator(BESIDE + ":visible").count()


@pytest.fixture
def deleted_without_a_beginning(asked_about):
    """The person took words out, and nothing says that they did."""
    page, section = asked_about(_delete_and_dreamt)
    page.evaluate(FORGET_THE_BEGINNING)
    page.reload()
    wait_shown(page, "New. The end.")
    return page, section


def test_a_deletion_without_a_beginning_is_not_dropped_in_silence(deleted_without_a_beginning):
    # Arrange
    page, _ = deleted_without_a_beginning
    # Act
    page.wait_for_timeout(3000)
    # Assert
    assert (page.locator(SHORTER).count(), len(page.evaluate(KEPT_TEXTS))) == (1, 1)


def test_a_deletion_without_a_beginning_can_be_kept_as_a_copy(deleted_without_a_beginning):
    # Arrange
    page, section = deleted_without_a_beginning
    page.locator(SHORTER).wait_for()
    # Act
    page.locator(SHORTER).click()
    page.wait_for_timeout(2500)
    # Assert
    copies = [path.read_text() for path in section.parent.glob("introduction (*.tex")]
    assert copies == ["Introduction here.\nMice slept\nThe end.\n"]


def test_after_the_missing_words_the_deletion_is_told_too(asked_about):
    # Arrange: words were taken out and others written, and nothing says so
    def work(page):
        _delete_and_dreamt(page)
        page.keyboard.press("Control+Home")
        page.keyboard.type("Kept. ")

    page, _ = asked_about(work)
    page.evaluate(FORGET_THE_BEGINNING)
    page.reload()
    page.locator(BESIDE).wait_for()
    _go_on_here(page)
    page.locator(BESIDE).click()
    page.locator(".compare-texts .modified .view-line", has_text="Kept").wait_for()
    # Act
    choose(page.locator(".compare-texts"), "saveThis")
    page.wait_for_timeout(3000)
    # Assert
    told = page.locator(SHORTER).count(), page.locator(BESIDE + ":visible").count()
    assert ("Kept." in shown(page), told) == (True, (1, 0))


def test_what_the_person_takes_out_of_the_other_text_stays_as_a_copy(asked_about):
    # Arrange: nothing says what the kept words began from
    page, section = asked_about(lambda page: page.keyboard.type(" Kept."))
    page.evaluate(FORGET_THE_BEGINNING)
    page.reload()
    page.locator(BESIDE).wait_for()
    _go_on_here(page)
    _type_in_the_comparison(page, "")
    page.keyboard.press("Control+Home")
    page.keyboard.press("Control+Shift+End")
    page.keyboard.type("Mine alone.")
    # Act
    choose(page.locator(".compare-texts"), "saveThis")
    page.wait_for_timeout(3000)
    # Assert
    copies = "".join(path.read_text() for path in section.parent.glob("introduction (*.tex"))
    assert (section.read_text().strip(), "New. The end." in copies) == ("Mine alone.", True)


def test_words_typed_in_the_comparison_with_another_text_outlive_a_load(tmp_path, browser):
    # Arrange
    root = tmp_path / "manuscript"
    section = make_manuscript(root)
    with writer_server(root) as address:
        page = open_editor(browser, address)
        section.write_text(TEXT + "Program.")
        write(page, " Mine.")
        choose(page, "compare")
        page.locator(".compare-texts .modified .view-line").last.click()
        page.keyboard.press("Control+End")
        page.keyboard.type(" Inside.")
        # Act
        page.reload()
        wait_shown(page, "Introduction")
        page.wait_for_timeout(3000)
        found = shown(page) + "".join(page.evaluate(KEPT_TEXTS))
        page.context.close()
    # Assert
    assert "Inside." in found


def test_text_a_browser_kept_before_the_update_is_asked_about(tmp_path, browser):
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
        choose(page, "compare")
        kept = page.locator(".compare-texts").get_by_text("Kept before the update.")
        kept.first.wait_for()
        text = shown(page)
        page.context.close()
    # Assert: the person is shown the words; nothing is put into the text unasked.
    assert "Kept before the update." not in text


def test_a_page_that_may_not_save_says_what_to_do_until_it_can(tmp_path, browser):
    # Arrange
    root = tmp_path / "manuscript"
    make_manuscript(root)
    (root / "runtime").mkdir(exist_ok=True)
    (root / "runtime").chmod(0)
    with writer_server(root) as address:
        page = open_editor(browser, address)
        line = page.locator(".changed-file-line", has_text="Ask whoever owns the paper")
        # Act
        write(page, "Typed.")
        line.wait_for()
        before = (root / CONTENTS / "introduction.tex").read_text()
        page.screenshot(path=tmp_path / "may-not-save.png")
        (root / "runtime").chmod(0o755)
        write(page, " More.")
        line.wait_for(state="hidden")
        wait_saved(page)
        page.context.close()
    after = (root / CONTENTS / "introduction.tex").read_text()
    # Assert
    assert (before, after) == (TEXT, TEXT + "Typed. More.")
