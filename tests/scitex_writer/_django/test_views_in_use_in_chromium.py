"""One section, one writer at a time: persons and agents, in real browsers.

A host with accounts, the built page, a disposable manuscript. The pages ask
every 15 seconds; coming back to the window asks at once, which the tests use.
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from scitex_writer._dataclasses.core._DocumentSection import DocumentSection

from .test_views_two_editors_in_chromium import (
    CONTENTS,
    PATIENCE_MS,
    TEXT,
    arrive,
    browser,  # noqa: F401 - a fixture
    choose,
    make_manuscript,
    shown,
    take_over,
    wait_line,
    wait_saved,
    write,
    writer_server,
)

SECTION = f"{CONTENTS}/introduction.tex"
LINE = ".in-use-line"

pytestmark = [
    pytest.mark.timeout(400),
    pytest.mark.usefixtures("one_at_a_time"),
]

#: Accounts 1 and 2 may write, 3 may only read. A program shows a key.
HOST = """
from pathlib import Path
from django.core.exceptions import ObjectDoesNotExist
from scitex_sdk.ui import project_scope
from scitex_writer._django.settings import *

SCITEX_APP_MODE = "hub"
SCITEX_PROJECT_PROVIDER = "in_use_host.projects"
SCITEX_PROJECT_STORAGE = "in_use_host.storage"
MIDDLEWARE = ["in_use_host.SignedIn", *MIDDLEWARE]
LANGUAGES = [("en", "English"), ("ja", "Japanese")]
NAMES = {"1": "Ada", "2": "Bob", "3": "Rita"}


class Account:
    is_authenticated = True

    def __init__(self, pk):
        self.pk = pk

    def get_username(self):
        return NAMES[self.pk].lower()

    def get_full_name(self):
        return NAMES[self.pk]

    class _default_manager:
        @staticmethod
        def get(pk):
            if pk not in NAMES:
                raise ObjectDoesNotExist
            return Account(pk)


class SignedIn:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = request.headers.get("Authorization", "").removeprefix("Bearer ")
        request._dont_enforce_csrf_checks = bool(key)
        request.user = Account(key or request.COOKIES.get("account", "3"))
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
        return request.user.pk != "3"


projects, storage = Projects(), Storage()
"""


@pytest.fixture
def shared(tmp_path, browser):  # noqa: F811
    """A shared project; ``open`` gives an account its own browser."""
    project = tmp_path / "project"
    paper = project / ".scitex" / "writer"
    section = make_manuscript(paper)
    section.with_name("methods.tex").write_text("\\section{Methods}\nMice.\n")
    (tmp_path / "in_use_host.py").write_text(
        f"from pathlib import Path\nROOT = Path({str(project)!r})\n{HOST}"
    )
    contexts = []

    def open_page(account, locale="en-US", own_clock=False, viewport=None):
        context = browser.new_context(
            locale=locale,
            color_scheme="light",
            viewport=viewport or {"width": 1440, "height": 900},
        )
        contexts.append(context)
        context.add_cookies([{"name": "account", "value": account, "url": address}])
        page = context.new_page()
        page.set_default_timeout(PATIENCE_MS)
        if own_clock:
            page.clock.install()
            # The clock of the test keeps no measured times, and Monaco reads the
            # first one of each name after a key.
            page.add_init_script(
                "performance.getEntriesByName = () => [{duration: 0}]"
            )
        arrive(page, address + "?project=17")
        return page

    def program(account, **body):
        """A program with a key of ``account`` posts; ``(status, answer)``."""
        request = urllib.request.Request(
            address + "api/file?project=17",
            json.dumps({"path": SECTION, "hold_on": SECTION, **body}).encode(),
            {"Content-Type": "application/json", "Authorization": f"Bearer {account}"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as answer:
                return answer.status, json.load(answer)
        except urllib.error.HTTPError as refusal:
            return refusal.code, json.load(refusal)

    with writer_server(project, "in_use_host", str(tmp_path)) as address:
        yield SimpleNamespace(
            open=open_page, program=program, section=section, paper=paper
        )
        for context in contexts:
            context.close()


def come_back(page):
    """The window is chosen again; at most one question every two seconds."""
    page.wait_for_timeout(2100)
    page.evaluate("() => window.dispatchEvent(new Event('focus'))")


def line(page) -> str:
    page.locator(LINE).wait_for()
    return page.locator(f"{LINE} [role=status]").inner_text()


def wait_free(page):
    page.locator(LINE).wait_for(state="hidden")


def ada_writes(shared, text="Ada wrote this."):
    page = shared.open("1")
    write(page, text)
    wait_saved(page)
    return page


def open_methods(page):
    page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")
    page.wait_for_function(
        "() => document.querySelector('.view-lines').textContent.includes('Methods')"
    )


def test_the_other_person_sees_who_is_editing_since_when(shared):
    # Arrange
    ada_writes(shared)
    # Act
    bob = shared.open("2")
    # Assert
    assert re.fullmatch(r"In use by Ada since \d\d:\d\d", line(bob))


def test_the_other_person_cannot_type(shared):
    # Arrange
    ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    # Act
    bob.locator(".editor-container .view-line").last.click()
    bob.keyboard.type("Bob wrote that.", delay=20)
    # Assert
    assert "Bob" not in shown(bob)


def test_the_line_is_told_to_a_page_that_was_open_before(shared):
    # Arrange
    bob = shared.open("2")
    ada_writes(shared)
    # Act
    come_back(bob)
    # Assert
    assert line(bob).startswith("In use by Ada")


def test_the_line_in_japanese(shared):
    # Arrange
    ada_writes(shared)
    # Act
    bob = shared.open("2", locale="ja-JP")
    # Assert
    assert re.fullmatch(r"Adaさんが編集中です（\d\d:\d\d から）", line(bob))


def test_opening_a_section_does_not_hold_it(shared):
    # Arrange
    shared.open("1").wait_for_timeout(1000)
    # Act
    bob = shared.open("2")
    write(bob, "Bob wrote that.")
    wait_saved(bob)
    # Assert
    assert shared.section.read_text() == TEXT + "Bob wrote that."


def test_taking_over_asks_once(shared):
    # Arrange
    ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    # Act
    choose(bob, "takeOver")
    # Assert
    question = bob.locator(f"{LINE} .changed-file-question").inner_text()
    assert question == "Ada is editing. Take over?"


def test_after_taking_over_the_other_person_can_write(shared):
    # Arrange
    ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    # Act
    take_over(bob)
    write(bob, " Then Bob.")
    wait_saved(bob)
    # Assert
    assert shared.section.read_text() == TEXT + "Ada wrote this. Then Bob."


@pytest.fixture
def taken_over(shared):
    """Bob takes over while Ada has words that are not saved."""
    ada = ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    ada.context.set_offline(True)
    write(ada, " Unsaved words.")
    take_over(bob)
    ada.context.set_offline(False)
    come_back(ada)
    line(ada)
    yield SimpleNamespace(ada=ada, bob=bob, section=shared.section)


def test_the_first_page_is_told_who_took_over(taken_over):
    # Arrange
    ada = taken_over.ada
    # Act
    told = line(ada)
    # Assert
    assert told == "Bob took over this section. Your text is still here."


def test_the_unsaved_text_stays_on_the_first_page(taken_over):
    # Arrange
    ada = taken_over.ada
    # Act
    ada.wait_for_timeout(2000)
    # Assert
    assert "Unsaved words." in shown(ada)


def test_the_first_page_stops_saving(taken_over):
    # Arrange
    ada = taken_over.ada
    # Act
    write(ada, " And more.")
    ada.wait_for_timeout(2000)
    # Assert
    assert taken_over.section.read_text() == TEXT + "Ada wrote this."


def test_the_unsaved_text_can_be_kept_as_a_copy(taken_over):
    # Arrange
    ada = taken_over.ada
    # Act
    ada.locator(f'{LINE} [data-choice="keepCopy"]').click()
    ada.locator("#section-tabs option", has_text="copy 2").wait_for(state="attached")
    # Assert
    copy = taken_over.section.with_name("introduction (2).tex")
    assert copy.read_text() == TEXT + "Ada wrote this. Unsaved words."


def test_a_text_written_after_the_take_over_is_not_overwritten(taken_over):
    # Arrange
    write(taken_over.bob, " Then Bob.")
    wait_saved(taken_over.bob)
    # Act
    come_back(taken_over.ada)
    wait_line(taken_over.ada, "takeTheirs")
    # Assert
    assert taken_over.section.read_text() == TEXT + "Ada wrote this. Then Bob."


def test_leaving_the_section_frees_it(shared):
    # Arrange
    ada = ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    # Act
    open_methods(ada)
    come_back(bob)
    # Assert
    assert wait_free(bob) is None


def test_two_sections_do_not_disturb_each_other(shared):
    # Arrange
    ada_writes(shared)
    bob = shared.open("2")
    # Act
    open_methods(bob)
    write(bob, "Bob wrote that.")
    wait_saved(bob)
    # Assert
    assert bob.locator(LINE).is_hidden()


def test_a_page_that_is_gone_frees_the_section_after_90_seconds(shared):
    # Arrange
    ada = ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    # Act: no last sign arrives
    ada.context.set_offline(True)
    ada.wait_for_timeout(70_000)
    before = bob.locator(LINE).is_visible()
    ada.wait_for_timeout(40_000)
    # Assert
    assert (before, bob.locator(LINE).is_visible()) == (True, False)


def test_ten_minutes_without_typing_free_the_section(shared):
    # Arrange
    ada = shared.open("1", own_clock=True)
    write(ada, "Ada wrote this.")
    ada.clock.run_for(2000)
    wait_saved(ada)
    bob = shared.open("2")
    line(bob)
    # Act
    ada.clock.fast_forward(10 * 60 * 1000)
    ada.clock.run_for(16_000)
    come_back(bob)
    # Assert
    assert wait_free(bob) is None


def test_who_may_only_read_sees_no_name(shared):
    # Arrange
    ada_writes(shared)
    # Act
    reader = shared.open("3")
    reader.wait_for_timeout(2000)
    # Assert
    assert (reader.locator(LINE).is_hidden(), "Ada is" in reader.content()) == (
        True,
        False,
    )


def test_without_a_place_for_the_holds_saving_goes_on(shared):
    # Arrange
    (shared.paper / "runtime").write_text("no folder")
    # Act
    ada_writes(shared)
    # Assert
    assert shared.section.read_text() == TEXT + "Ada wrote this."


def test_without_a_place_for_the_holds_an_old_state_is_still_refused(shared):
    # Arrange
    (shared.paper / "runtime").write_text("no folder")
    bob = shared.open("2")
    ada_writes(shared)
    # Act
    write(bob, "Bob wrote that.")
    wait_line(bob)
    # Assert
    assert shared.section.read_text() == TEXT + "Ada wrote this."


# ---- person and agent


def test_an_agent_on_the_same_machine_does_not_write_on_a_held_section(shared):
    # Arrange
    ada_writes(shared)
    section = DocumentSection(shared.section)
    # Act
    section.write("An agent wrote this.", version=section.version())
    # Assert
    assert shared.section.read_text() == TEXT + "Ada wrote this."


def test_an_agent_over_http_is_told_who_and_until_when(shared):
    # Arrange
    ada_writes(shared)
    now = DocumentSection(shared.section).version()
    # Act
    status, body = shared.program("2", content="An agent wrote this.", version=now)
    # Assert
    said = body["in_use"]
    assert (status, body["code"], said["name"], said["until"] > said["since"]) == (
        423,
        "file_in_use",
        "Ada",
        True,
    )


def test_an_agent_cannot_take_over(shared):
    # Arrange
    ada = ada_writes(shared)
    # Act
    status, _ = shared.program("2", hold="take over", holder="a" * 32)
    come_back(ada)
    ada.wait_for_timeout(1000)
    # Assert
    assert (status, ada.locator(LINE).is_hidden()) == (403, True)


def test_an_agent_can_save_after_the_person_left(shared):
    # Arrange
    ada = ada_writes(shared)
    ada.close(run_before_unload=False)
    section = DocumentSection(shared.section)
    # Act: at once when the last sign arrived, after 90 seconds at the latest
    for _ in range(100):
        if section.write("An agent wrote this.", version=section.version()):
            break
        time.sleep(1)
    # Assert
    assert shared.section.read_text() == "An agent wrote this."


def test_the_page_says_that_an_agent_is_editing_and_for_whom(shared):
    # Arrange
    shared.program("1", hold="go on", holder="a" * 32)
    # Act
    bob = shared.open("2")
    # Assert
    assert re.fullmatch(r"In use by an AI agent \(for Ada\) since \d\d:\d\d", line(bob))


def test_a_person_takes_over_from_an_agent(shared):
    # Arrange
    shared.program("1", hold="go on", holder="a" * 32)
    bob = shared.open("2")
    line(bob)
    # Act
    take_over(bob)
    # Assert
    now = DocumentSection(shared.section).version()
    status, _ = shared.program("1", content="x", version=now, holder="a" * 32)
    assert status == 423


# ---- no answer to the signs


def _sent_to_sign_in(page):
    """From now on the server sends each request of the page to a sign-in page.

    The browser follows that by itself, so it must be a page the server has.
    """
    page.route(
        "**/api/file*",
        lambda r: r.fulfill(status=302, headers={"Location": page.url}),
    )


@pytest.fixture
def waiting(shared):
    """Bob's page, on a section Ada has."""
    ada_writes(shared)
    bob = shared.open("2")
    line(bob)
    yield bob


@pytest.mark.parametrize("width", [1440, 390])
def test_a_page_that_is_signed_out_says_so(waiting, width):
    # Arrange
    waiting.set_viewport_size({"width": width, "height": 844})
    _sent_to_sign_in(waiting)
    # Act
    come_back(waiting)
    waiting.locator(f'{LINE} [data-choice="signIn"]').wait_for()
    # Assert
    assert line(waiting) == "You are signed out. To save your text, sign in again."


def test_a_save_refused_for_a_missing_sign_in_says_so_at_once(shared):
    # Arrange
    ada = ada_writes(shared)
    _sent_to_sign_in(ada)
    # Act
    write(ada, " And more.")
    # A page asks by itself only every 15 seconds.
    ada.locator(f'{LINE} [data-choice="signIn"]').wait_for(timeout=5000)
    # Assert
    assert line(ada) == "You are signed out. To save your text, sign in again."


def test_the_way_to_sign_in_loads_the_page_again(waiting):
    # Arrange
    _sent_to_sign_in(waiting)
    come_back(waiting)
    # Act
    with waiting.expect_navigation() as loaded:
        choose(waiting, "signIn")
    # Assert
    assert loaded.value.ok


def test_text_that_cannot_be_kept_stays_while_one_signs_in(shared):
    # Arrange
    ada = shared.open("1")
    ada.evaluate("() => { Storage.prototype.setItem = () => { throw Error('full') } }")
    _sent_to_sign_in(ada)
    write(ada, " Not saved.")
    come_back(ada)
    # Act
    choose(ada, "signIn")
    ada.wait_for_timeout(3000)
    # Assert
    assert "Not saved." in shown(ada)


def _signed_in_again(page, account):
    """In another tab: the browser's session is ``account``'s, with a new token."""
    page.context.add_cookies(
        [
            {"name": "account", "value": account, "url": page.url},
            {"name": "csrftoken", "value": "n" * 32, "url": page.url},
        ]
    )


def test_a_page_saves_again_after_signing_in_in_another_tab(shared):
    # Arrange
    ada = shared.open("1")
    _signed_in_again(ada, "1")
    # Act
    write(ada, " Same person.")
    wait_saved(ada)
    # Assert
    assert "Same person." in shared.section.read_text()


def test_nothing_is_saved_in_the_name_of_somebody_else_who_signed_in(shared):
    # Arrange
    ada = shared.open("1")
    _signed_in_again(ada, "2")
    # Act
    write(ada, " Of Ada.")
    ada.locator("#save-status.error").wait_for()
    # Assert
    assert "Of Ada." not in shared.section.read_text()


def test_the_page_says_that_somebody_else_is_signed_in(shared):
    # Arrange
    ada = shared.open("1")
    _signed_in_again(ada, "2")
    write(ada, " Of Ada.")
    # Act
    come_back(ada)
    ada.locator(f"{LINE}.cut-off").wait_for()
    # Assert
    assert (line(ada), "Of Ada." in shown(ada)) == (
        "Somebody else is signed in here now. Your text is not saved. "
        "Sign in as yourself again.",
        True,
    )


def test_after_ninety_seconds_without_an_answer_nobody_is_named(shared):
    # Arrange
    ada_writes(shared)
    bob = shared.open("2", own_clock=True)
    line(bob)
    bob.context.set_offline(True)
    # Act
    bob.clock.fast_forward(90_000)
    bob.clock.run_for(16_000)
    bob.locator(".in-use-line.cut-off").wait_for()
    # Assert
    assert re.fullmatch(
        r"No answer from the server since \d\d:\d\d. Who is editing now is not known.",
        line(bob),
    )
