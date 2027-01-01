"""The references of a paper, as the page lists them."""

import json

import pytest
from django.test import RequestFactory

from scitex_writer._django.handlers.bib import handle_bib_entries, handle_bib_files
from scitex_writer._django.services import ProjectState

BIB = r"""@string{sill = "Window Sill Letters"}
@article{basil2020,
  title = {{Watering of {Basil}} in the {M}orning},
  author = {Doe, Jane and M{\"u}ller, Karl},
  journal = {Window Sill \& Garden},
  year = {2020},
  doi = {10.1234/basil}
}
"""


@pytest.fixture
def entries(tmp_path):
    folder = tmp_path / "00_shared/bib_files"
    folder.mkdir(parents=True)
    (folder / "bibliography.bib").write_text(BIB)
    request = RequestFactory().get("/", {"working_dir": str(tmp_path)})
    answer = handle_bib_entries(request, ProjectState(tmp_path))
    return json.loads(answer.content)["entries"]


def test_only_references_are_listed(entries):
    # Arrange
    expected = ["basil2020"]
    # Act
    keys = [entry["citation_key"] for entry in entries]
    # Assert
    assert keys == expected


@pytest.mark.parametrize(
    "name, value",
    [
        ("title", "Watering of Basil in the Morning"),
        ("authors", ["Jane Doe", "Karl Müller"]),
        ("year", "2020"),
        ("venue", "Window Sill & Garden"),
        ("doi", "10.1234/basil"),
    ],
)
def test_a_reference_is_said_in_words(entries, name, value):
    # Arrange
    entry = entries[0]
    # Act
    said = entry[name]
    # Assert
    assert said == value


def test_a_bib_file_in_the_main_folder_is_listed(tmp_path):
    # Arrange
    workspace = tmp_path / ".scitex" / "writer"
    workspace.mkdir(parents=True)
    (tmp_path / "references.bib").write_text("@misc{a, title={A}}")
    request = RequestFactory().get("/api/bib/files")
    # Act
    answer = json.loads(handle_bib_files(request, ProjectState(workspace)).content)
    # Assert
    assert [f["path"] for f in answer["files"]] == ["references.bib"]


# EOF
