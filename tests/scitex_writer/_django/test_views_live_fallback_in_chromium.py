"""The real editor reopens its file after a terminal shared connection close."""

from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect

from scitex_writer._together._door import BROKEN

from .test_views_live_editing_in_chromium import LIVE, SECTION, site  # noqa: F401
from .test_views_two_editors_in_chromium import (  # noqa: F401
    browser,
    into_last_line,
    shown,
    wait_file,
    wait_shown,
    write,
)


def _after_failed_reads(
    site, fail_count, *, hold_first=False, fail_methods=False, denied=False
):
    page = site.open("1")
    lines = []
    file_reads = []
    paused = []
    cut = False

    def connect(line):
        server = line.connect_to_server()
        lines.append(line)
        line.on_message(lambda message: None if cut else server.send(message))

    def read_file(route):
        request = route.request
        path = parse_qs(urlsplit(request.url).query).get("path")
        if (
            cut
            and request.method == "GET"
            and fail_methods
            and path == [SECTION.replace("introduction.tex", "methods.tex")]
        ):
            return route.abort("failed")
        if cut and request.method == "GET" and path == [SECTION]:
            file_reads.append(request.url)
            if denied:
                return route.fulfill(status=403, json={"error": "Access denied"})
            if hold_first and len(file_reads) == 1:
                paused.append(route)
                return
            if len(file_reads) <= fail_count:
                return route.abort("failed")
        return route.continue_()

    page.route_web_socket("**/api/together?*", connect)
    page.route("**/api/file?*", read_file)
    page.add_init_script("""(() => {
        const Socket = window.WebSocket;
        window.sharedWireClosed = false;
        window.WebSocket = class extends Socket {
            constructor(address, ...args) {
                super(address, ...args);
                if (String(address).includes("/api/together?"))
                    this.addEventListener("close", () => { window.sharedWireClosed = true; });
            }
        };
    })();""")
    page.reload()
    page.wait_for_function(LIVE)
    cut = True
    write(page, "Held during the close.")
    return page, lines[0], file_reads, paused


def _can_edit(page):
    expect(
        page.locator(".editor-container .monaco-editor textarea").last
    ).to_be_editable(timeout=4_000)


def _asked_about_kept_words(page):
    """The question stands above the text and moves it down: click only after that."""
    page.locator('.changed-file-line [data-choice="compare"]').wait_for()


def test_terminal_close_retries_one_failed_file_read(site):
    # Arrange
    page, old_socket, reads, _ = _after_failed_reads(site, 1)

    # Act
    with page.expect_response(
        lambda response: (
            response.ok
            and response.request.method == "GET"
            and parse_qs(urlsplit(response.url).query).get("path") == [SECTION]
        ),
        timeout=5_000,
    ):
        old_socket.close(code=BROKEN)
    _can_edit(page)
    _asked_about_kept_words(page)
    write(page, "Wrote after retry.")
    saved = wait_file(page, site.section, lambda text: "Wrote after retry." in text)
    pending = page.evaluate(
        """() => Object.keys(localStorage).some(key => key.startsWith("writer-unsaved:")
             && JSON.parse(localStorage[key]).text.includes("Held during the close."))"""
    )

    # Assert
    assert (
        len(reads) >= 2,
        "Wrote after retry." in saved,
        pending or "Held during the close." in saved,
    ) == (True, True, True)


def test_terminal_close_offers_retry_after_repeated_file_read_failures(site):
    # Arrange
    page, old_socket, reads, _ = _after_failed_reads(site, 2)

    # Act
    old_socket.close(code=BROKEN)
    retry = page.locator('[data-choice="retryOpen"]')
    retry.click(timeout=5_000)
    expect(retry).to_be_hidden(timeout=5_000)
    _can_edit(page)
    _asked_about_kept_words(page)
    write(page, "Wrote after choosing retry.")
    saved = wait_file(
        page, site.section, lambda text: "Wrote after choosing retry." in text
    )

    # Assert
    assert (len(reads) >= 3, "Wrote after choosing retry." in saved) == (True, True)


def test_an_empty_document_keeps_the_fallback_locked_and_retry_available(site):
    # Arrange
    page, old_socket, _, _ = _after_failed_reads(site, 2)
    old_socket.close(code=BROKEN)
    retry = page.locator('[data-choice="retryOpen"]')
    expect(retry).to_be_visible(timeout=5_000)

    # Act
    with page.expect_response(
        lambda response: (
            response.ok
            and "/api/sections?" in response.url
            and "doc_type=supplementary" in response.url
        ),
        timeout=5_000,
    ) as listing:
        document = page.locator("#doc-type-select")
        document.select_option("supplementary")
    into_last_line(page)
    page.keyboard.press("End")
    page.keyboard.insert_text("No file for this text.")
    page.evaluate("() => new Promise(resolve => requestAnimationFrame(resolve))")
    refused = "No file for this text." not in shown(page)
    expect(document).to_have_value("manuscript", timeout=5_000)
    expect(page.locator("#section-tabs select")).to_have_value(SECTION, timeout=5_000)
    retry.click(timeout=5_000)
    expect(retry).to_be_hidden(timeout=5_000)
    _can_edit(page)

    # Assert
    assert (
        listing.value.json()["sections"],
        refused,
        "Introduction" in shown(page),
    ) == (
        [],
        True,
        True,
    )


def test_manual_retry_shows_a_pending_shared_draft_without_waiting(site):
    # Arrange
    page, old_socket, _, paused = _after_failed_reads(site, 2, hold_first=True)
    with page.expect_request(
        lambda request: (
            request.method == "GET"
            and parse_qs(urlsplit(request.url).query).get("path") == [SECTION]
        ),
        timeout=5_000,
    ):
        old_socket.close(code=BROKEN)
    into_last_line(page)
    page.keyboard.press("End")
    page.keyboard.insert_text(" Typed while reopening.")
    wait_shown(page, "Typed while reopening.")
    paused[0].abort("failed")

    # Act
    retry = page.locator('[data-choice="retryOpen"]')
    retry.click(timeout=5_000)
    expect(retry).to_be_hidden(timeout=5_000)
    keep = page.locator('.kept-words-line [data-choice="keepCopy"]')
    expect(keep).to_be_visible(timeout=2_500)
    pending = page.evaluate(
        """() => Object.keys(localStorage).filter(key => key.startsWith("writer-unsaved:"))
           .map(key => JSON.parse(localStorage[key]).text).join("\\n")"""
    )

    # Assert
    retained = shown(page) + pending
    assert (
        "Held during the close." in retained,
        "Typed while reopening." in retained,
    ) == (True, True)


def test_refused_reopening_explains_the_lock_without_offering_retry(site):
    # Arrange
    page, old_socket, reads, _ = _after_failed_reads(site, 0, denied=True)

    # Act
    old_socket.close(code=BROKEN)
    explanation = page.get_by_text("Check your sign-in and access.", exact=False)
    expect(explanation).to_be_visible(timeout=5_000)

    # Assert
    assert (len(reads), page.locator('[data-choice="retryOpen"]').is_visible()) == (
        1,
        False,
    )


def test_a_failed_navigation_keeps_the_open_sections_retry(site):
    # Arrange
    page, old_socket, _, _ = _after_failed_reads(site, 2, fail_methods=True)
    old_socket.close(code=BROKEN)
    retry = page.locator('[data-choice="retryOpen"]')
    expect(retry).to_be_visible(timeout=5_000)

    # Act
    with page.expect_event(
        "requestfailed",
        predicate=lambda request: (
            "methods.tex" in request.url and request.method == "GET"
        ),
        timeout=5_000,
    ):
        page.locator("#section-tabs select").select_option(
            value=SECTION.replace("introduction.tex", "methods.tex")
        )
    retry.click(timeout=5_000)
    expect(retry).to_be_hidden(timeout=5_000)
    _can_edit(page)

    # Assert
    assert "Introduction" in shown(page)


def test_a_close_during_failed_navigation_still_offers_retry(site):
    # Arrange
    page, old_socket, _, _ = _after_failed_reads(site, 0)
    destination = SECTION.replace("introduction.tex", "methods.tex")
    paused = []

    def hold_destination(route):
        request = route.request
        path = parse_qs(urlsplit(request.url).query).get("path")
        if request.method == "GET" and path == [destination]:
            paused.append(route)
        else:
            route.fallback()

    page.route("**/api/file?*", hold_destination)
    with page.expect_request(
        lambda request: (
            request.method == "GET"
            and parse_qs(urlsplit(request.url).query).get("path") == [destination]
        ),
        timeout=10_000,
    ):
        page.locator("#section-tabs select").select_option(value=destination)

    # Act
    old_socket.close(code=BROKEN)
    page.wait_for_function("() => window.sharedWireClosed", timeout=5_000)
    paused[0].abort("failed")
    retry = page.locator('[data-choice="retryOpen"]')
    retry.click(timeout=5_000)
    expect(retry).to_be_hidden(timeout=5_000)
    _can_edit(page)

    # Assert
    assert "Introduction" in shown(page)


def test_a_draft_that_outgrows_storage_stays_visible_during_reopening(site):
    # Arrange
    page, old_socket, _, paused = _after_failed_reads(site, 2, hold_first=True)
    with page.expect_request(
        lambda request: (
            request.method == "GET"
            and parse_qs(urlsplit(request.url).query).get("path") == [SECTION]
        ),
        timeout=5_000,
    ):
        old_socket.close(code=BROKEN)
    page.evaluate("""() => {
        const store = Storage.prototype.setItem;
        Storage.prototype.setItem = function(key, value) {
            if (key.startsWith("writer-unsaved:")) {
                throw new DOMException("Test quota reached", "QuotaExceededError");
            }
            return store.call(this, key, value);
        };
    }""")
    into_last_line(page)
    page.keyboard.press("End")
    page.keyboard.insert_text("Only on this screen.")
    wait_shown(page, "Only on this screen.")

    # Act
    with page.expect_response(
        lambda response: (
            response.ok
            and response.request.method == "GET"
            and parse_qs(urlsplit(response.url).query).get("path") == [SECTION]
        ),
        timeout=5_000,
    ):
        paused[0].continue_()

    expect(
        page.get_by_text("Your text could not be saved,", exact=False)
    ).to_be_visible(timeout=5_000)

    # Assert
    assert (
        "Only on this screen." in shown(page),
        page.locator("#save-status").inner_text(),
    ) == (True, "Not saved")
