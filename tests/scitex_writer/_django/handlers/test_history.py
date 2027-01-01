"""The steps of a section over the address: who may ask, and what is said."""

import json

import pytest

pytest.importorskip("django")

from django.test import Client  # noqa: E402

from .test_together import SECTION, host, urlpatterns  # noqa: E402, F401

WAY = "/apps/writer/api/"
START = "We measured sleep."


class Person:
    def __init__(self, account):
        self.client = Client(HTTP_HOST="writer.example")
        self.client.cookies["account"] = account

    def write(self, before, after):
        said = self.client.get(WAY + "file", {"project": "17", "path": SECTION})
        assert said.json()["content"] == before
        data = {"path": SECTION, "content": after, "version": said.json()["version"]}
        return self.post("file", data).json()["version"]

    def post(self, name, data):
        return self.client.post(
            f"{WAY}{name}?project=17", json.dumps(data), content_type="application/json"
        )

    def history(self, **more):
        way = {"project": "17", "path": SECTION, **more}
        return self.client.get(WAY + "history", way)


@pytest.fixture
def ada(host):  # noqa: F811
    yield Person("ada")


def test_a_save_of_the_page_is_a_step_with_the_name(ada):
    # Arrange
    ada.write(START, "We measured sleep and light.")
    # Act
    steps = ada.history().json()["steps"]
    # Assert
    assert [step["by"] for step in steps] == [
        [],
        [{"name": "Ada (ada)", "me": True, "agent": False}],
    ]


def test_opening_a_section_marks_nothing_as_read(ada):
    # Arrange
    ada.write(START, "New.")
    ada.history()
    # Act
    said = ada.history().json()
    # Assert
    assert said["read"] is None


def test_what_a_person_says_they_have_read_is_kept(ada):
    # Arrange
    version = ada.write(START, "New.")
    ada.post("history", {"path": SECTION, "version": version})
    # Act
    said = ada.history().json()
    # Assert
    assert said["read"] == version


def test_what_is_new_since_a_step_is_said_with_the_step(ada):
    # Arrange
    ada.write(START, "We measured sleep twice.")
    earliest = ada.history().json()["steps"][0]["version"]
    # Act
    said = ada.history(since=earliest).json()["pieces"]
    # Assert
    assert said == [
        {"text": "We measured ", "kind": "same", "step": None},
        {"text": "sleep", "kind": "gone", "step": 1},
        {"text": "sleep twice", "kind": "new", "step": 1},
        {"text": ".", "kind": "same", "step": None},
    ]


def test_without_a_step_it_is_what_is_new_since_the_person_last_read(ada, host):  # noqa: F811
    # Arrange
    version = ada.write(START, "One.")
    ada.post("history", {"path": SECTION, "version": version})
    (host.paper / SECTION).write_text("One. Two.")
    # Act
    pieces = ada.history().json()["pieces"]
    # Assert
    assert [(p["text"], p["kind"]) for p in pieces if p["kind"] != "same"] == [
        (" Two.", "new")
    ]


def test_who_never_read_it_is_told_of_no_change(ada):
    # Arrange
    ada.write(START, "New.")
    # Act
    said = ada.history().json()
    # Assert
    assert said["pieces"] == []


def test_a_change_on_the_disk_is_a_step_of_nobody(ada, host):  # noqa: F811
    # Arrange
    ada.write(START, "New.")
    (host.paper / SECTION).write_text("By another program.")
    # Act
    steps = ada.history().json()["steps"]
    # Assert
    assert (len(steps), steps[-1]["by"]) == (3, [])


@pytest.mark.parametrize(
    "account, more, code",
    [
        ("rita", {}, 403),
        ("nobody", {}, 401),
        ("ada", {"path": "../../../other.tex"}, 403),
        ("ada", {"path": "01_manuscript/contents/link.tex"}, 403),
        ("ada", {"path": "notes.sh"}, 404),
        ("ada", {"path": "01_manuscript/contents/none.tex"}, 404),
        ("ada", {"since": "sha256:../../../notes"}, 404),
    ],
)
def test_who_and_what_is_refused(host, account, more, code):  # noqa: F811
    # Arrange
    person = Person(account)
    # Act
    said = person.history(**more)
    # Assert
    assert said.status_code == code


@pytest.mark.parametrize(
    "data, code",
    [([], 400), ({"path": SECTION}, 404), ({"path": SECTION, "version": "x"}, 404)],
)
def test_a_mark_needs_a_step_there_is(ada, data, code):
    # Arrange
    ada.write(START, "New.")
    # Act
    said = ada.post("history", data)
    # Assert
    assert said.status_code == code


def test_who_may_only_read_marks_nothing(ada):
    # Arrange
    version = ada.write(START, "New.")
    # Act
    said = Person("rita").post("history", {"path": SECTION, "version": version})
    # Assert
    assert said.status_code == 403


def _listed(person):
    way = {"project": "17", "doc_type": "manuscript"}
    listed = person.client.get(WAY + "sections", way).json()["sections"]
    return next(section for section in listed if section["path"] == SECTION)


def test_the_list_of_sections_says_who_changed_one_last(ada):
    # Arrange
    ada.write(START, "New.")
    # Act
    last = _listed(ada)["last"]
    # Assert
    assert last["by"] == [{"name": "Ada (ada)", "me": True, "agent": False}]


def test_the_list_names_nobody_for_a_change_from_elsewhere(ada, host):  # noqa: F811
    # Arrange
    ada.write(START, "New.")
    (host.paper / SECTION).write_text("By a program of somebody.")
    # Act
    section = _listed(ada)
    # Assert
    assert "last" not in section


def test_who_may_only_read_is_not_told_who_wrote(ada):
    # Arrange
    ada.write(START, "New.")
    # Act
    section = _listed(Person("rita"))
    # Assert
    assert "last" not in section


@pytest.fixture
def steps(ada, host):  # noqa: F811
    """The file that holds the steps of the section."""
    ada.write(START, "New.")
    (file,) = (host.paper / "runtime/.history").glob("*/steps.json")
    yield file


@pytest.mark.parametrize("damage", ["", "[]", '{"steps": [1], "read": {}}', "{"])
def test_steps_that_cannot_be_read_are_said_and_left_as_they_are(ada, steps, damage):
    # Arrange
    steps.write_text(damage)
    # Act
    said = ada.history()
    # Assert
    assert (said.status_code, said.json()["code"], steps.read_text()) == (409, "broken", damage)


def test_the_sections_are_listed_when_the_steps_of_one_cannot_be_read(ada, steps):
    # Arrange
    steps.write_text("[]")
    # Act
    said = ada.client.get(WAY + "sections", {"project": "17"})
    # Assert
    assert said.status_code == 200


def test_a_step_is_named_by_a_sum_and_by_nothing_else(ada, steps):
    # Arrange
    said = json.loads(steps.read_text())
    said["steps"][0]["version"] = "../../other"
    steps.write_text(json.dumps(said))
    # Act
    answer = ada.history(since="../../other")
    # Assert
    assert (answer.status_code, answer.json().get("code")) == (409, "broken")
