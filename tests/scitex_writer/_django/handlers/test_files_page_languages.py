"""One paper in two languages: the page lists, opens, saves and previews both."""

import json

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers import preview
from scitex_writer._django.handlers.core import handle_project_info
from scitex_writer._django.handlers.files import (
    handle_file,
    handle_list_files,
    handle_sections,
)
from scitex_writer._django.services import ProjectState
from scitex_sdk.file_versions import file_version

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
CONTENTS = "01_manuscript/contents"
ENGLISH = f"{CONTENTS}/introduction.tex"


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


def _post(paper, **data):
    body = json.dumps(data)
    request = RequestFactory().post("/api/file", body, content_type="application/json")
    return handle_file(request, paper)


def _version(paper, path):
    opened = handle_file(RequestFactory().get("/api/file", {"path": path}), paper)
    return json.loads(opened.content)["version"]


def _japanese(paper, name="introduction.tex"):
    return paper.project_dir / JA / CONTENTS / name


def _link(place, target):
    """``place`` becomes a link; what was there is kept beside it."""
    if place.exists():
        place.rename(place.with_name(f"{place.name}-before"))
    place.symlink_to(target)


# ------------------------------------------- Japanese never lands in the original


def test_a_save_of_the_japanese_page_never_replaces_the_original(paper):
    # Arrange
    version = _version(paper, ENGLISH)
    # Act
    _post(paper, path=ENGLISH, content="川。", version=version, language="ja")
    # Assert
    assert (paper.project_dir / ENGLISH).read_text() == TEXTS[ENGLISH]


def test_such_a_save_is_refused_with_a_reason(paper):
    # Arrange
    version = _version(paper, ENGLISH)
    # Act
    answer = _post(paper, path=ENGLISH, content="川。", version=version, language="ja")
    # Assert
    assert (answer.status_code, json.loads(answer.content)["code"]) == (
        403,
        "other_language",
    )


def test_a_save_of_the_japanese_page_is_kept_in_the_japanese_file(paper):
    # Arrange
    path = JA + ENGLISH
    version = _version(paper, path)
    # Act
    _post(paper, path=path, content="川。", version=version, language="ja")
    # Assert
    assert _japanese(paper).read_text(encoding="utf-8") == "川。"


@pytest.mark.parametrize("word", [{}, {"language": None}, {"language": ""}])
def test_a_save_without_the_word_stays_as_it_was(paper, word):
    # Arrange
    version = _version(paper, ENGLISH)
    # Act
    _post(paper, path=ENGLISH, content="Rivers flow on.", version=version, **word)
    # Assert
    assert (paper.project_dir / ENGLISH).read_text() == "Rivers flow on."


@pytest.mark.parametrize("language", ["fr", "../..", "ja/00_shared", ".git", 7])
def test_a_save_in_a_language_the_paper_has_not_is_refused(paper, language):
    # Arrange
    path = f"languages/{language}/{ENGLISH}"
    # Act
    answer = _post(paper, path=path, content="x", version="none", language=language)
    # Assert
    assert answer.status_code == 400


def test_the_japanese_file_of_a_section_is_made(paper):
    # Arrange
    path = f"{JA}{CONTENTS}/methods.tex"
    # Act
    _post(paper, path=path, content="% We looked.", version="none", language="ja")
    # Assert
    assert _japanese(paper, "methods.tex").read_text() == "% We looked."


def test_who_makes_the_japanese_file_second_replaces_nothing(paper):
    # Arrange
    path = JA + ENGLISH
    # Act
    answer = _post(paper, path=path, content="%", version="none", language="ja")
    # Assert
    assert (answer.status_code, _japanese(paper).read_text(encoding="utf-8")) == (
        409,
        TEXTS[path],
    )


# --------------------------------------------- links inside and out of the paper


def _links(paper, tmp_path_factory, which, outside):
    """One place below ``languages/`` is a link to where the English text is."""
    root = paper.project_dir
    if outside:
        other = tmp_path_factory.mktemp("other")
        (other / CONTENTS).mkdir(parents=True)
        (other / ENGLISH).write_text("Somebody else's.")
        (other / "ja").symlink_to(".")
    else:
        other = root
        (root / "ja").symlink_to(".")
    place, target = {
        "languages": (root / "languages", other),
        "language": (root / "languages/ja", other),
        "contents": (root / JA / CONTENTS, other / CONTENTS),
        "file": (root / JA / ENGLISH, other / ENGLISH),
    }[which]
    _link(place, target)
    return other / ENGLISH


LINKED = pytest.mark.parametrize("which", ["languages", "language", "contents", "file"])
WHERE = pytest.mark.parametrize("outside", [False, True])


@LINKED
@WHERE
def test_a_link_to_the_original_is_not_offered_as_japanese(
    paper, tmp_path_factory, which, outside
):
    # Arrange
    _links(paper, tmp_path_factory, which, outside)
    request = RequestFactory().get("/api/sections", {"language": "ja"})
    # Act
    answer = json.loads(handle_sections(request, paper).content)
    # Assert
    assert JA + ENGLISH not in [row["path"] for row in answer.get("sections", [])]


@LINKED
@WHERE
def test_nothing_is_saved_through_a_link(paper, tmp_path_factory, which, outside):
    # Arrange
    target = _links(paper, tmp_path_factory, which, outside)
    before = target.read_text()
    version = file_version(target.read_bytes())
    # Act
    _post(paper, path=JA + ENGLISH, content="川。", version=version, language="ja")
    # Assert
    assert target.read_text() == before


# ------------------------------------------------------------- the list, the info


def test_a_file_with_only_comments_is_not_translated_yet(paper):
    # Arrange
    _japanese(paper).write_text("% Rivers flow.\n\n  % More.\n")
    # Act
    rows = {row["path"]: row for row in _sections(paper, "language=ja")}
    # Assert
    marks = [rows[JA + ENGLISH].get(m) for m in ("only_comments", "untranslated")]
    assert marks == [True, None]


def test_a_paper_in_one_language_names_no_other(paper):
    # Arrange
    (paper.project_dir / "config.yaml").write_text("other: 1\n")
    (paper.project_dir / "languages").rename(paper.project_dir / "kept")
    request = RequestFactory().get("/api/project-info")
    # Act
    info = json.loads(handle_project_info(request, paper).content)
    # Assert
    assert info["languages"] == {"original": "en", "others": []}


#: The sections a real paper has on this page; the texts are invented.
REAL = (
    "abstract",
    "additional_info",
    "data_availability",
    "discussion",
    "highlights",
    "introduction",
    "methods",
    "results",
)


def test_every_section_of_a_real_paper_opens_in_japanese(paper):
    # Arrange
    for name in REAL:
        for folder in (CONTENTS, JA + CONTENTS):
            (paper.project_dir / folder / f"{name}.tex").write_text(f"{name}.\n")
    _japanese(paper, "note.tex").rename(paper.project_dir / "note.tex")
    # Act
    rows = [row["path"] for row in _sections(paper, "language=ja")]
    # Assert
    assert rows == [
        JA + "00_shared/title.tex",
        "00_shared/authors.tex",
        *(f"{JA}{CONTENTS}/{name}.tex" for name in REAL),
    ]


def test_the_notes_of_the_check_are_not_listed(paper):
    # Arrange
    (paper.project_dir / JA / ".pairs.json").write_text("{}")
    request = RequestFactory().get("/api/files")
    # Act
    answer = handle_list_files(request, paper)
    # Assert
    assert b".pairs.json" not in answer.content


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
