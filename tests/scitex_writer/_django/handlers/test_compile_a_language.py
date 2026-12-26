"""The page compiles, shows and names the PDF of a translation."""

import json

import pytest

pytest.importorskip("django")
from django.test import RequestFactory  # noqa: E402

from scitex_writer._django.handlers.compile import (  # noqa: E402
    handle_compile,
    handle_pdf,
    whole_pdfs,
)
from scitex_writer._django.services import ProjectState  # noqa: E402

ENGLISH, JAPANESE = b"%PDF-1.7 english", b"%PDF-1.7 japanese"


@pytest.fixture
def paper(tmp_path):
    (tmp_path / "config.yaml").write_text("languages: {original: en, others: [ja]}\n")
    (tmp_path / "languages/ja").mkdir(parents=True)
    (tmp_path / "01_manuscript").mkdir()
    (tmp_path / "01_manuscript/manuscript.pdf").write_bytes(ENGLISH)
    (tmp_path / "01_manuscript/manuscript.ja.pdf").write_bytes(JAPANESE)
    return ProjectState(project_dir=tmp_path)


def _pdf(paper, **query):
    return handle_pdf(RequestFactory().get("/api/pdf", query), paper)


@pytest.mark.parametrize(
    "language, name, content",
    [("", "manuscript.pdf", ENGLISH), ("ja", "manuscript.ja.pdf", JAPANESE)],
)
def test_each_language_has_its_own_pdf(paper, language, name, content):
    # Arrange
    query = {"doc_type": "manuscript", "language": language}
    # Act
    answer = _pdf(paper, **query)
    # Assert
    assert (b"".join(answer), name in answer["Content-Disposition"]) == (content, True)


@pytest.mark.parametrize("language", ["de", "../ja", "ja/../../x"])
def test_a_language_the_paper_does_not_name_is_refused(paper, language):
    # Arrange
    query = {"doc_type": "manuscript", "language": language}
    # Act
    answer = _pdf(paper, **query)
    # Assert
    assert answer.status_code == 400


def test_a_translation_not_made_yet_says_so(paper):
    # Arrange
    query = {"doc_type": "supplementary", "language": "ja"}
    # Act
    answer = _pdf(paper, **query)
    # Assert
    assert answer.status_code == 404


def test_the_page_learns_which_pdfs_are_there(paper):
    # Arrange
    names = ["manuscript", "manuscript.ja"]
    # Act
    made = whole_pdfs(paper)
    # Assert
    assert made == names


@pytest.mark.parametrize(
    "doc_type, language", [("manuscript", "de"), ("revision", "ja")]
)
def test_what_has_no_translation_is_not_compiled(paper, doc_type, language):
    # Arrange
    body = json.dumps({"doc_type": doc_type, "language": language})
    request = RequestFactory().post("/api/compile", body, "application/json")
    # Act
    answer = handle_compile(request, paper)
    # Assert
    assert (answer.status_code, paper._compiling) == (400, False)


# EOF
