"""Several people and an agent in one section, in real browsers on the real page.

A host with accounts that serves live connections as a site does: inside its
check of the origin, the right asked of the whole application.
"""

from __future__ import annotations

import base64
import fcntl
import os
import random
import re
import select
import socket
import socketserver
import subprocess
import sys
import threading
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")
pytest.importorskip("pycrdt")
pytest.importorskip("daphne")

from playwright.sync_api import expect

from scitex_writer._together._room import ROOM, SAVED
from scitex_writer._together._store import version_of
from scitex_writer._utils._together_files import WriterStore
from scitex_writer._utils._workspace_files import WorkspaceFiles

from .test_views_in_use_in_chromium import HOST
from .test_views_keep_while_typing_in_chromium import kill_pages, open_again_here
from .test_views_two_editors_in_chromium import (
    CONTENTS,
    PATIENCE_MS,
    REPO,
    TEXT,
    arrive,
    browser,  # noqa: F401 - a fixture
    choose,
    free_port,
    into_last_line,
    make_manuscript,
    shown,
    wait_file,
    wait_line,
    wait_saved,
    wait_shown,
    write,
    writer_server,
)

SECTION = f"{CONTENTS}/introduction.tex"
NAMES = ".live-names b"
AGENTS = ".live-agents"
pytestmark = pytest.mark.timeout(400)

#: Who may only read stands in a file, so that it changes while somebody writes.
LIVE = "() => document.querySelector('.live-line')?.dataset.live"
SITE = """
INSTALLED_APPS = ["daphne", *INSTALLED_APPS]
ASGI_APPLICATION = "live_site.application"


class Changing(Storage):
    def project_path(self, project_id, request):
        if request.path.endswith("api/together"):
            time.sleep(float((ROOT.parent / "slow").read_text()))
        if request.user.pk in (ROOT.parent / "gone").read_text().split():
            return None
        return ROOT

    def can_write(self, project_id, request):
        return request.user.pk not in (ROOT.parent / "readers").read_text().split()


storage = Changing()
"""
ASGI = """
from channels.security.websocket import AllowedHostsOriginValidator
from django.core.asgi import get_asgi_application

pages = get_asgi_application()

from scitex_writer._django.live_editing import with_live_editing


async def nowhere(scope, receive, send):
    await send({"type": "websocket.close"})


live = AllowedHostsOriginValidator(with_live_editing(nowhere, ask=pages))


async def application(scope, receive, send):
    await (live if scope["type"] == "websocket" else pages)(scope, receive, send)
"""


@contextmanager
def _shared_site(tmp_path, browser, share_before, address, restart):  # noqa: F811
    """A shared project; ``open`` gives an account its own browser."""
    project = tmp_path / "project"
    section = make_manuscript(project / ".scitex" / "writer")
    paper = WorkspaceFiles(project / ".scitex" / "writer")
    share_before(WriterStore(paper, SECTION))
    section.with_name("methods.tex").write_text("\\section{Methods}\nMice.\n")
    host = HOST.replace("in_use_host", "live_host")
    (tmp_path / "live_host.py").write_text(
        f"import time\nfrom pathlib import Path\nROOT = Path({str(project)!r})\n{host}{SITE}"
    )
    (tmp_path / "live_site.py").write_text(ASGI)
    readers, gone = tmp_path / "readers", tmp_path / "gone"
    readers.write_text("3")
    gone.write_text("")
    slow = tmp_path / "slow"
    slow.write_text("0")
    contexts, agents = [], []

    def open_page(
        account, locale="en-US", width=1440, height=900, script="", joined=True,
        *, through=None,
    ):
        editor_address = through or address
        context = browser.new_context(
            locale=locale,
            timezone_id="Asia/Tokyo",
            color_scheme="light",
            viewport={"width": width, "height": height},
        )
        contexts.append(context)
        context.add_cookies([{"name": "account", "value": account, "url": editor_address}])
        page = context.new_page()
        page.set_default_timeout(PATIENCE_MS)
        page.add_init_script(script)
        arrive(page, editor_address + "?project=17")
        if joined:
            page.wait_for_function(LIVE)
        return page

    def agent(account, after, text):
        """A program with a key of ``account`` writes, letter by letter."""
        command = [sys.executable, "-m", "scitex_writer", "sections", "write"]
        command += [address + "?project=17", SECTION, text, "--after", after]
        command += ["--stay", "60", "--yes"]
        env = {**os.environ, "SCITEX_WRITER_KEY": account}
        env["PYTHONPATH"] = os.pathsep.join([str(REPO / "src"), env.get("PYTHONPATH", "")])
        agents.append(subprocess.Popen(command, env=env))

    with restart(project) as upstream:
        address = address or upstream
        yield SimpleNamespace(
            open=open_page,
            agent=agent,
            section=section,
            readers=readers,
            gone=gone,
            slow=slow,
            address=address,
        )
        for process in agents:
            process.kill()
            process.wait()
        for context in contexts:
            context.close()


@pytest.fixture
def site(tmp_path, browser, share_before):  # noqa: F811
    with _shared_site(
        tmp_path, browser, share_before, "",
        lambda project: writer_server(project, "live_host", str(tmp_path)),
    ) as shared:
        yield shared


@contextmanager
def _loopback_proxy(port):
    """Forward HTTP and upgraded WebSocket streams on the same address."""
    guard = threading.Lock()
    clients = set()
    connected = True

    def disconnect():
        nonlocal connected
        with guard:
            connected = False
            for client in clients:
                try:
                    client.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def reconnect():
        nonlocal connected
        with guard:
            connected = True

    class Forward(socketserver.BaseRequestHandler):
        def handle(self):
            with guard:
                if not connected:
                    return
                clients.add(self.request)
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=2) as upstream:
                    upstream.settimeout(None)
                    targets = {self.request: upstream, upstream: self.request}
                    while True:
                        ready, _, _ = select.select(list(targets), [], [])
                        for source in ready:
                            data = source.recv(65_536)
                            if not data:
                                return
                            targets[source].sendall(data)
            except OSError:
                return
            finally:
                with guard:
                    clients.discard(self.request)

    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Forward) as server:
        server.daemon_threads = True
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield SimpleNamespace(
                address=f"http://127.0.0.1:{server.server_address[1]}/",
                disconnect=disconnect,
                reconnect=reconnect,
            )
        finally:
            disconnect()
            server.shutdown()
            worker.join()


@pytest.fixture
def restarting_site(tmp_path, browser, share_before):  # noqa: F811
    port = free_port()
    with (
        _loopback_proxy(port) as main_line,
        _loopback_proxy(port) as spare_line,
        ExitStack() as process,
    ):
        def restart(project):
            return writer_server(project, "live_host", str(tmp_path), port=port)

        @contextmanager
        def initial(project):
            yield process.enter_context(restart(project))

        with _shared_site(tmp_path, browser, share_before, main_line.address, initial) as shared:
            project = tmp_path / "project"

            def stop():
                process.close()

            def start():
                process.enter_context(restart(project))

            shared.stop = stop
            shared.start = start
            shared.spare_line = spare_line
            yield shared


def test_two_open_editors_recover_across_a_server_restart(restarting_site, tmp_path):
    # Arrange
    site = restarting_site
    line = site.spare_line
    light_theme = "localStorage.setItem('stx-theme', 'light')"
    ada = site.open("1", width=390, through=line.address, script=light_theme)
    bob = site.open("2", width=1200, script=light_theme)
    for page in (ada, bob):
        page.set_default_timeout(15_000)
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
    wait_names(ada, "Bob (bob)")

    # Act
    line.disconnect()
    wait_names(ada)
    write(ada, " Ada wrote while disconnected.")
    bob.locator(".editor-container .view-line").nth(1).click()
    bob.keyboard.press("End")
    bob.keyboard.insert_text(" Bob saved this before the restart.")
    wait_shown(bob, "Bob saved this before the restart.")
    wait_saved(bob)
    site.stop()
    site.section.with_name("results.tex").write_text(
        "\\section{Results}\nSynthetic results.\n"
    )
    site.start()
    line.reconnect()
    for page in (ada, bob):
        editor = page.locator(".editor-container .view-lines")
        expect(editor).to_contain_text("Ada wrote while disconnected.", timeout=15_000)
        expect(editor).to_contain_text("Bob saved this before the restart.", timeout=15_000)
    results = f"{CONTENTS}/results.tex"
    for page in (ada, bob):
        page.locator(f'#section-tabs option[value="{results}"]').wait_for(state="attached")
    wait_names(ada, "Bob (bob)")
    into_last_line(bob)
    bob.keyboard.press("End")
    bob.keyboard.insert_text(" Bob wrote after reconnecting.")
    expect(ada.locator(".editor-container .view-lines")).to_contain_text(
        "Bob wrote after reconnecting.", timeout=15_000
    )
    wait_saved(bob)
    saved = site.section.read_text()
    for name, page in (("ada", ada), ("bob", bob)):
        page.screenshot(path=tmp_path / f"shared-editing-{name}.png")

    bob.locator("#section-tabs select").select_option(value=results)
    wait_shown(bob, "Synthetic results.")

    # Assert
    assert saved == (
        TEXT.rstrip("\n") + " Bob saved this before the restart.\n"
        " Ada wrote while disconnected. Bob wrote after reconnecting."
    )


def test_concurrent_appends_at_the_same_position_converge(restarting_site):
    # Arrange
    site = restarting_site
    line = site.spare_line
    ada, bob = site.open("1", width=390, through=line.address), site.open("2")
    for page in (ada, bob):
        into_last_line(page)
        page.keyboard.press("Control+End")
    ada_text, bob_text = "Ada found 12.", "Bob found 15."
    candidates = [
        TEXT + ada_text + bob_text,
        TEXT + bob_text + ada_text,
    ]

    # Act
    line.disconnect()
    wait_names(ada)
    ada.keyboard.insert_text(ada_text)
    bob.keyboard.insert_text(bob_text)
    wait_saved(bob)
    site.stop()
    site.start()
    line.reconnect()
    saved = wait_file(ada, site.section, candidates.__contains__)
    for page in (ada, bob):
        page.wait_for_function(
            """text => document.querySelector('.editor-container .view-lines')
                .textContent.replaceAll('\\u00a0', ' ') === text""",
            arg=saved.replace("\n", ""),
            timeout=15_000,
        )
    wait_saved(ada)

    # Assert
    assert saved in candidates


def wait_names(page, *names):
    page.wait_for_function(
        "names => JSON.stringify([...document.querySelectorAll('.live-names b')]"
        ".map((b) => b.textContent).sort()) === JSON.stringify(names)",
        arg=sorted(names),
    )


def try_to_write(page, text):
    """Into the last line; without waiting for the text to appear."""
    into_last_line(page)
    page.keyboard.press("End")
    page.keyboard.type(text, delay=20)
    page.wait_for_timeout(1500)


def test_both_write_and_the_file_has_both(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    # Act
    write(ada, "Ada wrote this.")
    wait_shown(bob, "Ada wrote this.")
    write(bob, " Bob wrote that.")
    wait_shown(ada, "Bob wrote that.")
    wait_saved(bob)
    # Assert
    assert site.section.read_text() == TEXT + "Ada wrote this. Bob wrote that."


def test_a_text_longer_than_a_message_may_be_is_shared(site):
    # Arrange: daphne sends no message of more than 1 MiB
    line = "We measured sleep in mice for many nights and days.\n"
    site.section.write_text(TEXT + line * (1_300_000 // len(line)))
    ada, bob = site.open("1"), site.open("2")
    # Act
    write(ada, "FromAda.")
    wait_file(ada, site.section, lambda text: "FromAda." in text)
    write(bob, "FromBob.")
    wait_file(bob, site.section, lambda text: "FromBob." in text)
    # Assert
    assert "FromAda." in site.section.read_text()


def test_each_sees_the_name_of_the_other(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    # Act
    wait_names(ada, "Bob (bob)")
    wait_names(bob, "Ada (ada)")
    # Assert
    assert ada.locator(NAMES).count() == 1


def test_the_cursor_of_the_other_stands_in_the_text_with_the_name(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    write(ada, "More.")
    head = bob.locator(".yRemoteSelectionHead")
    # Act
    head.wait_for()
    label = head.evaluate("(e) => getComputedStyle(e, '::after').content")
    # Assert
    assert label == '"Ada (ada)"'


NAME_AT_CURSOR = (
    "() => getComputedStyle(document.querySelector('.yRemoteSelectionHead'), '::after').content"
)


def test_the_name_at_a_cursor_goes_and_comes_back_when_it_moves(site):
    """It lies over the line above, which somebody may want to read."""
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    write(ada, "More.")
    bob.locator(".yRemoteSelectionHead").wait_for()
    # Act
    bob.wait_for_timeout(2500)
    rested = bob.evaluate(NAME_AT_CURSOR)
    ada.keyboard.type("!")
    wait_shown(bob, "More.!")
    # Assert
    assert (rested, bob.evaluate(NAME_AT_CURSOR)) == ("none", '"Ada (ada)"')


def test_the_name_of_who_rests_stays_away_while_others_write(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    write(ada, "More.")
    bob.locator(".yRemoteSelectionHead").wait_for()
    bob.wait_for_timeout(2500)
    # Act
    bob.locator(".editor-container .view-line").first.click(force=True)
    bob.keyboard.type("Bob writes above. ", delay=50)
    # Assert
    assert bob.evaluate(NAME_AT_CURSOR) == "none"


def test_a_phone_shows_the_name_outside_the_text(site):
    # Arrange
    ada, phone = site.open("1"), site.open("2", width=390, height=844)
    # Act
    write(ada, "Another observation.")
    phone.locator(".yRemoteSelectionHead").wait_for()
    cursor_label = phone.evaluate(NAME_AT_CURSOR)
    names_above = phone.locator(NAMES).all_text_contents()
    # Assert
    assert (cursor_label, names_above) == ("none", ["Ada (ada)"])


def test_an_agent_writes_like_a_person_and_says_that_it_is_one(site):
    # Arrange
    ada = site.open("1")
    # Act
    site.agent("2", "in mice.", " It rose by 12 %.")
    wait_shown(ada, "It rose by 12 %.")
    # Assert
    assert ada.locator(NAMES).all_text_contents() == ["AI of Bob (bob)"]


def test_the_cursor_of_an_agent_stands_behind_its_words_in_japanese_too(site):
    # Arrange
    site.section.write_text(TEXT + "マウスの睡眠を測った。\n")
    ada = site.open("1")
    head = ada.locator(".yRemoteSelectionHead")
    # Act
    site.agent("2", "マウスの", "深い")
    wait_shown(ada, "マウスの深い睡眠")
    head.wait_for()
    before = head.evaluate(
        "(e) => { const r = document.createRange(); r.setStart(e.closest('.view-line'), 0);"
        " r.setEndBefore(e); return r.toString(); }"
    )
    # Assert
    assert before == "マウスの深い"


def test_the_cursors_of_agents_can_be_hidden(site):
    # Arrange
    ada = site.open("1")
    site.agent("2", "in mice.", " It rose.")
    head = ada.locator(".yRemoteSelectionHead")
    head.wait_for()
    # Act
    ada.locator(AGENTS).click()
    head.wait_for(state="hidden")
    # Assert
    assert ada.locator(NAMES).count() == 1


def test_undo_takes_back_the_own_letters_only(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    write(ada, "Ada wrote this.")
    wait_shown(bob, "Ada wrote this.")
    write(bob, " Bob wrote that.")
    wait_shown(ada, "Bob wrote that.")
    # Act
    ada.keyboard.press("Control+z")
    ada.wait_for_function(
        "() => !document.querySelector('.view-lines').textContent.includes('Ada')"
    )
    # Assert
    assert "Bob wrote that." in shown(ada).replace("\xa0", " ")


def test_who_may_only_read_sees_the_text_grow(site):
    # Arrange
    ada, rita = site.open("1"), site.open("3")
    # Act
    write(ada, "Ada wrote this.")
    wait_shown(rita, "Ada wrote this.")
    # Assert
    assert ada.locator(NAMES).all_text_contents() == ["Rita (rita)"]


def test_who_may_only_read_changes_nothing(site):
    # Arrange
    ada, rita = site.open("1"), site.open("3")
    # Act
    try_to_write(rita, "Rita was here.")
    write(ada, "Ada wrote this.")
    wait_saved(ada)
    # Assert
    assert (site.section.read_text(), "Rita was" in shown(rita)) == (
        TEXT + "Ada wrote this.",
        False,
    )


def test_who_may_only_read_is_told_why_and_whom_to_ask(site):
    # Arrange
    rita = site.open("3")
    # Act
    said = rita.locator(".live-line p", has_text="ask the person who invited you")
    said.wait_for()
    # Assert
    assert said.inner_text().startswith("You can read this paper, but not change it.")


def test_who_lost_the_right_changes_nothing_any_more(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    write(bob, "Before.")
    wait_saved(bob)
    # Act
    site.readers.write_text("2 3")
    ada.wait_for_timeout(7000)  # the right is asked for every 5 seconds
    try_to_write(bob, "After.")
    # Assert
    assert site.section.read_text() == TEXT + "Before."


def test_who_may_not_see_the_paper_any_more_hears_nothing_new(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    site.gone.write_text("2")
    wait_names(ada)
    # Act
    write(ada, "Secret.")
    wait_saved(ada)
    bob.wait_for_timeout(1000)
    # Assert
    assert "Secret." not in shown(bob)


def test_a_section_with_another_name_is_another_text(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    wait_names(ada, "Bob (bob)")
    # Act
    bob.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")
    wait_shown(bob, "Mice.")
    wait_names(ada)
    # Assert
    assert site.section.read_text() == TEXT


def _refuse_to_open_methods(page, status):
    """The server answers with ``status``; the page asked for it, and heard that."""
    page.route("**/api/file?*", lambda route: route.fulfill(status=status, body=""))
    with page.expect_response("**/api/file?*"):
        page.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")
    page.wait_for_timeout(500)


def test_when_another_section_does_not_open_the_shared_text_goes_on(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    wait_names(ada, "Bob (bob)")
    _refuse_to_open_methods(ada, 500)
    # Act
    write(ada, "Ada is still here.")
    wait_shown(bob, "Ada is still here.")
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT + "Ada is still here."


def test_a_section_that_does_not_open_leaves_the_section_the_page_joins_later(site):
    # Arrange: refused before the text was shared, while the page is joining
    ada, bob = site.open("1"), site.open("2")
    _refuse_to_open_methods(ada, 500)
    ada.unroute("**/api/file?*")
    # Act
    write(bob, "Bob wrote that.")
    wait_shown(ada, "Bob wrote that.")
    # Assert
    assert ada.locator("#section-tabs select").input_value() == SECTION


def test_while_a_text_is_shared_the_page_says_that_the_sign_in_has_ended(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    wait_names(ada, "Bob (bob)")
    # Act
    _refuse_to_open_methods(ada, 401)
    # Assert
    ada.locator('.in-use-line [data-choice="signIn"]').wait_for(timeout=5000)
    assert bob.locator('.in-use-line [data-choice="signIn"]').is_hidden()


def _alone_with_a_text_nothing_keeps(page):
    """What is typed does not arrive, the browser keeps nothing, and the line ends."""
    lines, held = [], []

    def between(line):
        server = line.connect_to_server()
        lines.append(line)
        line.on_message(lambda message: held or server.send(message))

    page.route_web_socket("**/api/together?*", between)
    page.reload()
    page.wait_for_function("() => document.querySelector('.live-line')?.dataset.live")
    page.evaluate(
        "() => { Storage.prototype.setItem = () => { throw Error('full') } }"
    )
    held.append(True)
    try_to_write(page, "Only here.")
    lines[-1].close(code=4403)
    page.get_by_text("can only be copied from here").wait_for()


def test_a_shared_text_that_nothing_kept_is_not_left_without_a_word(site):
    # Arrange
    ada = site.open("1")
    _alone_with_a_text_nothing_keeps(ada)
    # Act
    ada.locator("#section-tabs select").select_option(value=f"{CONTENTS}/methods.tex")
    ada.get_by_text("copy it before you go on").wait_for()
    # Assert
    assert (
        "Only here." in shown(ada),
        ada.locator("#section-tabs select").input_value(),
    ) == (True, SECTION)


def test_after_that_word_the_page_goes_to_the_other_section(site):
    # Arrange
    ada = site.open("1")
    _alone_with_a_text_nothing_keeps(ada)
    choice = ada.locator("#section-tabs select")
    choice.select_option(value=f"{CONTENTS}/methods.tex")
    ada.get_by_text("copy it before you go on").wait_for()
    # Act
    choice.select_option(value=f"{CONTENTS}/methods.tex")
    wait_shown(ada, "Mice.")
    # Assert
    assert try_to_write(ada, "Goes on.") is None and "Goes on." in shown(ada)


def test_on_a_phone_the_names_and_the_text_fit(site):
    # Arrange
    ada = site.open("1", "ja-JP")
    phone = site.open("2", "ja-JP", width=390, height=844)
    site.agent("1", "in mice.", " It rose by 12 %.")
    wait_shown(phone, "It rose by 12 %.")
    write(ada, " Ada.")
    pictures = os.environ.get("SCITEX_WRITER_TEST_PICTURES")
    if pictures:
        phone.screenshot(path=f"{pictures}/live-phone.png")
        ada.screenshot(path=f"{pictures}/live-wide.png")
    # Act
    wide = phone.evaluate("() => document.documentElement.scrollWidth")
    # Assert
    assert wide <= 390


# ---- who gets no line at all


def answer(site, origin=None, cookie=None, path=SECTION):
    """The first word of the server to a handshake: a refusal, or its code."""
    here = site.address[7:-1]
    lines = [
        f"GET /api/together?project=17&path={path}&writer_wire=2 HTTP/1.1",
        f"Host: {here}",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Version: 13",
        f"Sec-WebSocket-Key: {base64.b64encode(b'0123456789abcdef').decode()}",
        *([f"Origin: {origin}"] if origin else []),
        *([f"Cookie: account={cookie}"] if cookie else []),
    ]
    name, port = here.split(":")
    with socket.create_connection((name, int(port)), timeout=20) as line:
        line.sendall(("\r\n".join(lines) + "\r\n\r\n").encode())
        said = b""
        while b"\r\n\r\n" not in said:
            said += line.recv(4096)
        head, _, frame = said.partition(b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0]:
            return int(head.split()[1])
        while len(frame) < 4:
            frame += line.recv(4096)
        return int.from_bytes(frame[2:4], "big") if frame[0] == 0x88 else "open"


def own(site):
    return site.address[:-1]


@pytest.mark.parametrize(
    "asks, code",
    [
        (lambda site: {"origin": own(site), "cookie": "1"}, "open"),
        (lambda site: {"origin": "https://elsewhere.example", "cookie": "1"}, 403),
        (lambda site: {"cookie": "1"}, 403),
        (lambda site: {"origin": own(site), "cookie": "9"}, 4403),
        (lambda site: {"origin": own(site), "cookie": "1", "path": "../../../readers"}, 4403),
    ],
    ids=["own page", "foreign page", "no origin", "nobody", "outside the paper"],
)
def test_who_gets_a_line(site, asks, code):
    # Arrange
    site.gone.write_text("9")
    # Act
    said = answer(site, **asks(site))
    # Assert
    assert said == code


HUGE = "A long line of a table.\n" * 50_000
#: As Ctrl+V does it. Text sent as keystrokes takes the editor minutes.
PASTE = """(text) => {
  const data = new DataTransfer();
  data.setData('text/plain', text);
  document.querySelector('.editor-container textarea').dispatchEvent(
    new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
}"""


def test_a_paste_too_big_for_the_line_is_not_lost(site):
    # Arrange
    ada = site.open("1")
    write(ada, "Before.")
    wait_saved(ada)
    # Act
    ada.evaluate(PASTE, HUGE)
    for _ in range(100):
        if HUGE.strip() in site.section.read_text():
            break
        ada.wait_for_timeout(200)
    # Assert
    assert HUGE.strip() in site.section.read_text()


KEPT = ".live-kept"


def _another_program_removes(site, page):
    write(page, "Typed by Ada.")
    wait_saved(page)
    site.section.write_text(TEXT + "From an older copy.")
    page.locator(KEPT).wait_for()


def wait_saved_or_told(site, text):
    """Until the file has ``text``; the page says nothing of it beside removed words."""
    until = time.monotonic() + 20
    while text not in site.section.read_text() and time.monotonic() < until:
        time.sleep(0.1)


def test_the_page_says_that_removed_words_are_kept_and_shows_them(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    # Act
    with ada.context.expect_page() as opened:
        ada.locator(f"{KEPT} a").click()
    # Assert
    assert "Typed by Ada." in opened.value.locator("body").inner_text()


def test_who_comes_later_learns_it_too(site):
    # Arrange
    _another_program_removes(site, site.open("1"))
    # Act
    bob = site.open("2")
    bob.locator(KEPT).wait_for()
    # Assert
    assert bob.locator(f"{KEPT} a").count() == 1


def test_a_closed_line_does_not_come_back(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    # Act
    ada.locator(f"{KEPT} button").click()
    write(ada, "More.")
    wait_saved(ada)
    # Assert
    assert ada.locator(KEPT).is_hidden()


def test_each_overwrite_says_its_time_and_has_its_own_link(site):
    # Arrange: the word of the first one still stands there
    ada = site.open("1")
    _another_program_removes(site, ada)
    write(ada, "Typed again.")
    wait_saved_or_told(site, "Typed again.")
    # Act
    site.section.write_text(TEXT + "Older still.")
    ada.wait_for_function("() => document.querySelectorAll('.live-kept a').length === 2")
    # Assert
    folder = next(site.section.parents[2].rglob("*.room.copies"))
    names = sorted(path.name for path in folder.iterdir())
    links = ada.locator(f"{KEPT} a").evaluate_all("all => all.map((a) => a.href)")
    assert [name in link for name, link in zip(names, links)] == [True, True]


def test_the_time_of_an_overwrite_is_that_of_the_person(site):
    # Arrange
    ada = site.open("1", locale="ja-JP")
    write(ada, "Typed by Ada.")
    ada.wait_for_timeout(2500)
    # Act
    site.section.write_text(TEXT + "From an older copy.")
    ada.locator(KEPT).wait_for()
    # Assert
    here = datetime.now(timezone(timedelta(hours=9)))
    minutes = [f"{at.hour}:{at.minute:02d}:" for at in (here, here - timedelta(minutes=1))]
    assert any(ada.locator(f"{KEPT} p").inner_text().startswith(one) for one in minutes)


def test_who_has_read_the_kept_text_is_not_told_again(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    with ada.context.expect_page():
        ada.locator(f"{KEPT} a").click()
    # Act
    ada.reload()
    ada.wait_for_function(LIVE)
    ada.wait_for_timeout(1500)
    # Assert
    assert ada.locator(KEPT).is_hidden()


def test_the_word_goes_when_the_text_is_back(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    # Act
    write(ada, " Typed by Ada.")
    wait_saved(ada)
    # Assert
    assert ada.locator(KEPT).is_hidden()


def test_who_comes_after_the_text_is_back_is_told_nothing(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    write(ada, " Typed by Ada.")
    wait_saved_or_told(site, " Typed by Ada.")
    ada.wait_for_timeout(1000)
    # Act
    bob = site.open("2")
    bob.wait_for_timeout(1500)
    # Assert
    assert bob.locator(KEPT).is_hidden()


def test_a_section_with_windows_line_ends_is_shared_after_its_first_save(site):
    # Arrange
    site.section.write_bytes(TEXT.replace("\n", "\r\n").encode())
    ada = site.open("1", joined=False)
    # Act
    write(ada, "Typed.")
    ada.wait_for_function(LIVE)
    write(ada, "Shared.")
    wait_saved(ada)
    # Assert
    assert site.section.read_bytes().decode() == TEXT + "Typed.Shared."


def test_the_page_does_not_say_saved_beside_removed_words(site):
    # Arrange
    ada = site.open("1")
    # Act
    _another_program_removes(site, ada)
    ada.wait_for_timeout(1500)
    # Assert
    assert ada.locator("#save-status").text_content() == ""


def test_who_closed_the_word_sees_saved_again(site):
    # Arrange
    ada = site.open("1")
    _another_program_removes(site, ada)
    # Act
    ada.locator(f"{KEPT} button").click()
    # Assert
    assert ada.locator("#save-status").text_content() == "Saved"


def test_when_the_network_is_back_the_page_does_not_wait_to_connect(site):
    # Arrange: the server was away for so long that the page tries only now and then
    ada, lines = site.open("1"), []

    def away(line):
        lines.append(line)
        line.close(code=4503)

    ada.route_web_socket("**/api/together*", away)
    ada.evaluate("window.dispatchEvent(new Event('online'))")
    while len(lines) < 5:
        ada.wait_for_timeout(100)
    # Act: right after a try, when the next one is seconds away
    ada.evaluate("window.dispatchEvent(new Event('online'))")
    ada.wait_for_timeout(500)
    # Assert
    assert len(lines) == 6


def test_a_page_whose_first_tries_had_no_answer_comes_into_the_text(site):
    # Arrange: the site has no answer for the first two lines of this page
    ada, lines = site.open("1"), []

    def away_twice(line):
        lines.append(line)
        if len(lines) > 2:
            return line.connect_to_server()
        line.close(code=4503)

    ada.route_web_socket("**/api/together*", away_twice)
    # Act
    ada.reload()
    ada.wait_for_function(LIVE, timeout=20_000)
    # Assert
    assert len(lines) == 3


def test_a_page_comes_into_the_text_of_a_site_that_answers_slowly(site):
    # Arrange
    site.slow.write_text("4.2")
    # Act
    ada = site.open("1")
    # Assert
    assert ada.locator(".live-line").get_attribute("data-live") == "1"


#: What the page says to the server waits until ``window.letGo()``: it has the text
#: open, and is not in the shared one yet.
HELD_BACK = """
{
  const send = WebSocket.prototype.send, waiting = [];
  let held = true;
  WebSocket.prototype.send = function (message) {
    if (held) waiting.push([this, message]);
    else send.call(this, message);
  };
  window.letGo = () => {
    held = false;
    for (const [line, message] of waiting) if (line.readyState === 1) send.call(line, message);
  };
}
"""


@pytest.mark.parametrize("account", ["1", "2"], ids=["own other device", "other person"])
def test_who_types_before_joining_is_not_left_alone(site, account):
    # Arrange: both write at the end; whose words the file has sooner is a matter of the machine
    ada = site.open("1")
    late = site.open(account, script=HELD_BACK, joined=False)
    write(late, "Late.")
    write(ada, "Early.")
    wait_saved(ada)
    late.wait_for_timeout(2000)
    # Act
    late.evaluate("window.letGo()")
    late.wait_for_function(LIVE)
    wait_shown(ada, "Late.")
    wait_shown(late, "Early.")
    wait_saved(late)
    # Assert
    assert site.section.read_text() in (TEXT + "Early.Late.", TEXT + "Late.Early.")


def test_who_never_stops_typing_comes_into_the_text_too(site):
    # Arrange
    ada = site.open("1")
    write(ada, "A")
    bob = site.open("2", joined=False)
    into_last_line(bob)
    bob.keyboard.press("Control+End")
    # Act
    for _ in range(12):
        ada.keyboard.type("x")
        bob.keyboard.type("b")
        bob.wait_for_timeout(300)
    bob.wait_for_function(LIVE, timeout=10_000)
    wait_saved(bob)
    wait_saved(ada)
    # Assert
    written = site.section.read_text().removeprefix(TEXT)
    assert (written.count("x"), written.count("b")) == (12, 12)


@contextmanager
def _saves_after(page):
    """What ``page`` saves arrives only when the block is over.

    Saved before the other's text there is no conflict, and nothing is asked.
    """
    held = []
    page.route("**/api/file?*", held.append)
    yield
    for route in list(held):
        route.continue_()
    page.unroute("**/api/file?*")


def test_when_both_changed_the_same_word_the_person_is_asked(site):
    # Arrange
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    with _saves_after(late):
        for page, word in ((late, "Rats"), (ada, "Cats")):
            into_last_line(page)
            page.keyboard.press("Control+End")
            page.keyboard.press("Control+Shift+ArrowLeft")
            page.keyboard.press("Control+Shift+ArrowLeft")
            page.keyboard.type(word)
        wait_saved(ada)
    # Act
    late.evaluate("window.letGo()")
    late.locator(".changed-file-line", has_text="changed").first.wait_for()
    late.wait_for_timeout(2000)
    # Assert
    texts = (site.section.read_text(), shown(late))
    assert ["Cats" in texts[0], "Rats" in texts[1], "Rats" in texts[0]] == [True, True, False]


def test_both_words_are_in_the_file_when_the_page_outside_saves_before_the_other(site):
    # Arrange: this one is not in the shared text yet
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    write(late, "Late.")
    wait_saved(late)
    # Act
    write(ada, "Early.")
    wait_saved(ada)
    # Assert
    saved = site.section.read_text()
    assert ("Late." in saved, "Early." in saved) == (True, True)


def test_who_compares_two_texts_does_not_lay_an_older_one_over_the_shared_one(site):
    # Arrange: the page could join while the two texts stand side by side
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    with _saves_after(late):
        write(late, "Late.")
        write(ada, "Early.")
        wait_saved(ada)
    wait_line(late, "compare")
    choose(late, "compare")
    late.locator(".compare-texts .modified .view-line").first.wait_for()
    late.evaluate("window.letGo()")
    late.wait_for_timeout(2500)
    write(ada, "Newer.")
    wait_saved(ada)
    # Act
    choose(late, "back")
    late.wait_for_timeout(3000)
    wait_saved(ada)
    # Assert
    assert "Newer." in site.section.read_text()


def _saves_what_is_asked_about(page):
    """Where the page still asks, the person compares once more and saves."""
    if page.locator('.changed-file-line [data-choice="compare"]').is_visible():
        choose(page, "compare")
        page.locator('.compare-texts [data-choice="saveThis"]').click()


@pytest.mark.parametrize("choice", ["saveThis", "back"])
def test_words_taken_over_in_the_comparison_do_not_come_twice(site, choice):
    """The own side has the words of the other, and the file changes once more just then."""
    # Arrange
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    with _saves_after(late):
        write(late, "Late.")
        write(ada, "Early.")
        wait_saved(ada)
    wait_line(late, "compare")
    choose(late, "compare")
    late.locator(".compare-texts .modified .view-line").first.wait_for()
    late.locator(".compare-texts .modified textarea").first.focus()
    late.keyboard.press("Control+End")
    late.keyboard.insert_text("Checked.")
    write(ada, "Newer.")
    wait_saved(ada)
    # Act
    late.locator(f'.compare-texts [data-choice="{choice}"]').click()
    late.evaluate("window.letGo()")
    late.wait_for_timeout(3000)
    _saves_what_is_asked_about(late)
    late.wait_for_function(LIVE)
    wait_saved(late)
    wait_saved(ada)
    # Assert
    written = site.section.read_text()
    words = ("Early.", "Newer.", "Late.", "Checked.")
    assert [written.count(word) for word in words] == [1, 1, 1, 1], written


@pytest.mark.parametrize("choice", [["keepCopy"], ["takeTheirs", "sureYes"]])
def test_after_the_choice_the_page_comes_into_the_text(site, choice):
    # Arrange: both changed the same word, so the page asks and joins nothing
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    with _saves_after(late):
        for page, word in ((late, "Rats"), (ada, "Cats")):
            into_last_line(page)
            page.keyboard.press("Control+End")
            page.keyboard.press("Control+Shift+ArrowLeft")
            page.keyboard.press("Control+Shift+ArrowLeft")
            page.keyboard.type(word)
        wait_saved(ada)
    late.evaluate("window.letGo()")
    wait_line(late, choice[0])
    late.wait_for_timeout(2000)
    # Act
    for button in choice:
        choose(late, button)
    late.wait_for_timeout(6000)
    # Assert
    assert late.evaluate(LIVE) == "1"


def test_who_is_put_out_of_the_text_goes_on_where_they_were(site):
    # Arrange
    ada, lines = site.open("1"), []

    def refused_later(line):
        lines.append(line)
        if len(lines) == 1:
            line.connect_to_server()
        else:
            line.close(code=4403)

    ada.route_web_socket("**/api/together?*", refused_later)
    ada.reload()
    ada.wait_for_function(LIVE)
    write(ada, "Before.")
    wait_saved(ada)
    # Act
    lines[0].close(code=4403)
    ada.wait_for_timeout(3000)
    ada.keyboard.type(" After.")
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT + "Before. After."


def test_keys_pressed_while_the_file_is_opened_stand_where_they_were_typed(site):
    # Arrange
    ada, lines, held = site.open("1"), [], []

    def refused_later(line):
        lines.append(line)
        if len(lines) == 1:
            line.connect_to_server()
        else:
            line.close(code=4403)

    ada.route_web_socket("**/api/together?*", refused_later)
    ada.reload()
    ada.wait_for_function(LIVE)
    write(ada, "Before.")
    wait_saved(ada)

    def held_back(route):
        if route.request.method == "GET":
            held.append(route)
        else:
            route.continue_()

    ada.route("**/api/file?*", held_back)
    # Act
    lines[0].close(code=4403)
    ada.wait_for_timeout(1000)
    ada.keyboard.type(" During.")
    for route in list(held):
        route.continue_()
    ada.unroute("**/api/file?*")
    ada.wait_for_timeout(1000)
    ada.keyboard.type(" After.")
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT + "Before. During. After."


def test_letters_that_are_being_put_together_are_not_cut_by_joining(site):
    # Arrange: Japanese input that is not confirmed yet
    ada = site.open("1")
    late = site.open("2", script=HELD_BACK, joined=False)
    into_last_line(late)
    late.keyboard.press("Control+End")
    keys = late.context.new_cdp_session(late)
    said = {"text": "ねむり", "selectionStart": 3, "selectionEnd": 3}
    keys.send("Input.imeSetComposition", said)
    write(ada, "Early.")
    wait_saved(ada)
    # Act
    late.evaluate("window.letGo()")
    late.wait_for_timeout(2000)
    keys.send("Input.insertText", {"text": "眠り"})
    late.wait_for_function(LIVE)
    wait_shown(ada, "眠り")
    wait_saved(late)
    # Assert
    assert site.section.read_text() == TEXT + "Early.眠り"


AWAY = """
(hidden) => {
  const now = Date.now;
  if (!hidden) Date.now = () => now() + 5 * 60 * 1000;
  Object.defineProperty(document, "visibilityState", { configurable: true, get: () => (hidden ? "hidden" : "visible") });
  document.dispatchEvent(new Event("visibilitychange"));
}
"""


def test_a_phone_that_slept_for_minutes_has_everything_again(site):
    # Arrange: its line is dead, and nothing told the page
    phone, dead = site.open("1", width=390, height=844), []

    def line_that_dies(line):
        server, own = line.connect_to_server(), len(dead)
        dead.append(False)
        line.on_message(lambda message: None if dead[own] else server.send(message))
        server.on_message(lambda message: None if dead[own] else line.send(message))

    phone.route_web_socket("**/api/together*", line_that_dies)
    phone.reload()
    phone.wait_for_function(LIVE)
    dead[0] = True
    write(phone, "Phone.")
    phone.evaluate(AWAY, True)
    bob = site.open("2")
    write(bob, "Bob.")
    # Act
    phone.evaluate(AWAY, False)
    wait_shown(phone, "Bob.")
    wait_shown(bob, "Phone.")
    wait_saved(bob)
    # Assert
    written = site.section.read_text()
    assert (written.count("Phone."), written.count("Bob.")) == (1, 1)


def test_a_line_that_broke_before_the_text_came_is_taken_up_again(site):
    # Arrange: the screen of a phone went off just then
    ada, lines = site.open("1"), []

    def breaks_once(line):
        lines.append(line)
        if len(lines) > 1:
            return line.connect_to_server()
        line.close(code=1001)

    ada.route_web_socket("**/api/together*", breaks_once)
    # Act
    ada.reload()
    ada.wait_for_function(LIVE, timeout=20_000)
    # Assert
    assert len(lines) == 2


def _dies_unnoticed(page):
    """The line of ``page`` looks open and carries nothing: ``dead[0] = True``."""
    dead = []

    def line_that_dies(line):
        server, own = line.connect_to_server(), len(dead)
        dead.append(False)
        line.on_message(lambda message: None if dead[own] else server.send(message))
        server.on_message(lambda message: None if dead[own] else line.send(message))

    page.route_web_socket("**/api/together*", line_that_dies)
    page.reload()
    page.wait_for_function(LIVE)
    return dead


def test_words_on_a_line_that_died_unnoticed_arrive_all_the_same(site):
    # Arrange: a phone went from one network to another
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    # Act
    write(ada, "On the way.")
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT + "On the way."


def test_words_on_a_dead_line_are_there_after_a_reload(site):
    # Arrange
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    write(ada, "On the way.")
    # Act
    ada.reload()
    wait_shown(ada, "On the way.")
    ada.wait_for_function(LIVE)
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT + "On the way."


@pytest.mark.parametrize("after_ms", [200, 1000, 3000])
def test_words_on_a_dead_line_outlive_the_killed_page(site, browser, after_ms):  # noqa: F811
    # Arrange: no goodbye is heard
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    write(ada, "On the way.")
    ada.wait_for_timeout(after_ms)
    # Act
    kill_pages(browser)
    again = ada.context.new_page()
    open_again_here(again, ada.url)
    wait_shown(again, "On the way.")
    again.wait_for_function(LIVE)
    wait_saved(again)
    # Assert
    assert site.section.read_text() == TEXT + "On the way."


def test_a_second_tab_does_not_ask_about_what_the_first_one_is_writing(site):
    # Arrange
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    write(ada, "On the way.")
    ada.wait_for_timeout(400)
    second = ada.context.new_page()
    open_again_here(second, ada.url)
    second.wait_for_function(LIVE)
    # Act
    second.wait_for_timeout(9000)
    # Assert
    assert second.locator(".kept-words-line:visible").count() == 0


def test_words_that_were_kept_while_away_do_not_come_back_later(site):
    # Arrange: they were kept in the browser, arrived, and were removed since
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    write(ada, "Away.")
    ada.evaluate(AWAY, True)
    ada.evaluate(AWAY, False)
    wait_saved(ada)
    for _ in "Away.":
        ada.keyboard.press("Backspace")
    ada.wait_for_timeout(2500)
    # Act
    ada.reload()
    ada.wait_for_function(LIVE)
    ada.wait_for_timeout(2000)
    # Assert
    assert site.section.read_text() == TEXT


def _deletes_on_a_slow_line(site):
    """"Gone." is saved, then deleted without a line; the new line holds all back.

    Only the greeting passes, so that the server says "saved" of the file as it was.
    """
    page, held, slow = site.open("1"), [], [False]

    def line_that_waits(line):
        server, greeted = line.connect_to_server(), []

        def on_its_way(message):
            waits = slow[0] and greeted
            greeted.append(True)
            held.append((server, message)) if waits else server.send(message)

        line.on_message(on_its_way)

    page.route_web_socket("**/api/together*", line_that_waits)
    page.reload()
    page.wait_for_function(LIVE)
    write(page, "Gone.")
    wait_saved(page)
    slow[0] = True
    page.evaluate(AWAY, True)
    page.evaluate(AWAY, False)
    page.wait_for_timeout(500)
    for _ in "Gone.":
        page.keyboard.press("Backspace")
    page.wait_for_timeout(3000)

    def arrives():
        slow[0] = False
        for server, message in held:
            server.send(message)

    return page, arrives


def test_a_deletion_on_its_way_for_seconds_is_not_called_saved(site):
    # Arrange
    # Act
    page, _ = _deletes_on_a_slow_line(site)
    # Assert
    assert page.locator("#save-status").inner_text() != "Saved"


def test_a_deletion_that_arrived_late_is_called_saved_when_it_is_in_the_file(site):
    # Arrange
    page, arrives = _deletes_on_a_slow_line(site)
    # Act
    arrives()
    page.wait_for_timeout(300)
    wait_saved(page)
    # Assert
    assert site.section.read_text() == TEXT


def test_a_held_delete_key_does_not_ask_the_server_each_time(site):
    # Arrange: it sends a page away that has too much to say
    ada, greetings = site.open("1"), []

    def counted(line):
        server = line.connect_to_server()

        def on_its_way(message):
            if message[0] == ROOM:
                greetings.append(message)
            server.send(message)

        line.on_message(on_its_way)

    ada.route_web_socket("**/api/together*", counted)
    ada.reload()
    ada.wait_for_function(LIVE)
    write(ada, "x" * 60)
    # Act
    for _ in range(60):
        ada.keyboard.press("Backspace", delay=30)
    wait_saved(ada)
    # Assert
    assert (len(greetings) <= 15, site.section.read_text()) == (True, TEXT)


def test_a_word_deleted_by_both_at_once_leaves_both_saved(site):
    # Arrange: for the server one of the two deletions changes nothing
    ada, bob = site.open("1"), site.open("2")
    write(ada, "Gone.")
    wait_saved(ada)
    wait_shown(bob, "Gone.")
    into_last_line(bob)
    bob.keyboard.press("Control+End")
    # Act
    for _ in "Gone.":
        ada.keyboard.press("Backspace")
        bob.keyboard.press("Delete")
        bob.keyboard.press("Control+End")
    for page in (ada, bob):
        page.wait_for_timeout(2500)
        wait_saved(page)
    # Assert
    assert site.section.read_text() == TEXT


def test_what_was_deleted_without_a_line_is_not_called_saved_too_early(site):
    # Arrange
    ada = site.open("1")
    dead = _dies_unnoticed(ada)
    write(ada, "Gone.")
    wait_saved(ada)
    dead[0] = True
    for _ in "Gone.":
        ada.keyboard.press("Backspace")
    ada.wait_for_timeout(1500)
    # Act
    ada.evaluate(AWAY, True)
    ada.evaluate(AWAY, False)
    wait_saved(ada)
    # Assert
    assert site.section.read_text() == TEXT


def test_a_reload_while_somebody_else_writes_doubles_no_word(site):
    # Arrange: while an agent writes, the shared text is saved only now and then
    ada = site.open("1")
    site.agent("2", "We measured sleep in mice.", " And so on" * 12)
    wait_shown(ada, "And so on And")
    write(ada, "Mine.")
    # Act
    ada.reload()
    ada.wait_for_function(LIVE)
    wait_shown(ada, " And so on" * 12)
    ada.wait_for_timeout(1500)
    wait_saved(ada)
    # Assert
    assert site.section.read_text().count("Mine.") == 1


def test_words_on_a_dead_line_are_there_once_after_a_reload_while_others_write(site):
    # Arrange
    ada, bob = site.open("1"), site.open("2")
    dead = _dies_unnoticed(ada)
    dead[0] = True
    write(ada, "On the way.")
    write(bob, "Of Bob.")
    wait_saved(bob)
    # Act
    ada.reload()
    ada.wait_for_function(LIVE)
    wait_shown(bob, "On the way.")
    wait_saved(ada)
    # Assert
    written = site.section.read_text()
    assert (written.count("On the way."), written.count("Of Bob.")) == (1, 1)


def test_brought_words_that_got_lost_on_the_way_are_brought_again(site):
    # Arrange: they were kept in the browser; the page joins, and they do not arrive
    ada, bob, loads = site.open("1"), site.open("2"), []

    def between(line):
        server, number = line.connect_to_server(), len(loads)
        loads.append(line)

        def on(message):
            typed = bytes(message[:2]) == b"\x00\x02"  # letters, not a question
            if number > 1 or not typed:
                server.send(message)

        line.on_message(on)

    ada.route_web_socket("**/api/together*", between)
    ada.reload()
    ada.wait_for_function(LIVE)
    write(ada, "On the way.")
    ada.reload()
    ada.wait_for_function(LIVE)
    write(bob, "Of Bob.")
    wait_saved(bob)
    ada.wait_for_timeout(2500)
    # Act
    ada.reload()
    wait_shown(ada, "On the way.")
    ada.wait_for_function(LIVE)
    wait_saved(ada)
    # Assert
    written = site.section.read_text()
    assert (written.count("On the way."), written.count("Of Bob.")) == (1, 1)


#: Two frames later the editor has drawn what was typed.
DRAWN = """() => new Promise((done) =>
  requestAnimationFrame(() => requestAnimationFrame(done)))"""


class Player:
    """One person of the random play: writes, loads the page anew, loses the line.

    A word comes in one piece: typed letter by letter at the very place where the
    other writes, it can have the word of the other between its letters.
    """

    def __init__(self, page, name):
        self.page, self.name, self.words, self.lines = page, name, [], []
        page.route_web_socket("**/api/together*", self._line)
        self.load()

    def _line(self, line):
        self.lines.append(line)
        line.connect_to_server()

    def load(self, _other=None):
        self.page.reload()
        wait_shown(self.page, "Introduction")

    def cut(self, _other):
        for line in self.lines[-1:]:  # a page just loaded has none yet
            line.close(code=1001)

    def wait(self, _other):
        self.page.wait_for_timeout(700)

    def write(self, _other):
        self.answer()
        self._type("Control+End")

    def write_above(self, _other):
        self.answer()
        self._type("Control+Home", "ArrowDown", "End")

    def _type(self, *way):
        """One word. While the page takes no letter nothing is on the screen: then once more."""
        word = f"{self.name}{len(self.words):02d};"
        for _ in range(50):
            # Without the mouse: a line may just be drawn anew.
            self.page.locator(".editor-container .monaco-editor textarea").first.focus()
            for key in way:
                self.page.keyboard.press(key)
            self.page.keyboard.insert_text(word)
            self.page.evaluate(DRAWN)
            # A long line stands on several rows, and a word can be cut there.
            if word in shown(self.page).replace("\n", ""):
                self.words.append(word)
                return
            self.page.wait_for_timeout(100)
        raise AssertionError(f"{word} could not be typed")

    def answer(self):
        """The page asks what to do with the own text: it is kept beside the file."""
        copy = self.page.locator('.changed-file-line [data-choice="keepCopy"]')
        if copy.is_visible():
            copy.evaluate("button => button.click()")  # it may go by itself just now
            copy.wait_for(state="hidden")

    def comes_to_rest(self):
        """In the shared text, with nothing left to ask or to save."""
        rest = f"({LIVE})() && document.querySelector('#save-status').textContent === 'Saved'"
        quiet, until = 0, time.monotonic() + 60
        while quiet < 10 and time.monotonic() < until:
            self.answer()
            closed = self.page.locator(".live-kept button")
            if closed.is_visible():
                closed.click()
            quiet = quiet + 1 if self.page.evaluate(rest) else 0
            self.page.wait_for_timeout(300)

    def compare(self, _other):
        """Look at both texts, and go back."""
        both = self.page.locator('.changed-file-line [data-choice="compare"]')
        if both.is_visible():
            both.click()
            self.page.locator(".compare-texts .modified .view-line").first.wait_for()
            self.page.wait_for_timeout(700)
            choose(self.page, "back")


def _program_writes(section, word):
    """Another program puts a line into the file, at once.

    It locks the folder as a save does. Without that, a program and a save in the
    same moment can each replace what the other has just written.
    """
    folder = os.open(section.parent, os.O_RDONLY)
    try:
        fcntl.flock(folder, fcntl.LOCK_EX)
        lines = section.read_text().split("\n")
        beside = section.with_suffix(".new")
        beside.write_text("\n".join([lines[0], word, *lines[1:]]))
        beside.replace(section)
    finally:
        os.close(folder)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_in_a_random_play_every_word_is_there_exactly_once(site, seed):
    # Arrange
    dice = random.Random(seed)
    players = [Player(site.open(str(n)), name) for n, name in ((1, "a"), (2, "b"))]
    moves = ["write"] * 5 + ["write_above"] * 2 + ["load"] * 3 + ["cut", "wait", "compare"]
    programs, play = [], []
    # Act
    for _ in range(40):
        who, move = dice.choice(players), dice.choice([*moves, "program"])
        play.append(f"{len(play)} {time.monotonic() % 1000:.1f} {who.name} {move} {len(who.words)}")
        if move == "program":
            programs.append(f"p{len(programs):02d};")
            _program_writes(site.section, programs[-1])
        else:
            getattr(who, move)(None)
    for player in players:
        player.comes_to_rest()
    # Assert: once in the file; or not there, and in a copy the page made after asking
    written = site.section.read_text()
    copies = "".join(p.read_text() for p in site.section.parent.glob("introduction (*).tex"))
    words = [*players[0].words, *players[1].words, *programs]
    wrong = {w: written.count(w) for w in words if written.count(w) != 1}
    wrong = {w: n for w, n in wrong.items() if n > 1 or w not in copies}
    strange = set(re.findall(r"[abp]\d\d;", written)) - set(words)
    assert (wrong, strange) == ({}, set()), "\n".join([*play, written])


OUTSIDE = TEXT + "From another program."


class _Line:
    """The line of one page. ``stop`` closes it, at once or right behind a message."""

    def __init__(self, page):
        self.page, self.last, self.stopped = page, None, False
        self.behind = self.behind_text = None
        self.holds_text = False
        page.route_web_socket("**/api/together*", self._open)
        page.reload()
        page.wait_for_function("() => document.querySelector('.live-line')?.dataset.live")

    def _open(self, line):
        if self.stopped:
            return line.close(code=1001)
        self.last, server = line, line.connect_to_server()
        line.on_message(server.send)
        server.on_message(lambda message: self._pass_on(line, message))

    def _pass_on(self, line, message):
        if self.stopped or (self.holds_text and message[:2] == b"\x00\x01"):
            return  # the second: the text as it is, after a line was opened
        line.send(message)
        if self.behind and message[0] == SAVED and self.behind in message:
            self.stop()
        if self.behind_text and message[0] != SAVED and self.behind_text in message:
            self.stop()

    def stop(self):
        self.stopped = True
        self.last.close(code=1001)

    def wait_stopped(self):
        for _ in range(200):
            if self.stopped:
                return
            self.page.wait_for_timeout(100)
        raise AssertionError("that message never came")


def _while_the_line_stands(site, line):
    line.behind = version_of(OUTSIDE.encode()).encode()
    site.section.write_text(OUTSIDE)
    line.wait_stopped()


def _when_the_line_comes_back(site, line):
    line.stop()
    site.section.write_text(OUTSIDE)
    line.page.wait_for_timeout(4000)
    line.behind, line.stopped = version_of(OUTSIDE.encode()).encode(), False
    line.page.evaluate("() => window.dispatchEvent(new Event('online'))")
    line.wait_stopped()


@pytest.mark.parametrize("named", [_while_the_line_stands, _when_the_line_comes_back])
def test_a_version_whose_text_never_came_is_not_saved_over(site, named):
    # Arrange: the page heard of the version, and the line broke before the words
    ada = site.open("1")
    line = _Line(ada)
    named(site, line)
    write(ada, "Of Ada.")
    # Act
    ada.reload()
    _wait_for_ada(ada)
    ada.wait_for_timeout(2500)
    # Assert: with the words of Ada behind it, when the text had come
    assert site.section.read_text().startswith(OUTSIDE)


#: The words of Ada are in the text, or the page asks about them beside it.
OF_ADA = """() => document.querySelector('.kept-words-line:not([hidden])') ||
  document.querySelector('.editor-container .view-lines').textContent
    .replaceAll('\\u00a0', ' ').includes('Of Ada.')"""


def _wait_for_ada(page):
    page.wait_for_function(OF_ADA)


def _load(page):
    page.reload()
    _wait_for_ada(page)


def _go_away_and_back(page):
    """The list of sections may be folded away."""
    for name, words in (("methods", "Mice."), ("introduction", "Of Ada.")):
        item = page.locator(f".writer-section-item[data-path$='{name}.tex']")
        item.evaluate("item => item.click()")
        if name == "methods":
            wait_shown(page, words)
        else:
            _wait_for_ada(page)


@pytest.mark.parametrize("way", [_load, _go_away_and_back])
def test_words_of_a_shared_text_are_not_saved_over_another_program(site, way):
    # Arrange
    ada = site.open("1")
    _Line(ada).stop()
    write(ada, "Of Ada.")
    site.section.write_text(OUTSIDE)
    # Act
    way(ada)
    way(ada)
    ada.wait_for_timeout(4000)
    # Assert: Ada's are brought to it, or the page asks
    assert site.section.read_text() in (OUTSIDE, OUTSIDE + "Of Ada.", TEXT + "Of Ada.From another program.")


WITHOUT_THE_MARK = """() => {
  const kept = Object.keys(localStorage).filter((key) => key.startsWith("writer-unsaved:"));
  for (const key of kept) {
    const { sure, room, state, ...draft } = JSON.parse(localStorage[key]);
    localStorage.removeItem(key);
    localStorage[key.replace("\\\\n(shared)", "")] = JSON.stringify(draft);
  }
  return kept.length;
}"""


def test_shared_words_an_earlier_build_kept_are_asked_about_and_not_saved(site):
    # Arrange
    ada = site.open("1")
    _Line(ada).stop()
    write(ada, "Of Ada.")
    ada.goto(site.address + "no-such-page")
    kept = ada.evaluate(WITHOUT_THE_MARK)
    ada.goto(site.address + "?project=17")
    # Act
    wait_line(ada, "keepCopy")
    ada.wait_for_timeout(2500)
    # Assert
    assert (kept, site.section.read_text()) == (1, TEXT)


def _after_a_load(line):
    line.page.reload()


def _on_the_same_page(line):
    line.stopped = False
    line.page.evaluate("() => window.dispatchEvent(new Event('online'))")


@pytest.mark.parametrize("back", [_after_a_load, _on_the_same_page])
def test_text_whose_version_never_came_is_not_doubled(site, back):
    # Arrange: the words of the other program are here, the version they have is not
    ada = site.open("1")
    line = _Line(ada)
    line.behind_text = b"From another program."
    site.section.write_text(OUTSIDE)
    line.wait_stopped()
    write(ada, "Of Ada.")
    # Act
    back(line)
    _wait_for_ada(ada)
    ada.wait_for_timeout(4000)
    # Assert: the words of Ada are in the text, or the page asks about them
    written, seen = site.section.read_text(), shown(ada)
    found = [text.count("From another program.") for text in (written, seen)]
    asks = ada.locator(".kept-words-line").is_visible()
    assert (found, seen.count("Of Ada.") + asks) == ([1, 1], 1)


@pytest.mark.parametrize("pause", [0, 300, 1500])
def test_letters_the_room_has_are_not_doubled_when_the_line_breaks(site, pause):
    # Arrange: they arrived, the file does not have them yet, and Bob types on
    ada, bob = site.open("1"), site.open("2")
    line = _Line(ada)
    into_last_line(bob)
    bob.keyboard.press("Control+End")
    write(ada, "Of Ada.", delay=0)
    wait_shown(bob, "Of Ada.")
    line.stop()
    bob.keyboard.insert_text("Bob 1.")
    ada.wait_for_timeout(pause)
    # Act
    line.stopped = False
    ada.reload()
    bob.keyboard.insert_text("Bob 2.")
    wait_shown(ada, "Of Ada.")
    for _ in range(12):
        bob.keyboard.insert_text(".")
        bob.wait_for_timeout(400)
    wait_saved(bob)
    # Assert
    written = site.section.read_text()
    assert [written.count(words) for words in ("Of Ada.", "Bob 1.", "Bob 2.")] == [1, 1, 1]


LEAVES = """() => {
  const leaving = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(leaving);
  return leaving.defaultPrevented;
}"""


def test_a_line_that_is_just_back_does_not_count_as_open(site):
    # Arrange: typed without a line; it is back, and nothing was handed over yet
    ada = site.open("1")
    line = _Line(ada)
    line.stop()
    write(ada, "Of Ada.")
    line.stopped, line.holds_text = False, True
    # Act
    before = line.last
    ada.evaluate("() => window.dispatchEvent(new Event('online'))")
    for _ in range(100):
        if line.last is not before:
            break
        ada.wait_for_timeout(100)
    ada.wait_for_timeout(1000)
    # Assert
    assert (line.last is not before, ada.evaluate(LEAVES)) == (True, True)


class _KeptWords:
    """Words of Ada's last visit lie in her browser, and her page gets no line again.

    ``arrived``: the server had them all the same, and just its answers were lost.
    """

    def __init__(self, site, arrived):
        self.page, self.lines, self.cut, self.arrived = site.open("1"), 0, False, arrived
        self.silent = True
        self.page.route_web_socket("**/api/together*", self._line)
        self.page.reload()
        self.page.wait_for_function(LIVE)
        self.cut = True
        write(self.page, "Kept.")
        self.page.wait_for_timeout(1000)

    def _line(self, line):
        self.lines += 1
        if self.lines > 1:
            if not self.silent:
                line.connect_to_server()
            return  # else it opens, and nothing ever comes
        server = line.connect_to_server()
        line.on_message(
            lambda said: server.send(said) if self.arrived or not self.cut else None
        )
        server.on_message(lambda said: None if self.cut else line.send(said))

    def load(self):
        self.page.reload()
        wait_shown(self.page, "Introduction")


def test_the_question_about_kept_words_takes_no_newer_word_away(site):
    # Arrange
    kept = _KeptWords(site, arrived=False)
    kept.load()
    write(kept.page, "Newer.")
    # Act
    wait_line(kept.page, "compare")
    seen = "Newer." in shown(kept.page)
    choose(kept.page, "compare")
    choose(kept.page, "saveThis")
    kept.page.wait_for_timeout(4000)
    # Assert
    written = site.section.read_text()
    counts = written.count("Newer."), written.count("Kept.")
    assert (seen, *counts) == (True, 1, 1)


def test_a_line_that_comes_before_the_answer_brings_the_words_and_takes_the_question(site):
    # Arrange
    kept = _KeptWords(site, arrived=False)
    kept.load()
    write(kept.page, "Newer.")
    wait_line(kept.page, "compare")
    # Act
    kept.silent = False
    kept.page.wait_for_function(LIVE, timeout=60_000)
    kept.page.locator(".kept-words-line:visible").wait_for(state="hidden")
    wait_saved(kept.page)
    kept.page.wait_for_timeout(1500)
    # Assert
    written = site.section.read_text()
    assert (written.count("Newer."), written.count("Kept.")) == (1, 1)


@pytest.mark.parametrize("answer", ["saveThis", "keepBoth", "back"])
def test_an_older_own_copy_takes_no_word_of_others_away(site, answer):
    # Arrange: written without a line, and somebody else wrote since
    ada = site.open("1", script="window.WebSocket = class { close() {} };", joined=False)
    ada.route("**/api/file", lambda route: route.abort() if route.request.method == "POST" else route.continue_())
    write(ada, "Of Ada.")
    site.section.write_text(OUTSIDE)
    ada.wait_for_timeout(1000)
    ada.unroute("**/api/file")
    ada.reload()
    wait_line(ada, "compare")
    seen = "From another program." in shown(ada)
    # Act
    choose(ada, "compare")
    choose(ada, answer)
    ada.wait_for_timeout(3000)
    # Assert
    written = site.section.read_text()
    both = answer == "saveThis"
    assert (seen, "From another program." in written, "Of Ada." in written) == (True, True, both)


def test_who_may_only_read_now_loses_no_word_and_changes_nothing(site):
    # Arrange: written without a line; then the right to write went, and the file changed
    ada = site.open("1", script="window.WebSocket = class { close() {} };", joined=False)
    ada.route("**/api/file", lambda route: route.abort() if route.request.method == "POST" else route.continue_())
    write(ada, "Of Ada.")
    site.readers.write_text("1 3")
    site.section.write_text(OUTSIDE)
    ada.unroute("**/api/file")
    ada.evaluate("() => window.dispatchEvent(new Event('focus'))")
    wait_line(ada, "compare")
    # Act
    for page_choices in (["keepCopy"], ["compare", "saveThis"]):
        for choice in page_choices:
            choose(ada, choice)
        ada.wait_for_timeout(1500)
    # Assert
    files = [file.name for file in site.section.parent.glob("introduction*")]
    assert (site.section.read_text(), files, "Of Ada." in shown(ada)) == (
        OUTSIDE,
        [site.section.name],
        True,
    )


class _LettersOnTheWay(_KeptWords):
    """The line is back and the kept letters are on it, but nothing goes on from there yet."""

    def __init__(self, site):
        super().__init__(site, arrived=False)
        self.held, self.holds, self.came = [], True, False
        self.load()
        wait_line(self.page, "compare")
        self.silent = False
        for _ in range(600):
            if self.came:
                break
            self.page.wait_for_timeout(100)
        assert self.came, "the letters were never brought in"

    def _line(self, line):
        if self.lines == 0 or self.silent:
            return super()._line(line)
        self.lines += 1
        server = line.connect_to_server()
        line.on_message(lambda said: self._from_page(server, said))
        server.on_message(lambda said: self._from_server(line, said))

    def _from_page(self, server, said):
        self.came = self.came or b"Kept." in said
        self._pass_on(server, said, self.came)

    def _from_server(self, line, said):
        """Without the word that all is saved, the shared text is not shown."""
        self._pass_on(line, said, said[0] == SAVED)

    def _pass_on(self, to, said, waits):
        if self.holds and waits:
            self.held.append((to, said))
        else:
            to.send(said)

    def go_on(self):
        self.holds = False
        for to, said in self.held:
            to.send(said)


KEPT_HERE = "() => Object.values(localStorage).join(' ')"


@pytest.mark.parametrize("answer", ["back", "saveThis"])
def test_words_typed_while_the_kept_ones_are_on_the_way_are_there_once(site, answer):
    # Arrange
    kept = _LettersOnTheWay(site)
    choose(kept.page, "compare")
    kept.page.locator(".compare-texts .modified .view-line", has_text="Kept.").click()
    kept.page.keyboard.press("End")
    kept.page.keyboard.type(" Inside.")
    # Act
    choose(kept.page.locator(".compare-texts"), answer)
    kept.page.wait_for_timeout(1000)
    kept.go_on()
    kept.page.wait_for_function(LIVE, timeout=60_000)
    kept.page.wait_for_timeout(4000)
    # Assert
    written = site.section.read_text()
    inside = "Inside." in written + kept.page.evaluate(KEPT_HERE)
    assert (written.count("Kept."), written.count("Inside.") < 2, inside) == (1, True, True)


def test_kept_words_come_once_when_somebody_writes_at_their_place(site):
    # Arrange: Bob writes there while the kept words are on the way
    kept, bob = _LettersOnTheWay(site), site.open("2")
    choose(kept.page, "compare")
    line = kept.page.locator(".compare-texts .modified .view-line", has_text="Kept.")
    line.click()
    kept.page.keyboard.press("End")
    kept.page.keyboard.type(" Inside.")
    write(bob, " Bob.")
    wait_saved(bob)
    # Act
    choose(kept.page.locator(".compare-texts"), "saveThis")
    kept.page.wait_for_timeout(1000)
    kept.go_on()
    kept.page.wait_for_function(LIVE, timeout=60_000)
    kept.page.wait_for_timeout(4000)
    # Assert
    written = site.section.read_text()
    assert [written.count(word) for word in ("Kept.", "Inside.", "Bob.")] == [1, 1, 1], written


def test_nobody_is_asked_about_kept_words_that_arrived(site):
    # Arrange: somebody else changes another line meanwhile
    kept, bob = _KeptWords(site, arrived=True), site.open("2")
    wait_shown(bob, "Kept.")
    bob.locator(".editor-container .view-line").first.click(force=True)
    bob.keyboard.press("Control+Home")
    bob.keyboard.press("End")
    bob.keyboard.insert_text(" Bob.")
    wait_saved(bob)
    # Act
    kept.load()
    wait_shown(kept.page, "Bob.")
    kept.page.wait_for_timeout(12_000)
    # Assert
    asked = kept.page.locator(".changed-file-line.needs-choice").is_visible()
    assert (asked, site.section.read_text().count("Kept.")) == (False, 1)
