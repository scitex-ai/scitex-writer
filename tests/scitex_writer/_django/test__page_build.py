"""Which build of the page the server has: an open page compares it with its own."""

import json
import re

import pytest

pytest.importorskip("django")

from django.test import RequestFactory  # noqa: E402

from scitex_writer._django import _page_build, views  # noqa: E402
from scitex_writer._django.handlers import HANDLERS  # noqa: E402
from scitex_writer._django.handlers.files import handle_file  # noqa: E402
from scitex_writer._django.services import ProjectState  # noqa: E402

SECTION = "01_manuscript/contents/introduction.tex"


@pytest.fixture
def workspace(tmp_path):
    section = tmp_path / SECTION
    section.parent.mkdir(parents=True)
    section.write_text("Mice.")
    return tmp_path


def test_another_build_has_another_name(tmp_path):
    # Arrange
    entry = tmp_path / "index.js"
    entry.write_text('import("./index-one.js")')
    before = _page_build.name_of_build(entry)
    # Act
    entry.write_text('import("./index-another.js")')
    # Assert
    assert _page_build.name_of_build(entry) != before


def test_answers_of_another_form_have_another_name(tmp_path):
    # Arrange
    entry = tmp_path / "index.js"
    entry.write_text('import("./index-one.js")')
    before = _page_build.name_of_build(entry, answers=1)
    # Act
    after = _page_build.name_of_build(entry, answers=2)
    # Assert
    assert after != before


def test_without_a_built_page_there_is_no_name(tmp_path):
    # Arrange
    entry = tmp_path / "index.js"
    # Act
    name = _page_build.name_of_build(entry)
    # Assert
    assert name == ""


def test_the_page_says_its_own_build(workspace):
    # Arrange
    request = RequestFactory().get("/", {"working_dir": str(workspace)})
    # Act
    page = views.editor_page(request).content.decode()
    # Assert
    assert re.search(r'data-build="(.*?)"', page)[1] == _page_build.name_of_build()


def test_the_answer_to_an_open_page_has_the_build_of_now(workspace):
    # Arrange
    sign = {"hold": "look", "holder": "a" * 24, "hold_on": SECTION}
    request = RequestFactory().post(
        "/api/file", json.dumps(sign), content_type="application/json"
    )
    # Act
    answer = json.loads(handle_file(request, ProjectState(workspace)).content)
    # Assert
    assert answer["build"] == _page_build.name_of_build() != ""


#: What an open page relies on while it reads, saves and says that it is there.
#: Has this changed? Then raise ``_page_build.ANSWERS`` and write both down here,
#: unless something was only added: an open page does not mind that.
FORM = {
    "read": ["content", "path", "version"],
    "save": ["success", "version"],
    "sign": ["build", "hold", "success", "version"],
    "addresses": [
        "api/approvals",
        "api/comments",
        "api/compile",
        "api/compile/status",
        "api/file",
        "api/history",
        "api/kept-text",
        "api/pdf",
        "api/preview",
        "api/sections",
        "api/together",
    ],
}
ANSWERS_OF_THIS_FORM = 1


def _fields(response):
    return set(json.loads(response.content))


def test_a_change_of_the_answers_raises_their_number(workspace):
    # Arrange
    project = ProjectState(workspace)
    ask = RequestFactory()

    def post(body):
        sent = ask.post("/api/file", json.dumps(body), content_type="application/json")
        return _fields(handle_file(sent, project))

    read = handle_file(ask.get("/api/file", {"path": SECTION}), project)
    version = json.loads(read.content)["version"]
    # Act
    has = {
        "read": _fields(read),
        "save": post({"path": SECTION, "content": "Rats.", "version": version}),
        "sign": post({"hold": "look", "holder": "a" * 24, "hold_on": SECTION}),
        "addresses": set(HANDLERS),
    }
    gone = {name: sorted(set(FORM[name]) - has[name]) for name in FORM}
    # Assert
    assert (gone, _page_build.ANSWERS) == (dict.fromkeys(FORM, []), ANSWERS_OF_THIS_FORM)
