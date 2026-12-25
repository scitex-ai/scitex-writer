#!/usr/bin/env python3
# File: tests/scripts/python/test_one_key_for_two_papers.py

"""One cite key for two papers stops the compile and names both.

The merge kept one of them and said "Duplicates removed: 1": ``\\cite{Lee2021}``
printed the co-author's paper. Made-up references.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_merge_keeps_papers_apart import _compile_merge  # noqa: E402

SLEEP = """@article{Lee2021,
  author = {Lee, Ann},
  title = {Sleep in mice},
  year = {2021},
  doi = {10.1/a}
}
"""
ECG = """@article{Lee2021,
  author = {Lee, Bob},
  title = {Deep networks for ECG classification},
  year = {2021},
  doi = {10.9999/zzzz}
}
"""


@pytest.fixture
def stopped(tmp_path):
    return _compile_merge(tmp_path, bibliography=SLEEP, coauthor=ECG)


def test_the_compile_stops(stopped):
    # Arrange
    process, _ = stopped
    # Act
    code = process.returncode
    # Assert
    assert code == 1


def test_the_message_names_the_key_both_papers_and_their_files(stopped):
    # Arrange
    process, _ = stopped
    # Act
    said = process.stdout
    # Assert
    assert [
        words
        for words in (
            '"Lee2021"',
            '"Sleep in mice", Lee, Ann, 2021, doi 10.1/a (in bibliography.bib)',
            "Deep networks for ECG classification",
            "(in coauthor.bib)",
        )
        if words not in said
    ] == []


def test_the_authors_file_is_left_as_it_was(stopped):
    # Arrange
    _, folder = stopped
    # Act
    text = (folder / "bibliography.bib").read_text(encoding="utf-8")
    # Assert
    assert text == SLEEP


@pytest.mark.parametrize(
    "other",
    [
        ECG.replace("  doi = {10.9999/zzzz}\n", ""),
        ECG.replace("Lee2021", "lee2021"),
        SLEEP.replace("10.1/a", "10.1/another").replace("mice", "rats"),
    ],
    ids=["no doi", "key in other case", "one author, other title"],
)
def test_other_forms_of_the_conflict_stop_too(tmp_path, other):
    # Arrange
    files = {"bibliography": SLEEP, "coauthor": other}
    # Act
    process, _ = _compile_merge(tmp_path, **files)
    # Assert
    assert process.returncode == 1


def test_a_fuller_entry_of_the_same_paper_is_merged(tmp_path):
    # Arrange
    fuller = SLEEP.replace("Lee, Ann", "Ann Lee and Ken Ito")
    # Act
    process, _ = _compile_merge(tmp_path, bibliography=SLEEP, coauthor=fuller)
    # Assert
    assert process.returncode == 0


# EOF
