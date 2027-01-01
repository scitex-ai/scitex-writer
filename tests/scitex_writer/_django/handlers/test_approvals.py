"""Approving a version over the web: whose word it is, and for which text."""

import json

import pytest

pytest.importorskip("django")

from django.test import Client, override_settings  # noqa: E402

from .test_together import host, urlpatterns  # noqa: E402, F401

WAY = "/apps/writer/api/approvals?project=17"
METHODS = "01_manuscript/contents/methods.tex"
#: In the paper of these tests it leads to a file of somebody else.
LINK = "01_manuscript/contents/link.tex"


def two_authors(_request, _project):
    return [
        {"key": "account:ada", "name": "Ada"},
        {"key": "seat:7", "name": "Bob"},
    ]


def bob_alone(request, project):
    return two_authors(request, project)[1:]


class Person:
    def __init__(self, account):
        self.client = Client(HTTP_HOST="writer.example")
        self.client.cookies["account"] = account

    def ask(self, method="get", **body):
        data = () if method == "get" else (json.dumps(body), "application/json")
        return getattr(self.client, method)(WAY, *data)

    def approve(self):
        return self.ask("post", version=self.ask().json()["version"])


@pytest.fixture
def text(host):  # noqa: F811
    file = host.paper / METHODS
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("We measured sleep.")
    (host.paper / LINK).unlink()
    yield file


@pytest.fixture
def ada(text):
    yield Person("ada")


def test_who_approves_is_shown_with_the_name_the_server_knows(ada):
    # Arrange
    ada.approve()
    # Act
    (person,) = ada.ask().json()["people"]
    # Assert
    assert (person["name"], person["me"], person["approved"]) == ("Ada (ada)", True, True)


def test_a_name_in_the_request_is_not_listened_to(ada):
    # Arrange
    version = ada.ask().json()["version"]
    # Act
    said = ada.ask("post", version=version, who="account:bob", name="Bob").json()
    # Assert
    assert [person["name"] for person in said["people"]] == ["Ada (ada)"]


def test_a_text_that_changed_meanwhile_is_not_approved_and_is_named(ada, text):
    # Arrange
    ada.approve()
    read = ada.ask().json()["version"]
    text.write_text("Another one.")
    # Act
    answer = ada.ask("post", version=read)
    # Assert
    assert (answer.status_code, answer.json()["changed"]) == (409, [METHODS])


def test_a_link_out_of_the_paper_is_named_and_nothing_approved(host):  # noqa: F811
    # Arrange
    ada = Person("ada")
    # Act
    answer = ada.ask()
    # Assert
    assert (answer.status_code, answer.json()["path"]) == (409, LINK)


def test_an_approval_can_be_taken_back(ada):
    # Arrange
    ada.approve()
    # Act
    (person,) = ada.ask("delete").json()["people"]
    # Assert
    assert person["approved"] is False


@pytest.mark.parametrize(
    "method, body, status",
    [("post", {}, 400), ("post", {"version": 7}, 400), ("delete", {}, 404)],
    ids=["no version", "no name of a version", "nothing to take back"],
)
def test_what_cannot_be_done_is_refused(ada, method, body, status):
    # Arrange
    asked = body
    # Act
    answer = ada.ask(method, **asked)
    # Assert
    assert answer.status_code == status


def test_a_host_that_does_not_know_the_authors_never_says_all(ada):
    # Arrange
    ada.approve()
    # Act
    said = ada.ask().json()
    # Assert
    assert said["all"] is None


def test_an_author_who_was_not_heard_is_listed_as_open(ada):
    # Arrange
    ada.approve()
    # Act
    with override_settings(SCITEX_WRITER_AUTHORS_OF_PAPER=f"{__name__}.two_authors"):
        said = ada.ask().json()
    # Assert
    assert (said["all"], [(p["name"], p["approved"]) for p in said["people"]]) == (
        False,
        [("Ada", True), ("Bob", False)],
    )


def test_who_is_no_author_does_not_approve(ada):
    # Arrange
    of_bob = f"{__name__}.bob_alone"
    # Act
    with override_settings(SCITEX_WRITER_AUTHORS_OF_PAPER=of_bob):
        answer = ada.approve()
    # Assert
    assert (answer.status_code, answer.json()["code"]) == (403, "not_an_author")


def test_who_only_reads_the_paper_is_not_shown_who_approved_it(ada):
    # Arrange
    ada.approve()
    # Act
    said = Person("rita").ask()
    # Assert
    assert (said.status_code, "people" in said.json()) == (403, False)
