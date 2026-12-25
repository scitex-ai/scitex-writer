#!/usr/bin/env python3
# File: tests/scripts/python/test_merge_keeps_papers_apart.py

"""The merge of a compile never makes one paper of two. Made-up references.

Two editorials called "Editorial" (2020) with different DOIs were fused into
one in the author's own bibliography.bib, and his comments were gone.
"""

import subprocess
import sys
from pathlib import Path

import pytest

_SCRIPTS = Path(__file__).resolve().parents[3] / "scripts" / "python"
sys.path.insert(0, str(_SCRIPTS))

pytest.importorskip("bibtexparser")

from _bib_in_place import edited, keep_copy  # noqa: E402
from _bibtex_compat import parse_entries  # noqa: E402

SMITH = """@article{Smith2020,
  author  = {Smith, John},
  title   = {Editorial},
  journal = {Brain},
  year    = 2020,
  doi     = {10.1/aaa}
}
"""
TANAKA = """@article{Tanaka2020,
  author = {Tanaka, Aiko and Suzuki, Ken},
  title = {Editorial},
  journal = {Journal of Made-up Neuroscience},
  year = {2020},
  pages = {100--101},
  doi = {10.2/bbbbbb}
}
"""
COMMENT = "% READ BEFORE SUBMISSION: Smith is the editor\n"


def _compile_merge(tmp_path: Path, **files: str):
    """The command a compile runs, on ``<name>.bib`` files; (process, folder)."""
    folder = tmp_path / "00_shared" / "bib_files"
    folder.mkdir(parents=True)
    for name, text in files.items():
        (folder / f"{name}.bib").write_text(text, encoding="utf-8")
    done = subprocess.run(
        [sys.executable, str(_SCRIPTS / "merge_bibliographies.py"), str(folder),
         "-o", "bibliography.bib", "--include-output", "-q"],
        capture_output=True, text=True,
    )  # fmt: skip
    return done, folder


def _dois(folder: Path) -> dict:
    text = (folder / "bibliography.bib").read_text(encoding="utf-8")
    return {e["ID"]: e.get("doi") for e in parse_entries(text)}


def test_two_papers_of_one_title_and_year_keep_their_dois(tmp_path):
    # Arrange
    bibliography = SMITH + TANAKA
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=bibliography)
    # Assert
    assert _dois(folder) == {"Smith2020": "10.1/aaa", "Tanaka2020": "10.2/bbbbbb"}


def test_two_papers_without_doi_keep_their_authors(tmp_path):
    # Arrange
    bibliography = SMITH.replace("10.1/aaa", "") + TANAKA.replace("10.2/bbbbbb", "")
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=bibliography)
    # Assert
    text = (folder / "bibliography.bib").read_text(encoding="utf-8")
    assert [e["author"] for e in parse_entries(text)] == [
        "Smith, John",
        "Tanaka, Aiko and Suzuki, Ken",
    ]


def test_a_file_with_nothing_to_merge_is_not_touched(tmp_path):
    # Arrange
    bibliography = COMMENT + TANAKA + "\n" + SMITH
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=bibliography)
    # Assert
    assert (folder / "bibliography.bib").read_text(encoding="utf-8") == bibliography


def test_a_reference_from_another_file_is_added_below_the_authors_text(tmp_path):
    # Arrange
    bibliography = '@string{brain = "Brain"}\n' + COMMENT + SMITH
    # Act
    _, folder = _compile_merge(
        tmp_path, bibliography=bibliography, coauthor=COMMENT + TANAKA
    )
    # Assert
    text = (folder / "bibliography.bib").read_text(encoding="utf-8")
    assert text.startswith(bibliography) and set(_dois(folder)) == {
        "Smith2020",
        "Tanaka2020",
    }


def test_a_field_from_another_file_is_added_to_the_entry_as_written(tmp_path):
    # Arrange
    more = "@article{Smith2020,\n title={Editorial},\n volume = {7},\n doi={10.1/aaa}}"
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=COMMENT + SMITH, more=more)
    # Assert
    assert (folder / "bibliography.bib").read_text(encoding="utf-8") == COMMENT + (
        SMITH.replace("{10.1/aaa}\n", "{10.1/aaa},\n  volume = {7}\n")
    )


def test_a_repeated_entry_goes_and_the_comment_between_stays(tmp_path):
    # Arrange
    bibliography = SMITH + COMMENT + SMITH + TANAKA
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=bibliography)
    # Assert
    assert (
        folder / "bibliography.bib"
    ).read_text(encoding="utf-8") == SMITH + COMMENT + TANAKA


def test_a_file_that_is_not_read_the_same_way_is_not_edited():
    # Arrange: the parser saw one entry, the text holds two
    text = SMITH + SMITH.replace("Smith2020", "Smith2021")
    parsed = parse_entries(SMITH)
    # Act
    result = edited(text, parsed, parsed)
    # Assert
    assert result is None


def test_every_copy_of_the_file_is_kept(tmp_path):
    # Arrange
    path = tmp_path / "bibliography.bib"
    copies = []
    # Act
    for version in ("first", "second"):
        path.write_text(version, encoding="utf-8")
        copies.append(keep_copy(path))
    # Assert
    assert [c.read_text(encoding="utf-8") for c in copies] == ["first", "second"]


# EOF
