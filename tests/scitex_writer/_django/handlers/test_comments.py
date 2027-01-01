"""The comments beside the PDF: who may write, whose they are, and that none is lost."""

import json
from concurrent.futures import ThreadPoolExecutor

import pytest

pytest.importorskip("django")

from django.test import Client  # noqa: E402

from scitex_writer._utils._comments import FOLDER  # noqa: E402

from .test_together import host, urlpatterns  # noqa: E402, F401

WAY = "/apps/writer/api/comments?project=17"
MARK = {
    "paper": "manuscript.ja",
    "page": 2,
    "anchor": {"pdfX": 10.5, "pdfY": 20},
    "tool": "box",
    "category": "question",
    "text": "なぜ 7 日ですか。",
}


class Person:
    def __init__(self, account):
        self.client = Client(HTTP_HOST="writer.example")
        self.client.cookies["account"] = account

    def ask(self, method="get", **body):
        data = () if method == "get" else (json.dumps(body), "application/json")
        return getattr(self.client, method)(WAY, *data)

    def seen(self):
        return self.ask().json()["comments"]


@pytest.fixture
def ada(host):  # noqa: F811
    yield Person("ada")


def test_a_comment_is_there_for_the_next_person_with_the_name(ada):
    # Arrange
    ada.ask("post", **MARK)
    # Act
    (seen,) = Person("bob").seen()
    # Assert
    assert (seen["text"], seen["name"], seen["me"]) == (MARK["text"], "Ada (ada)", False)


def test_a_comment_says_on_which_pdf_it_was_drawn(ada):
    # Arrange
    ada.ask("post", **MARK)
    # Act
    (seen,) = ada.seen()
    # Assert
    assert seen["paper"] == "manuscript.ja"


def test_the_words_of_a_comment_can_be_changed_later(ada):
    # Arrange
    number = ada.ask("post", **{**MARK, "text": ""}).json()["id"]
    # Act
    ada.ask("patch", id=number, text="Typed later.")
    # Assert
    assert ada.seen()[0]["text"] == "Typed later."


def test_a_deleted_comment_is_gone(ada):
    # Arrange
    number = ada.ask("post", **MARK).json()["id"]
    # Act
    ada.ask("delete", id=number)
    # Assert
    assert ada.seen() == []


def test_the_server_says_whose_comment_it_is(ada):
    # Arrange
    pretended = {**MARK, "by": "bob", "name": "Bob", "at": 1, "id": "x"}
    # Act
    said = ada.ask("post", **pretended).json()
    # Assert
    assert said["name"] == "Ada (ada)" and said["at"] > 1 and said["id"] != "x"


def test_no_account_number_goes_out(ada):
    # Arrange
    ada.ask("post", **MARK)
    # Act
    seen = Person("bob").seen()[0]
    # Assert
    assert "by" not in seen


@pytest.mark.parametrize("method", ["post", "patch", "delete"])
def test_who_may_only_read_changes_nothing(ada, method):
    # Arrange
    number = ada.ask("post", **MARK).json()["id"]
    # Act
    said = Person("rita").ask(method, **MARK, id=number)
    # Assert
    assert (said.status_code, len(ada.seen())) == (403, 1)


@pytest.mark.parametrize(
    "wrong",
    [
        {"paper": None},
        {"paper": "../other"},
        {"page": 0},
        {"page": True},
        {"anchor": {"pdfX": "1", "pdfY": 2}},
        {"anchor": None},
        {"tool": "hammer"},
        {"category": ["question"]},
        {"text": "x" * 10_001},
        {"path": [[1, 2, 3]]},
        {"path": [[0, 0]] * 2_001},
        {"region": {"x0": 1}},
        {"build": 7},
    ],
    ids=lambda wrong: next(iter(wrong)),
)
def test_what_no_page_sends_is_refused(ada, wrong):
    # Arrange
    body = {**MARK, **wrong}
    # Act
    said = ada.ask("post", **body)
    # Assert
    assert (said.status_code, ada.seen()) == (400, [])


def test_many_at_the_same_moment_are_all_kept(ada):
    # Arrange
    texts = [f"number {n}" for n in range(12)]
    # Act
    with ThreadPoolExecutor(6) as people:
        list(people.map(lambda text: Person("ada").ask("post", **{**MARK, "text": text}), texts))
    # Assert
    assert sorted(one["text"] for one in ada.seen()) == sorted(texts)


def test_a_file_that_cannot_be_read_is_left_as_it_is(ada, host):  # noqa: F811
    # Arrange
    ada.ask("post", **MARK)
    (file,) = host.paper.glob(f"{FOLDER}/*.json")
    file.write_text("{broken")
    # Act
    said = ada.ask("post", **MARK)
    # Assert
    assert (said.json()["code"], file.read_text()) == ("broken", "{broken")


def test_git_does_not_see_them(ada, host):  # noqa: F811
    # Arrange
    folder = host.paper / FOLDER
    # Act
    ada.ask("post", **MARK)
    # Assert
    assert (folder / ".gitignore").read_text() == "*\n"


def _again(person, first):
    return person.client.get(WAY, headers={"If-None-Match": first["ETag"]})


def test_nothing_is_sent_again_while_nothing_has_changed(ada):
    # Arrange
    ada.ask("post", **MARK)
    first = ada.ask()
    # Act
    second = _again(ada, first)
    # Assert
    assert (second.status_code, second.content) == (304, b"")


def test_a_new_comment_is_sent_to_who_asks_again(ada):
    # Arrange
    first = ada.ask()
    ada.ask("post", **MARK)
    # Act
    second = _again(ada, first)
    # Assert
    assert len(second.json()["comments"]) == 1


def test_the_answer_for_one_person_is_not_taken_for_another(ada):
    # Arrange
    ada.ask("post", **MARK)
    first = ada.ask()
    # Act
    second = _again(Person("bob"), first)
    # Assert
    assert second.json()["comments"][0]["me"] is False


@pytest.fixture
def pdf(host):  # noqa: F811
    file = host.paper / "01_manuscript/manuscript.pdf"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"%PDF-1.7 one")
    yield file


def test_it_says_which_pdf_there_is_now(ada, pdf):
    # Arrange
    before = ada.ask().json()["pdfs"]["manuscript"]
    # Act
    pdf.write_bytes(b"%PDF-1.7 another")
    # Assert
    assert before != ada.ask().json()["pdfs"]["manuscript"]


def test_a_comment_keeps_the_pdf_it_was_drawn_on(ada, pdf):
    # Arrange
    drawn_on = ada.ask().json()["pdfs"]["manuscript"]
    ada.ask("post", **{**MARK, "build": drawn_on})
    # Act
    pdf.write_bytes(b"%PDF-1.7 another")
    # Assert
    assert ada.seen()[0]["build"] == drawn_on


def test_a_paper_without_a_pdf_has_its_comments(ada):
    # Arrange
    ada.ask("post", **MARK)
    # Act
    said = ada.ask().json()
    # Assert
    assert (said["pdfs"], len(said["comments"])) == ({}, 1)


def test_who_only_reads_the_paper_is_not_shown_what_is_said_about_it(ada):
    # Arrange
    ada.ask("post", **MARK)
    # Act
    said = Person("rita").ask()
    # Assert
    assert (said.status_code, "comments" in said.json()) == (403, False)


def test_who_only_reads_the_paper_is_not_shown_the_older_comments(ada):
    # Arrange
    way = WAY.replace("comments", "annotations")
    # Act
    said = Person("rita").client.get(way)
    # Assert
    assert (said.status_code, "annotations" in said.json()) == (403, False)
