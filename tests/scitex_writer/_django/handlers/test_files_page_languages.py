"""One paper in two languages: the page lists, opens, saves and previews both."""

import json

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers import preview
from scitex_writer._django.handlers.core import handle_project_info
from scitex_writer._django.handlers.files import handle_file, handle_sections
from scitex_writer._django.services import ProjectState

TEXTS = {
    "config.yaml": "languages: {original: en, others: [ja]}\n",
    "00_shared/title.tex": "\\title{Rivers}\n",
    "00_shared/authors.tex": "\\author{A. Person}\n",
    "01_manuscript/contents/introduction.tex": "Rivers flow.\n",
    "01_manuscript/contents/methods.tex": "We looked.\n",
    "02_supplementary/contents/more.tex": "More.\n",
    "languages/ja/00_shared/title.tex": "\\title{川}\n",
    "languages/ja/01_manuscript/contents/introduction.tex": "川は流れる。\n",
    "languages/ja/01_manuscript/contents/note.tex": "訳注。\n",
    "languages/ja/02_supplementary/contents/more.tex": "追加。\n",
}
JA = "languages/ja/"


@pytest.fixture
def paper(tmp_path):
    for name, text in TEXTS.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return ProjectState(project_dir=tmp_path)


def _sections(paper, query):
    request = RequestFactory().get(f"/api/sections?{query}")
    return json.loads(handle_sections(request, paper).content)["sections"]


def test_the_page_learns_the_languages(paper):
    # Arrange
    request = RequestFactory().get("/api/project-info")
    # Act
    info = json.loads(handle_project_info(request, paper).content)
    # Assert
    assert info["languages"] == {"original": "en", "others": ["ja"]}


def test_the_japanese_texts_are_listed_in_the_order_of_the_original(paper):
    # Arrange
    query = "doc_type=manuscript&language=ja"
    # Act
    rows = [(r["path"], r.get("untranslated", False)) for r in _sections(paper, query)]
    # Assert
    assert rows == [
        (JA + "00_shared/title.tex", False),
        ("00_shared/authors.tex", True),
        (JA + "01_manuscript/contents/introduction.tex", False),
        ("01_manuscript/contents/methods.tex", True),
        (JA + "01_manuscript/contents/note.tex", False),
    ]


def test_the_supplement_has_its_japanese_texts_too(paper):
    # Arrange
    query = "doc_type=supplementary&language=ja"
    # Act
    rows = [row["path"] for row in _sections(paper, query)]
    # Assert
    assert rows == [JA + "02_supplementary/contents/more.tex"]


@pytest.mark.parametrize("query", ["", "&language=en", "&language="])
def test_the_original_lists_no_other_language(paper, query):
    # Arrange
    asked = "doc_type=manuscript" + query
    # Act
    rows = _sections(paper, asked)
    # Assert
    assert [row["name"] for row in rows] == [
        "title",
        "authors",
        "introduction",
        "methods",
    ]


@pytest.mark.parametrize("language", ["fr", "../..", "ja/01_manuscript"])
def test_a_language_the_paper_does_not_name_is_refused(paper, language):
    # Arrange
    request = RequestFactory().get("/api/sections", {"language": language})
    # Act
    response = handle_sections(request, paper)
    # Assert
    assert response.status_code == 400


def test_a_saved_japanese_text_leaves_the_original_as_it_is(paper):
    # Arrange
    name = "01_manuscript/contents/introduction.tex"
    opened = handle_file(RequestFactory().get("/api/file", {"path": JA + name}), paper)
    version = json.loads(opened.content)["version"]
    new = "川が流れる。\n"
    body = json.dumps({"path": JA + name, "content": new, "version": version})
    request = RequestFactory().post("/api/file", body, content_type="application/json")
    # Act
    handle_file(request, paper)
    # Assert
    assert [
        (paper.project_dir / place).read_text(encoding="utf-8")
        for place in (JA + name, name)
    ] == [new, TEXTS[name]]


def test_the_japanese_title_is_shown_with_the_authors_of_the_original(paper):
    # Arrange
    path = JA + "00_shared/title.tex"
    # Act
    body = preview._with_front_matter(paper, path, "\\title{川}")
    # Assert
    assert body == "\\title{川}\n\\author{A. Person}\n"


def test_authors_of_the_original_are_shown_with_its_title(paper):
    # Arrange
    path = "00_shared/authors.tex"
    # Act
    body = preview._with_front_matter(paper, path, "\\author{B}")
    # Assert
    assert body == "\\title{Rivers}\n\n\\author{B}"


# EOF
