"""Two editors on one file: a save never overwrites what it has not seen.

Real workspaces and real requests to the handlers; no mocks.
"""

from __future__ import annotations

import fcntl
import json
import os
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

pytest.importorskip("django")

from django.test import RequestFactory, override_settings
from django.utils import translation
from django.utils.crypto import salted_hmac
from scitex_sdk import host
from scitex_sdk.file_versions import file_version
from scitex_sdk.testing.saving import assert_second_save_is_refused

from scitex_writer._django import _saving, views
from scitex_writer._django._person_names import names_of  # noqa: E402
from scitex_writer._django.handlers.files import handle_file, handle_sections
from scitex_writer._django.services import ProjectState

CONTENTS = "01_manuscript/contents"
SECTION = f"{CONTENTS}/introduction.tex"


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path.resolve() / "project" / ".scitex" / "writer"
    (root / CONTENTS).mkdir(parents=True)
    (root / SECTION).write_bytes(b"First line\r\nSecond line\r\n")
    return root


def read(workspace, path=SECTION):
    request = RequestFactory().get("/", {"path": path})
    return json.loads(handle_file(request, ProjectState(workspace)).content)


def save(workspace, content, path=SECTION, **version):
    body = {"path": path, "content": content, **version}
    request = RequestFactory().post(
        "/", json.dumps(body), content_type="application/json"
    )
    return handle_file(request, ProjectState(workspace))


def answer(response):
    return json.loads(response.content)


@contextmanager
def locked(folder):
    """Somebody else is saving in ``folder``."""
    opened = os.open(folder, os.O_RDONLY)
    try:
        fcntl.flock(opened, fcntl.LOCK_EX)
        yield
    finally:
        os.close(opened)


def test_the_second_of_two_editors_is_refused(workspace):
    # Arrange
    stored = workspace / SECTION
    # Act
    assert_second_save_is_refused(
        open_file=lambda: read(workspace),
        save=lambda opened, text: save(workspace, text, version=opened["version"]),
        stored=stored,
    )
    # Assert
    assert stored.read_text() == "the first person's text"


def test_the_version_is_of_the_bytes_on_disk(workspace):
    # Arrange
    stored = (workspace / SECTION).read_bytes()
    # Act
    opened = read(workspace)
    # Assert
    assert opened["version"] == file_version(stored)


def test_a_file_with_windows_line_ends_can_be_saved(workspace):
    # Arrange
    opened = read(workspace)
    # Act
    response = save(workspace, opened["content"] + "x", version=opened["version"])
    # Assert
    assert response.status_code == 200


def test_quick_saves_of_one_editor_follow_each_other(workspace):
    # Arrange
    version = read(workspace)["version"]
    # Act
    for text in ("a", "ab", "abc"):
        version = answer(save(workspace, text, version=version))["version"]
    # Assert
    assert (workspace / SECTION).read_text() == "abc"


def test_a_change_by_another_program_is_noticed(workspace):
    # Arrange
    opened = read(workspace)
    (workspace / SECTION).write_text("written by a program")
    # Act
    response = save(workspace, "mine", version=opened["version"])
    # Assert
    assert answer(response)["code"] == "file_changed"


def test_the_refusal_names_the_file_as_the_page_did(workspace):
    # Arrange
    outdated = file_version(b"an older text")
    # Act
    response = save(workspace, "mine", version=outdated)
    # Assert
    assert answer(response)["path"] == SECTION


def test_a_deleted_file_is_not_made_again(workspace):
    # Arrange
    opened = read(workspace)
    (workspace / SECTION).unlink()
    # Act
    response = save(workspace, "mine", version=opened["version"])
    # Assert
    assert (response.status_code, (workspace / SECTION).exists()) == (409, False)


def test_a_copy_does_not_take_a_taken_name(workspace):
    # Arrange
    before = (workspace / SECTION).read_bytes()
    # Act
    save(workspace, "mine", version="none")
    # Assert
    assert (workspace / SECTION).read_bytes() == before


def test_a_copy_is_saved_under_a_free_name(workspace):
    # Arrange
    copy = f"{CONTENTS}/introduction (2).tex"
    # Act
    save(workspace, "mine", path=copy, version="none")
    # Assert
    assert (workspace / copy).read_text() == "mine"


def test_a_save_without_a_version_replaces_nothing(workspace):
    # Arrange
    before = (workspace / SECTION).read_bytes()
    # Act
    save(workspace, "from an old page")
    # Assert
    assert (workspace / SECTION).read_bytes() == before


def test_a_save_without_a_version_is_refused_as_a_changed_file(workspace):
    # Arrange
    text = "from a program that did not read the file"
    # Act
    response = save(workspace, text)
    # Assert
    assert (response.status_code, answer(response)["code"]) == (409, "file_changed")


def test_the_refusal_of_a_save_without_a_version_says_what_to_do(workspace):
    # Arrange
    text = "from a program that did not read the file"
    # Act
    response = save(workspace, text)
    # Assert
    assert "Read the file again" in answer(response)["error"]


def test_a_save_without_a_version_can_make_a_new_file(workspace):
    # Arrange
    new = f"{CONTENTS}/methods.tex"
    # Act
    response = save(workspace, "new text", path=new)
    # Assert
    assert answer(response)["version"] == file_version(b"new text")


def test_a_program_that_read_the_file_can_save_it(workspace):
    # Arrange
    version = read(workspace)["version"]
    # Act
    save(workspace, "from an agent", version=version)
    # Assert
    assert (workspace / SECTION).read_text() == "from an agent"


def test_a_save_without_a_version_is_noted(workspace):
    # Arrange
    _saving._said_without_version = False
    # Act
    save(workspace, "from an old page")
    # Assert
    assert _saving._said_without_version


@pytest.mark.parametrize("version", ["", 7, ["none"]])
def test_what_is_no_version_is_a_bad_request(workspace, version):
    # Arrange
    text = "mine"
    # Act
    response = save(workspace, text, version=version)
    # Assert
    assert response.status_code == 400


def test_a_busy_folder_is_answered_with_busy(workspace):
    # Arrange
    version = read(workspace)["version"]
    # Act
    with locked(workspace / CONTENTS):
        response = save(workspace, "mine", version=version)
    # Assert
    assert (response.status_code, answer(response)["code"]) == (503, "file_busy")


@pytest.fixture
def closed_runtime(workspace):
    """The folder of the Writer's own notes is there, and closed to this account."""
    folder = workspace / "runtime"
    folder.mkdir(exist_ok=True)
    folder.chmod(0)
    yield workspace
    folder.chmod(0o755)


@pytest.mark.parametrize(
    "language, words", [("en", "Ask whoever owns the paper"), ("ja", "論文の持ち主に")]
)
def test_a_closed_runtime_folder_is_answered_with_what_to_do(
    closed_runtime, language, words
):
    # Arrange
    version = read(closed_runtime)["version"]
    # Act
    with translation.override(language):
        response = save(closed_runtime, "mine", version=version)
    said = answer(response)
    # Assert
    assert (response.status_code, said["code"], words in said["error"]) == (
        403,
        "runtime_closed",
        True,
    )


def test_a_closed_runtime_folder_leaves_the_old_text(closed_runtime):
    # Arrange
    before = read(closed_runtime)
    # Act
    save(closed_runtime, "mine", version=before["version"])
    # Assert
    assert read(closed_runtime)["content"] == before["content"]


def person(key):
    return names_of(SimpleNamespace(user=SimpleNamespace(pk=key))).now


@override_settings(SCITEX_APP_MODE="hub")
def test_the_page_names_an_account_as_before_so_kept_texts_are_found():
    # Arrange
    known = salted_hmac("scitex_writer.unsaved-text", "41").hexdigest()
    # Act
    word = host.person_word(SimpleNamespace(pk=41))
    # Assert
    assert word == known


@override_settings(SCITEX_APP_MODE="hub")
def test_two_accounts_are_two_persons_for_the_page():
    # Arrange
    first = person(1)
    # Act
    second = person(2)
    # Assert
    assert first != second


@override_settings(SCITEX_APP_MODE="hub")
def test_one_account_is_the_same_person_on_every_visit():
    # Arrange
    first = person(1)
    # Act
    again = person(1)
    # Assert
    assert first == again


@override_settings(SCITEX_APP_MODE="hub")
def test_the_page_does_not_tell_the_account(workspace):
    # Arrange
    key = "account-4711"
    # Act
    word = person(key)
    # Assert
    assert len(word) >= 32 and key not in word


@override_settings(SCITEX_APP_MODE="hub")
@pytest.mark.parametrize("user", [None, SimpleNamespace(), SimpleNamespace(pk=None)])
def test_an_account_without_a_key_is_nobody_for_the_page(user):
    # Arrange
    request = SimpleNamespace(user=user)
    # Act
    word = names_of(request).now
    # Assert
    assert word == ""


def test_the_app_alone_has_one_local_person(workspace):
    # Arrange
    request = RequestFactory().get("/", {"working_dir": str(workspace)})
    # Act
    page = views.editor_page(request).content.decode()
    # Assert
    assert 'data-person="local"' in page


def test_copies_are_listed_after_their_section_and_marked(workspace):
    # Arrange
    for name in ("abstract", "introduction (2)", "introduction (10)", "notes (2)"):
        (workspace / CONTENTS / f"{name}.tex").write_text("")
    request = RequestFactory().get("/", {"doc_type": "manuscript"})
    # Act
    listed = answer(handle_sections(request, ProjectState(workspace)))["sections"]
    # Assert
    assert [(row["name"], row.get("copy_number")) for row in listed] == [
        ("abstract", None),
        ("introduction", None),
        ("introduction (2)", 2),
        ("introduction (10)", 10),
        ("notes (2)", None),
    ]
