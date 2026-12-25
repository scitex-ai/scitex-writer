#!/usr/bin/env python3
# File: tests/scripts/python/test__bib_printed.py

"""A preprint and its journal version under one key: a warning, no changed file.

The compile stopped, and before that it wrote the journal's DOI over the
preprint's in the author's file. Made-up references.
"""

import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_merge_keeps_papers_apart import _compile_merge  # noqa: E402

PREPRINT = """% my note
@article{Lee2021,
  author = {Lee, Ann and Ito, Ken},
  title = {Sleep in mice},
  year = {2020},
  doi = {10.1101/2020.02.03.123456}
}
"""
JOURNAL = """@article{Lee2021,
  author = {Ann Lee and Ken Ito},
  title = {Sleep in Mice.},
  journal = {Journal of Invented Sleep},
  volume = {7},
  year = {2021},
  doi = {10.9999/jis.7}
}
"""
OTHER = """@article{Roe2019,
  author = {Roe, Jo},
  title = {Another matter},
  year = {2019}
}
"""


def _copy(folder: Path) -> Path:
    return folder.parent / "made_by_compile" / "00_shared" / "bib_files" / "bibliography.bib"


def _printed(folder: Path) -> list:
    """The DOIs BibTeX meets under the key, in order."""
    path = _copy(folder) if _copy(folder).exists() else folder / "bibliography.bib"
    return re.findall(r"doi = \{(.*?)\}", path.read_text(encoding="utf-8"))


@pytest.fixture
def warned(tmp_path):
    return _compile_merge(tmp_path, bibliography=OTHER + PREPRINT, coauthor=JOURNAL)


def test_the_compile_goes_on(warned):
    # Arrange
    process, _ = warned
    # Act
    code = process.returncode
    # Assert
    assert code == 0


@pytest.mark.parametrize("name, text", [("bibliography", OTHER + PREPRINT), ("coauthor", JOURNAL)])
def test_the_authors_files_are_as_they_were(warned, name, text):
    # Arrange
    _, folder = warned
    # Act
    now = (folder / f"{name}.bib").read_bytes()
    # Assert
    assert now == text.encode()


@pytest.mark.parametrize(
    "line",
    [
        '"Lee2021"',
        "doi 10.1101/2020.02.03.123456 (in bibliography.bib)\n",
        "doi 10.9999/jis.7 (in coauthor.bib)  <- this one is printed\n",
    ],
)
def test_the_warning_names_key_files_dois_and_the_printed_one(warned, line):
    # Arrange
    process, _ = warned
    # Act
    said = process.stdout
    # Assert
    assert line in said


def test_bibtex_reads_the_journal_version_once(warned):
    # Arrange
    _, folder = warned
    # Act
    printed = _printed(folder)
    # Assert
    assert printed == ["10.9999/jis.7"]


def test_the_other_references_are_in_the_copy_too(warned):
    # Arrange
    _, folder = warned
    # Act
    copy = _copy(folder).read_text(encoding="utf-8")
    # Assert
    assert OTHER in copy


@pytest.mark.parametrize(
    "files, printed",
    [
        ({"bibliography": JOURNAL, "coauthor": PREPRINT}, "10.9999/jis.7"),
        ({"bibliography": PREPRINT + JOURNAL}, "10.9999/jis.7"),
        ({"a": PREPRINT, "b": JOURNAL}, "10.9999/jis.7"),
        (
            {"bibliography": JOURNAL.replace("10.9999/jis.7", "10.8888/x"), "b": JOURNAL},
            "10.8888/x",
        ),
        (
            {
                "bibliography": PREPRINT,
                "b": PREPRINT.replace("10.1101/2020.02.03.123456", "10.48550/arXiv.2002.1"),
            },
            "10.1101/2020.02.03.123456",
        ),
        (
            {"bibliography": PREPRINT, "b": JOURNAL.replace("10.9999/jis.7", "10.1101/gr.7.1")},
            "10.1101/gr.7.1",
        ),
    ],
    ids=[
        "journal first",
        "both in the author's file",
        "no file of the author yet",
        "no preprint known: the first",
        "two preprints: the first",
        "a journal of the preprint server's publisher",
    ],
)
def test_the_version_that_is_printed(tmp_path, files, printed):
    # Arrange
    _, folder = _compile_merge(tmp_path, **files)
    # Act
    dois = _printed(folder)
    # Assert
    assert dois == [printed]


def test_both_in_the_authors_file_stay_there(tmp_path):
    # Arrange
    text = PREPRINT + JOURNAL
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=text)
    # Assert
    assert (folder / "bibliography.bib").read_text(encoding="utf-8") == text


def test_no_copy_is_made_when_the_authors_file_prints_the_right_one(tmp_path):
    # Arrange
    files = {"bibliography": JOURNAL, "coauthor": PREPRINT}
    # Act
    _, folder = _compile_merge(tmp_path, **files)
    # Assert
    assert not (folder.parent / "made_by_compile").exists()


def _merge_again(tmp_path: Path, folder: Path, **files: str):
    """One more compile of the project, with these files changed."""
    for name, text in files.items():
        (folder / f"{name}.bib").write_text(text, encoding="utf-8")
    script = Path(__file__).resolve().parents[3] / "scripts/python/merge_bibliographies.py"
    return subprocess.run(
        [sys.executable, str(script), str(folder), "-o", "bibliography.bib",
         "--include-output", "-q"],
        capture_output=True, text=True,
    )  # fmt: skip


def test_the_next_compile_warns_again(tmp_path, warned):
    # Arrange
    process, folder = warned
    # Act
    again = _merge_again(tmp_path, folder)
    # Assert
    assert again.stdout == process.stdout != ""


def test_the_copy_goes_when_the_author_has_decided(tmp_path, warned):
    # Arrange
    _, folder = warned
    # Act
    _merge_again(tmp_path, folder, bibliography=OTHER + JOURNAL)
    # Assert
    assert not (folder.parent / "made_by_compile").exists()


def test_the_copy_has_the_path_the_text_asks_for(tmp_path):
    # Arrange
    contents = tmp_path / "01_manuscript" / "contents"
    contents.mkdir(parents=True)
    (contents / "bibliography.bib").symlink_to("../../00_shared/bib_files/bibliography.bib")
    # Act
    _, folder = _compile_merge(tmp_path, bibliography=PREPRINT + JOURNAL)
    # Assert
    assert (folder.parent / "made_by_compile/01_manuscript/contents/bibliography.bib").is_file()


@pytest.mark.parametrize(
    "other",
    [
        JOURNAL.replace("Ann Lee and Ken Ito", "Bo Roe and Ken Ito"),
        JOURNAL.replace("Sleep in Mice.", "Correction: Sleep in mice"),
        JOURNAL.replace("Sleep in Mice.", "Sleep in mice: authors' reply"),
        JOURNAL.replace("Sleep in Mice.", "Reply to ``Sleep in mice''"),
        JOURNAL.replace("Sleep in Mice.", "Sleep in rats"),
    ],
    ids=["other authors", "correction", "authors' reply", "reply", "other title"],
)
def test_two_papers_stop_the_compile(tmp_path, other):
    # Arrange
    files = {"bibliography": PREPRINT, "coauthor": other}
    # Act
    process, _ = _compile_merge(tmp_path, **files)
    # Assert
    assert "stands for two different papers" in process.stdout


@pytest.mark.parametrize(
    "line, missing",
    [
        ("  title = {Sleep in mice},\n", "one of them has no title"),
        ("  author = {Lee, Ann and Ito, Ken},\n", "one of them has no authors"),
    ],
)
def test_the_compile_stops_and_says_what_is_missing(tmp_path, line, missing):
    # Arrange
    files = {"bibliography": PREPRINT.replace(line, ""), "coauthor": JOURNAL}
    # Act
    process, _ = _compile_merge(tmp_path, **files)
    # Assert
    assert (process.returncode, missing in process.stdout) == (1, True)


# EOF
