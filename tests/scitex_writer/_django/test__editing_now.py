"""Who is editing a file, as the page and the programs get it from the server.

Real workspaces and real requests. The accounts are those of a small host of
this file: the Writer has none of its own.
"""

from __future__ import annotations

import json
import os
import time

import pytest

pytest.importorskip("django")

from django.core.exceptions import ObjectDoesNotExist
from django.test import RequestFactory, override_settings

from scitex_writer import bib, tables
from scitex_writer._dataclasses.core._DocumentSection import DocumentSection
from scitex_writer._django._editing_now import name_of_sender
from scitex_writer._django.handlers.files import handle_file
from scitex_writer._django.services import ProjectState
from scitex_writer._utils import _in_use

CONTENTS = "01_manuscript/contents"
SECTION = f"{CONTENTS}/introduction.tex"
TABLES = f"{CONTENTS}/tables/caption_and_media"
ADAS_PAGE, BOBS_PAGE = "a" * 32, "b" * 32


class User:
    """An account of the host, found by its key as a Django model is."""

    everybody: dict = {}
    is_authenticated = True

    class DoesNotExist(ObjectDoesNotExist):
        pass

    def __init__(self, username, full_name=""):
        self.pk = len(self.everybody) + 17
        self.username, self.full_name = username, full_name
        self.everybody[str(self.pk)] = self

    def get_username(self):
        return self.username

    def get_full_name(self):
        return self.full_name

    class _default_manager:
        @staticmethod
        def get(pk):
            try:
                return User.everybody[str(pk)]
            except KeyError:
                raise User.DoesNotExist from None


pytestmark = pytest.mark.usefixtures("one_at_a_time")


@pytest.fixture(autouse=True)
def hosted():
    with override_settings(SCITEX_APP_MODE="hub"):
        yield


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path.resolve() / "project" / ".scitex" / "writer"
    for folder in (TABLES, "00_shared/bib_files"):
        (root / folder).mkdir(parents=True)
    (root / SECTION).write_text("first")
    return root


@pytest.fixture
def ada():
    return User("ada", "Ada")


@pytest.fixture
def bob():
    return User("bob")


def post(workspace, user, headers=None, **body):
    request = RequestFactory().post(
        "/",
        json.dumps({"path": SECTION, **body}),
        content_type="application/json",
        headers=headers or {},
    )
    request.user = user
    return handle_file(request, ProjectState(workspace))


def answer(response):
    return json.loads(response.content)


def hold(workspace, user, action, holder, path=SECTION, **options):
    sign = {"hold": action, "hold_on": path, "holder": holder, **options}
    return post(workspace, user, path=None, **sign)


def version(workspace):
    return DocumentSection(workspace / SECTION).version()


def begin(workspace, user, holder):
    hold(workspace, user, "go on", holder)


# ---- the sign of a page


def test_the_own_hold_is_said_to_be_the_own(workspace, ada):
    # Arrange
    page = ADAS_PAGE
    # Act
    response = hold(workspace, ada, "go on", page)
    # Assert
    assert answer(response)["hold"]["mine"] is True


def test_another_person_sees_who_it_is(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    seen = answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"]
    # Assert
    assert (seen["mine"], seen["name"], seen["kind"]) == (False, "Ada", "person")


def test_the_same_person_in_another_window_is_told_so(workspace, ada):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    seen = answer(hold(workspace, ada, "look", BOBS_PAGE))["hold"]
    # Assert
    assert (seen["mine"], seen["yourself"]) == (False, True)


def test_going_on_does_not_take_the_file_from_somebody(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    seen = answer(hold(workspace, bob, "go on", BOBS_PAGE))["hold"]
    # Assert
    assert seen["mine"] is False


def test_a_person_takes_over(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    hold(workspace, bob, "take over", BOBS_PAGE)
    # Assert
    assert answer(hold(workspace, ada, "go on", ADAS_PAGE))["hold"]["name"] == "bob"


def test_after_the_end_the_file_is_free(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    hold(workspace, ada, "end", ADAS_PAGE)
    # Assert
    assert answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"] is None


def test_a_mail_address_is_never_shown_as_a_name(workspace, bob):
    # Arrange
    named = User("carol@example.org", "c@example.org")
    begin(workspace, named, ADAS_PAGE)
    # Act
    seen = answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"]
    # Assert
    assert seen["name"] == ""


def test_the_word_of_the_other_page_is_not_told(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    response = hold(workspace, bob, "look", BOBS_PAGE)
    # Assert
    assert set(answer(response)["hold"]) == {
        "mine", "yourself", "name", "kind", "since", "until",
    }  # fmt: skip


def test_a_sign_writes_nothing_into_the_file(workspace, ada):
    # Arrange
    page = ADAS_PAGE
    # Act
    hold(workspace, ada, "go on", page, content="other text")
    # Assert
    assert (workspace / SECTION).read_text() == "first"


@pytest.mark.parametrize(
    "body",
    [
        {"hold": "own it"},
        {"hold": 7},
        {"holder": "short"},
        {"holder": None},
        {"holder": "x" * 500},
        {"hold_on": ""},
        {"hold_on": None},
        {"hold_on": 7},
    ],
)
def test_what_is_no_sign_is_a_bad_request(workspace, ada, body):
    # Arrange
    sign = {"hold": "go on", "hold_on": SECTION, "holder": ADAS_PAGE, **body}
    # Act
    response = post(workspace, ada, path=None, **sign)
    # Assert
    assert response.status_code == 400


@pytest.mark.parametrize(
    ("path", "status"), [("../../../x.tex", 403), (f"{CONTENTS}/nothing.tex", 404)]
)
def test_only_a_file_of_the_project_can_be_held(workspace, ada, path, status):
    # Arrange
    page = ADAS_PAGE
    # Act
    response = hold(workspace, ada, "go on", page, path=path)
    # Assert
    assert response.status_code == status


@pytest.fixture(params=[("since", 10**400), ("until", 10**400), ("since", -(10**400))])
def spoiled(request, workspace, ada):
    """The section with a file for its hold whose time is no time."""
    key, value = request.param
    begin(workspace, ada, ADAS_PAGE)
    (stored,) = (workspace / _in_use.FOLDER).glob("*.json")
    record = json.loads(stored.read_text())
    stored.write_text(json.dumps({**record, key: value}))
    return workspace


def test_a_spoiled_hold_does_not_stop_a_save(spoiled, bob):
    # Arrange
    now = version(spoiled)
    # Act
    post(spoiled, bob, content="second", version=now, holder=BOBS_PAGE)
    # Assert
    assert (spoiled / SECTION).read_text() == "second"


def test_a_spoiled_hold_can_be_taken_over(spoiled, bob):
    # Arrange
    page = BOBS_PAGE
    # Act
    response = hold(spoiled, bob, "take over", page)
    # Assert
    assert answer(response)["hold"]["mine"] is True


# ---- saving


def test_a_save_on_a_held_file_writes_nothing(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    response = post(workspace, bob, content="bob's", version=version(workspace))
    # Assert
    assert (response.status_code, (workspace / SECTION).read_text()) == (423, "first")


def test_the_refusal_says_who_and_until_when(workspace, ada, bob):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    body = answer(post(workspace, bob, content="bob's", version=version(workspace)))
    # Assert
    seen = body["in_use"]
    assert (body["code"], seen["name"], seen["until"] > time.time()) == (
        "file_in_use",
        "Ada",
        True,
    )


def test_the_one_who_holds_it_can_save(workspace, ada):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    post(workspace, ada, content="ada's", version=version(workspace), holder=ADAS_PAGE)
    # Assert
    assert (workspace / SECTION).read_text() == "ada's"


def test_a_save_of_a_page_begins_its_hold(workspace, ada, bob):
    # Arrange
    base = version(workspace)
    # Act
    post(workspace, ada, content="ada's", version=base, holder=ADAS_PAGE)
    # Assert
    assert answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"]["name"] == "Ada"


def test_a_save_without_a_page_leaves_the_file_free(workspace, ada, bob):
    # Arrange
    base = version(workspace)
    # Act
    post(workspace, ada, content="a program's", version=base)
    # Assert
    assert answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"] is None


def test_a_copy_kept_beside_the_file_is_not_held(workspace, ada, bob):
    # Arrange
    copy = f"{CONTENTS}/introduction (2).tex"
    # Act
    post(workspace, ada, path=copy, content="x", version="none", holder=ADAS_PAGE)
    # Assert
    assert answer(hold(workspace, bob, "look", BOBS_PAGE, path=copy))["hold"] is None


def test_an_old_version_is_refused_with_the_own_hold_too(workspace, ada):
    # Arrange
    base = version(workspace)
    begin(workspace, ada, ADAS_PAGE)
    (workspace / SECTION).write_text("somebody else's")
    # Act
    response = post(workspace, ada, content="x", version=base, holder=ADAS_PAGE)
    # Assert
    assert answer(response)["code"] == "file_changed"


def test_without_a_place_for_the_hold_saving_goes_on(workspace, ada):
    # Arrange
    (workspace / "runtime").write_text("no folder")
    base = version(workspace)
    # Act
    post(workspace, ada, content="ada's", version=base, holder=ADAS_PAGE)
    # Assert
    assert (workspace / SECTION).read_text() == "ada's"


# ---- programs and agents


@pytest.mark.parametrize(
    "headers", [{"Authorization": "Bearer invented"}, {"X-SciTeX-Onsite": "ada"}]
)
def test_a_program_cannot_take_over(workspace, ada, bob, headers):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    response = hold(workspace, bob, "take over", BOBS_PAGE, headers=headers)
    # Assert
    mine = answer(hold(workspace, ada, "look", ADAS_PAGE))["hold"]["mine"]
    assert (response.status_code, mine) == (403, True)


def test_a_program_that_holds_a_file_is_shown_as_an_agent(workspace, ada, bob):
    # Arrange
    headers = {"Authorization": "Bearer invented"}
    hold(workspace, ada, "go on", ADAS_PAGE, headers=headers)
    # Act
    seen = answer(hold(workspace, bob, "look", BOBS_PAGE))["hold"]
    # Assert
    assert (seen["kind"], seen["name"]) == ("ai", "Ada")


def test_a_section_object_does_not_write_on_a_held_file(workspace, ada):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    section = DocumentSection(workspace / SECTION)
    # Act
    section.write("an agent's", version=section.version())
    # Assert
    assert (workspace / SECTION).read_text() == "first"


def test_an_agent_is_told_that_the_table_is_in_use(workspace, ada):
    # Arrange
    made = tables.add(str(workspace), "01_t", "a\n1", "First")
    caption = f"{TABLES}/01_t.tex"
    hold(workspace, ada, "go on", ADAS_PAGE, path=caption)
    # Act
    said = tables.add(str(workspace), "01_t", "a\n2", "x", version=made["version"])
    # Assert
    stored = (workspace / TABLES / "01_t.csv").read_text()
    assert (said["code"], said["until"] > time.time(), stored) == (
        "file_in_use",
        True,
        "a\n1",
    )


def test_an_agent_does_not_replace_the_held_data_of_a_table(workspace, ada):
    # Arrange
    made = tables.add(str(workspace), "01_t", "a\n1", "First")
    hold(workspace, ada, "go on", ADAS_PAGE, path=f"{TABLES}/01_t.csv")
    # Act
    said = tables.add(str(workspace), "01_t", "a\n2", "x", version=made["version"])
    # Assert
    assert said["code"] == "file_in_use"


def test_an_agent_does_not_add_to_a_held_bibliography(workspace, ada):
    # Arrange
    name = "00_shared/bib_files/custom.bib"
    (workspace / name).write_text("")
    hold(workspace, ada, "go on", ADAS_PAGE, path=name)
    # Act
    said = bib.add(str(workspace), "@article{Key,\n title = {T},\n}")
    # Assert
    assert said["code"] == "file_in_use"


def test_an_agent_removes_an_entry_beside_a_held_bibliography(workspace, ada):
    # Arrange
    folder = "00_shared/bib_files"
    (workspace / folder / "a.bib").write_text("@article{one,\n title={x}}\n")
    (workspace / folder / "b.bib").write_text("@article{two,\n title={x}}\n")
    hold(workspace, ada, "go on", ADAS_PAGE, path=f"{folder}/a.bib")
    # Act
    said = bib.remove(str(workspace), "two")
    # Assert
    assert said["success"] is True


def test_after_the_time_the_agent_can_save(workspace, ada):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    (stored,) = (workspace / _in_use.FOLDER).glob("*.json")
    record = json.loads(stored.read_text())
    stored.write_text(json.dumps({**record, "until": time.time() - 1}))
    section = DocumentSection(workspace / SECTION)
    # Act
    section.write("an agent's", version=section.version())
    # Assert
    assert (workspace / SECTION).read_text() == "an agent's"


def test_a_person_takes_over_from_a_file_that_a_program_wrote(workspace, bob):
    # Arrange
    _in_use.take(workspace, SECTION, "a program in a container", who="1")
    # Act
    seen = answer(hold(workspace, bob, "take over", BOBS_PAGE))["hold"]
    # Assert
    assert seen["mine"] is True


def test_two_quick_saves_of_a_tool_do_not_refuse_each_other(workspace):
    # Arrange
    made = tables.add(str(workspace), "01_t", "a\n1", "First")
    # Act
    said = tables.add(str(workspace), "01_t", "a\n2", "x", version=made["version"])
    # Assert
    assert said["success"] is True


def test_the_holds_are_not_in_the_file_list(workspace, ada):
    # Arrange
    from scitex_writer._django.handlers.files import handle_list_files

    begin(workspace, ada, ADAS_PAGE)
    # Act
    listed = handle_list_files(RequestFactory().get("/"), ProjectState(workspace))
    # Assert
    assert _in_use.FOLDER.rsplit(os.sep)[0] not in {
        entry["name"] for entry in answer(listed)["tree"]
    }


# ---- a server that holds nobody out


@pytest.fixture
def nobody_waits(one_at_a_time):
    del os.environ[_in_use.HOLD_ENV]
    yield


@pytest.mark.parametrize("sign", ["look", "go on"])
def test_without_the_block_nobody_is_told_of_somebody(
    nobody_waits, workspace, ada, bob, sign
):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    response = hold(workspace, bob, sign, BOBS_PAGE)
    # Assert
    seen = answer(response)["hold"]
    assert (response.status_code, seen is None or seen["mine"]) == (200, True)


@pytest.mark.parametrize("page", [{"holder": BOBS_PAGE}, {}])
def test_without_the_block_a_save_does_not_wait(
    nobody_waits, workspace, ada, bob, page
):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    response = post(
        workspace, bob, content="second", version=version(workspace), **page
    )
    # Assert
    assert response.status_code == 200


def test_without_the_block_an_old_state_is_still_refused(
    nobody_waits, workspace, ada, bob
):
    # Arrange
    old = version(workspace)
    post(workspace, ada, content="second", version=old, holder=ADAS_PAGE)
    # Act
    response = post(workspace, bob, content="third", version=old, holder=BOBS_PAGE)
    # Assert
    assert (response.status_code, (workspace / SECTION).read_text()) == (409, "second")


def test_a_program_does_not_hide_that_a_person_is_editing(
    nobody_waits, workspace, ada, bob
):
    # Arrange
    begin(workspace, ada, ADAS_PAGE)
    # Act
    hold(workspace, bob, "go on", BOBS_PAGE, headers={"Authorization": "Bearer key"})
    # Assert
    assert [hold.kind for hold in _in_use.all_below(workspace)] == ["person"]


# ---- the name beside a comment


@pytest.mark.parametrize(
    "username, full_name, shown",
    [
        ("ada", "Ada", "Ada (ada)"),
        ("bob", "", "bob"),
        ("ada", "ada", "ada"),
        ("ada@example.org", "Ada", "Ada"),
        ("ada", "ada@example.org", "ada"),
        ("ada@example.org", "", ""),
    ],
)
def test_a_comment_names_the_account_and_no_address(username, full_name, shown):
    # Arrange: anybody can write any full name, the user name is one person's
    request = RequestFactory().get("/")
    request.user = User(username, full_name)
    # Act
    name = name_of_sender(request)
    # Assert
    assert name == shown
