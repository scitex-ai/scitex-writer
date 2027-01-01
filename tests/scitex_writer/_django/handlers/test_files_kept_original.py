"""The original of a paper that no person edits (``languages: {master: ai}``).

People write their own language, or the author's own English beside it; what
they change there is carried into the original by an agent. Every way a person
saves by is refused for the original, and nothing is written.
"""

import json

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers.core import handle_project_info
from scitex_writer._django.handlers.files import handle_file, handle_sections
from scitex_writer._django.handlers.waiting import handle_waiting
from scitex_writer._django.services import ProjectState
from scitex_writer._utils._in_step import waiting

INTRODUCTION = "01_manuscript/contents/introduction.tex"
BIB = "00_shared/bib_files/bibliography.bib"
TEXTS = {
    "config.yaml": "languages: {original: en, others: [ja], master: ai}\n",
    "00_shared/title.tex": "\\title{Rivers}\n",
    BIB: "@article{a, title={A}}\n",
    INTRODUCTION: "Rivers flow.\n",
    f"languages/ja/{INTRODUCTION}": "川は流れる。\n",
}
PERSON = {}
AGENT = {"Authorization": "Bearer key-of-an-agent"}


@pytest.fixture
def paper(tmp_path):
    for name, text in TEXTS.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return ProjectState(project_dir=tmp_path)


def _version(paper, path):
    opened = handle_file(RequestFactory().get("/api/file", {"path": path}), paper)
    return json.loads(opened.content).get("version", "none")


def _save(paper, path, headers=PERSON, **more):
    data = {"path": path, "content": "New.\n", "version": _version(paper, path)}
    request = RequestFactory().post(
        "/api/file",
        json.dumps(data | more),
        content_type="application/json",
        headers=headers,
    )
    return handle_file(request, paper)


def _there(paper, path):
    return (paper.project_dir / path).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    "path",
    [
        INTRODUCTION,
        "00_shared/title.tex",
        "./" + INTRODUCTION,
        "languages/../" + INTRODUCTION,
    ],
)
def test_a_person_does_not_change_the_original(paper, path):
    # Arrange
    before = _there(paper, path)
    # Act
    answer = _save(paper, path)
    # Assert
    assert (answer.status_code, _there(paper, path)) == (403, before)


def test_a_person_puts_no_new_text_beside_the_original(paper):
    # Arrange
    path = "01_manuscript/contents/introduction (2).tex"
    # Act
    _save(paper, path)
    # Assert
    assert not (paper.project_dir / path).exists()


def test_the_refusal_says_where_to_write(paper):
    # Arrange
    path = INTRODUCTION
    # Act
    body = json.loads(_save(paper, path).content)
    # Assert
    assert (body["code"], body["write_in"]) == ("original_is_kept", ["en-x-author", "ja"])


@pytest.mark.parametrize(
    "path",
    [
        f"languages/ja/{INTRODUCTION}",
        f"languages/en-x-author/{INTRODUCTION}",
        BIB,
    ],
)
def test_a_person_writes_everything_else(paper, path):
    # Arrange
    (paper.project_dir / path).parent.mkdir(parents=True, exist_ok=True)
    # Act
    _save(paper, path)
    # Assert
    assert _there(paper, path) == "New.\n"


def test_the_first_own_words_wait_for_the_original(paper):
    # Arrange: the page showed the words of the original, and the author wrote on
    own = f"languages/en-x-author/{INTRODUCTION}"
    _save(paper, own, content="Rivers flow fast.\n")
    # Act
    found = [one for one in waiting(paper.files) if one.language == "en-x-author"]
    # Assert
    assert [one.in_language for one in found] == [
        [{"before": "Rivers flow.", "after": "Rivers flow fast."}]
    ]


def test_the_page_learns_what_the_original_has_not_got_yet(paper):
    # Arrange
    _save(paper, f"languages/en-x-author/{INTRODUCTION}", content="Rivers flow fast.\n")
    # Act
    answer = json.loads(handle_waiting(RequestFactory().get("/"), paper).content)
    # Assert
    assert answer["waiting"] == [
        {"language": "en-x-author", "path": INTRODUCTION, "side": "language", "changes": 1},
        {"language": "ja", "path": INTRODUCTION, "side": "unknown", "changes": 0},
    ]


def test_a_link_to_the_original_is_the_original(paper):
    # Arrange
    link = paper.project_dir / "01_manuscript/link.txt"
    link.symlink_to(paper.project_dir / INTRODUCTION)
    # Act
    _save(paper, "01_manuscript/link.txt")
    # Assert
    assert _there(paper, INTRODUCTION) == TEXTS[INTRODUCTION]


def test_an_agent_with_a_key_carries_a_change_into_the_original(paper):
    # Arrange
    path = INTRODUCTION
    # Act
    _save(paper, path, AGENT)
    # Assert
    assert _there(paper, path) == "New.\n"


@pytest.mark.parametrize("master", ["", ", master: person", ", master: 7"])
def test_without_the_line_a_person_writes_the_original(paper, master):
    # Arrange
    config = f"languages: {{original: en, others: [ja]{master}}}\n"
    (paper.project_dir / "config.yaml").write_text(config)
    # Act
    _save(paper, INTRODUCTION)
    # Assert
    assert _there(paper, INTRODUCTION) == "New.\n"


def test_the_page_learns_that_the_original_is_kept(paper):
    # Arrange
    request = RequestFactory().get("/api/project-info")
    # Act
    info = json.loads(handle_project_info(request, paper).content)
    # Assert
    assert info["languages"] == {
        "original": "en",
        "others": ["en-x-author", "ja"],
        "original_is_kept": True,
    }


def test_the_author_s_own_english_begins_with_the_sections_of_the_original(paper):
    # Arrange
    query = {"doc_type": "manuscript", "language": "en-x-author"}
    request = RequestFactory().get("/api/sections", query)
    # Act
    sections = json.loads(handle_sections(request, paper).content)["sections"]
    # Assert
    own = "languages/en-x-author/"
    assert [(s["path"], s["begins"], "untranslated" in s) for s in sections] == [
        (own + "00_shared/title.tex", True, False),
        (own + INTRODUCTION, True, False),
    ]
