"""Exercise the article page in Chromium: open, edit, save, refusal, conflict, hostile text.

Run explicitly with the project's Python environment:

    python check_writer_article_browser.py --chromium PATH --pictures DIR

A small neutral application is served on a free local port. No user project,
database, compiler or network is used.
"""

from __future__ import annotations

import argparse
import copy
import os
import tempfile
import threading
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, make_server

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "scitex_writer._django.settings")

import django

django.setup()

import test_article_page as site  # noqa: E402
from django.contrib.staticfiles.handlers import StaticFilesHandler  # noqa: E402
from django.core.wsgi import get_wsgi_application  # noqa: E402
from django.test import override_settings  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

from scitex_writer import article  # noqa: E402
from scitex_writer.article._save import SAVE_SCHEMA_ID, removed_claims  # noqa: E402

HOSTILE = '<img src=x onerror="window.hacked=1"><script>window.hacked=1</script>'


class App:
    """Keeps every version; refuses the number 9.99, as an application would."""

    def __init__(self):
        first = site.sample()
        first["title"] += HOSTILE
        first["sections"][0]["heading"] += HOSTILE
        first["sections"][1]["body"] += f"\n\n{HOSTILE}"
        # A special space, and a number so long that a careless pattern never ends.
        first["sections"][1]["body"] += "\n\n10\u00a0km " + "1億" * 5000
        first["claims"][-1]["label"] = HOSTILE
        first["sections"][1]["body"] += "\n\nBuilding[F02] grew."  # evidence of a word
        self.versions, self.mode, self.can_edit = [first], "", True
        self.sent = []

    @property
    def bundle(self):
        return self.versions[-1]

    def open(self, project, user, bundle_id):
        if bundle_id != "b1":
            return None
        return article.OpenBundle(self.bundle, f"v{len(self.versions)}", self.can_edit)

    def save(self, project, user, request):
        base = {"schema": SAVE_SCHEMA_ID}
        self.sent.append([change["item"] for change in request["changes"]])
        if self.mode == "crash":
            raise RuntimeError("password in /srv/secret")
        current = f"v{len(self.versions)}"
        if request["base_version"] != current:
            reason = f"Somebody saved {current} meanwhile. {HOSTILE}"
            return {
                **base,
                "kind": "conflict",
                "current_version": current,
                "reason": reason,
            }
        bad = [
            {
                "item": c["item"],
                "token": "9.99",
                "reason": f"No source has 9.99. {HOSTILE}",
            }
            for c in request["changes"]
            if "9.99" in c["text"]
        ]
        if bad:
            return {**base, "kind": "refused", "problems": bad}
        gone = removed_claims(self.bundle, request["changes"])
        self.write(request["changes"])
        version = f"v{len(self.versions)}"
        gone = ["F01"] if self.mode == "differ" else gone
        return {**base, "kind": "saved", "version": version, "removed_claims": gone}

    def write(self, changes):
        new = copy.deepcopy(self.bundle)
        for change in changes:
            place = change["item"]
            if place == "lead":
                new["lead"] = change["text"]
            else:
                new["sections"][int(place.split("/")[1])]["body"] = change["text"]
        self.versions.append(new)


class Quiet(WSGIRequestHandler):
    def log_message(self, *args):
        pass


def serve():
    server = make_server(
        "127.0.0.1", 0, StaticFilesHandler(get_wsgi_application()), handler_class=Quiet
    )
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class Page:
    """The page as a user has it in front of them."""

    def __init__(self, browser, address, pictures, theme):
        self.page = browser.new_page(
            viewport={"width": 1280, "height": 900},
            locale="en-US",
            extra_http_headers={"Test-User": "ann"},
        )
        self.page.add_init_script(
            "for (const key of ['stx-theme', 'scitex-theme-preference'])"
            f" localStorage.setItem(key, '{theme}');"
        )
        self.errors, self.address, self.pictures = [], address, pictures
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))

    def open(self, bundle="b1"):
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.page.goto(f"{self.address}/writer/article/?source=app&bundle={bundle}")
        self.page.wait_for_selector('#article[aria-busy="false"]')

    def text(self, index):
        return self.page.locator(".article-item > .article-text").nth(index)

    def type_at_end(self, index, words):
        self.text(index).click()
        self.page.keyboard.press("Control+End")
        self.page.keyboard.type(words)

    def save(self, expect):
        self.page.locator("#article-save").click()
        self.page.wait_for_function(
            "words => document.getElementById('article-message').innerText.includes(words)",
            arg=expect,
            timeout=10000,
        )

    def style(self, element, name):
        return element.evaluate(
            "(e, name) => getComputedStyle(e).getPropertyValue(name)", name
        )

    @property
    def message(self):
        return self.page.locator("#article-message").inner_text()

    def picture(self, name):
        if self.pictures:
            self.page.screenshot(path=str(self.pictures / f"{name}.png"))


def check_open(ui, app):
    ui.open()
    assert app.bundle["title"] == ui.page.locator("#article-title").inner_text()
    assert HOSTILE in ui.text(2).inner_text()
    chips = ui.page.locator(".article-number")
    assert chips.count() > 0 and chips.first.get_attribute("contenteditable") == "false"
    assert "{{" not in ui.page.locator("#article").inner_text()
    assert ui.page.locator(".article-number", has_text="Table T1").count() == 1
    assert ui.style(chips.first, "border-top-width") == "1px"
    assert "Buildingsource grew." in ui.text(2).inner_text()
    assert "[F0" not in ui.page.locator("#article").inner_text()
    assert ui.page.locator("#article-save").is_disabled()
    ui.picture("1_open")


def check_edit_and_save(ui, app):
    before = app.bundle["sections"][0]["body"]
    ui.type_at_end(1, " More words.")
    assert ui.page.locator(".article-item[data-changed]").count() == 1
    changed = ui.page.locator(".article-item[data-changed] > .article-text")
    assert ui.style(changed, "border-left-width") == "4px"
    ui.picture("2_changed")
    ui.save("Saved as version v2")
    assert app.bundle["sections"][0]["body"] == before + " More words."
    assert app.sent == [["sections/0"]]  # the text with the special space stays out
    assert app.bundle["sections"][1] == app.versions[0]["sections"][1]
    assert ui.page.locator("#article-save").is_disabled()


def check_line_break_and_paste(ui, app):
    before = app.bundle["lead"]
    ui.text(0).click()
    ui.page.keyboard.press("Control+End")
    ui.page.keyboard.press("Enter")
    ui.page.evaluate(
        """words => { const data = new DataTransfer(); data.setData("text/plain", words);
        data.setData("text/html", "<b onclick=1>x</b>");
        document.activeElement.dispatchEvent(new ClipboardEvent("paste",
          {clipboardData: data, bubbles: true, cancelable: true})); }""",
        "again {{claim:F01}} <b>x</b>",
    )
    chips = ui.text(0).locator(".article-number")
    assert ui.text(0).locator("b").count() == 0 and chips.count() >= 2
    ui.save("Saved as version v3")
    assert app.bundle["lead"] == before + "\nagain {{claim:F01}} <b>x</b>"


def check_japanese_input(ui, app):
    """Kana, converted to kanji and accepted, beside a number: nothing twice, chips kept."""
    count, before = len(app.versions), app.bundle["lead"]
    chips = ui.text(0).locator(".article-number").count()
    ui.text(0).click()
    ui.page.keyboard.press("Control+End")
    ime = ui.page.context.new_cdp_session(ui.page)
    for typed in ("ぞ", "ぞう", "ぞうか", "増加"):
        ime.send(
            "Input.imeSetComposition",
            {"text": typed, "selectionStart": len(typed), "selectionEnd": len(typed)},
        )
    ime.send("Input.insertText", {"text": "増加"})
    ime.send("Input.insertText", {"text": "した。"})
    assert ui.text(0).locator(".article-number").count() == chips
    ui.save(f"Saved as version v{count + 1}")
    assert app.bundle["lead"] == before + "増加した。"


def check_refusal(ui, app):
    ui.type_at_end(1, " Now 9.99.")
    ui.save("Not saved")
    problem = ui.page.locator(".article-item[data-problem] .article-problems")
    assert problem.inner_text().startswith("No source has 9.99.")
    assert ui.text(1).inner_text().endswith("Now 9.99.") and len(app.versions) == 4
    ui.picture("3_refused")
    for _ in " Now 9.99.":
        ui.page.keyboard.press("Backspace")
    ui.text(1).click()
    ui.page.keyboard.press("Control+End")
    for _ in " Now 9.99.":
        ui.page.keyboard.press("Backspace")


def check_removed_number(ui, app):
    ui.open()
    ui.text(1).locator(".article-number").last.evaluate(
        "chip => { const field = chip.parentElement; chip.remove();"
        " field.dispatchEvent(new InputEvent('input')); }"
    )
    ui.save("would no longer be in the article")
    assert len(app.versions) == 4
    ui.picture("4_asked")
    ui.page.get_by_role("button", name="Go back").click()
    assert not ui.page.locator("#article-message").is_visible()
    ui.save("would no longer be in the article")
    ui.page.get_by_role("button", name="Save without them").click()
    ui.page.wait_for_function(
        "document.getElementById('article-message').innerText.includes('version v5')"
    )
    assert "with their evidence" in ui.message
    assert "{{claim:X99}}" not in app.bundle["sections"][0]["body"]


def check_conflict(ui, app):
    ui.open()
    ui.type_at_end(1, " My words.")
    app.write([{"item": "sections/0", "text": "Somebody else's words."}])
    ui.save("Your text is still here")
    ui.page.wait_for_selector(".article-now")
    assert ui.text(1).inner_text().endswith("My words.")
    assert "Somebody else's words." in ui.page.locator(".article-now").inner_text()
    assert app.bundle["sections"][0]["body"] == "Somebody else's words."
    ui.picture("5_conflict")
    ui.page.get_by_role("button", name="Continue from the current version").click()
    assert ui.text(1).inner_text().strip() == "Somebody else's words."


def check_application_error(ui, app):
    ui.type_at_end(1, " Kept.")
    app.mode = "crash"
    ui.save("It is not known whether this was saved")
    assert ui.text(1).inner_text().endswith("Kept.") and "secret" not in ui.message
    ui.picture("6_unknown")


def check_different_removed_list(ui, app):
    app.mode = "differ"
    ui.save("The article was saved. But")
    assert "none" in ui.message
    ui.picture("7_differ")
    app.mode = ""


def check_without_a_lead(ui, app):
    """The lead is optional: many applications have none."""
    kept = app.versions[-1].pop("lead")
    ui.open()
    assert ui.page.locator(".article-item").count() == len(app.bundle["sections"])
    assert not ui.page.locator("#article-message").is_visible()
    app.versions[-1]["lead"] = kept


def check_read_only(ui, app):
    app.can_edit = False
    ui.open()
    assert "read only" in ui.page.locator("#article-about").inner_text()
    assert ui.page.locator("[contenteditable=true]").count() == 0
    assert not ui.page.locator("#article-save").is_visible()


CHECKS = [
    check_open,
    check_edit_and_save,
    check_line_break_and_paste,
    check_japanese_input,
    check_refusal,
    check_removed_number,
    check_conflict,
    check_application_error,
    check_different_removed_list,
    check_without_a_lead,
    check_read_only,
]


def main():
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument(
        "--chromium", help="Chromium executable (default: Playwright's)"
    )
    options.add_argument("--theme", default="light", choices=["light", "dark"])
    options.add_argument("--pictures", type=Path, help="Folder for screenshots")
    given = options.parse_args()
    if given.pictures:
        given.pictures.mkdir(parents=True, exist_ok=True)
    app = site.APP.now = App()
    with (
        tempfile.TemporaryDirectory() as root,
        tempfile.TemporaryDirectory() as packages,
        site.installed(Path(packages)),
        override_settings(
            SCITEX_APP_MODE="hub",
            ROOT_URLCONF="test_article_page",
            ALLOWED_HOSTS=["127.0.0.1"],
            MIDDLEWARE=["test_article_page.Identity"],
            LOGIN_URL="/login/",
            SCITEX_PROJECT_PROVIDER="test_article_page.projects",
            SCITEX_PROJECT_STORAGE=site.Storage(Path(root)),
        ),
        sync_playwright() as playwright,
    ):
        server = serve()
        browser = playwright.chromium.launch(executable_path=given.chromium)
        address = f"http://127.0.0.1:{server.server_port}"
        ui = Page(browser, address, given.pictures, given.theme)
        for check in CHECKS:
            check(ui, app)
            assert ui.page.evaluate("window.hacked") is None, "hostile text ran"
            assert ui.page.locator("#article img, #article script").count() == 0
            print("PASS", check.__name__, flush=True)
        ours = [error for error in ui.errors if "article" in error]
        assert not ours, ours
        print("other page errors:", ui.errors)
        browser.close()
        server.shutdown()


if __name__ == "__main__":
    main()
