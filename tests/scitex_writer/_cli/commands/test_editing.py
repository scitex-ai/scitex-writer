"""``scitex-writer check-editing``: may this server be updated now?"""

import json
import os
import time

import pytest
from click.testing import CliRunner

from scitex_writer._cli import main_group
from scitex_writer._utils._in_use import FOLDER, release, take

NAME = "01_manuscript/contents/introduction.tex"
WORD = "a word of sixteen letters"


@pytest.fixture
def papers(tmp_path):
    """Two papers of two people, as a server keeps them."""
    folder = tmp_path.resolve() / "users"
    for paper in ("ada/light/.scitex/writer", "bob/sleep/.scitex/writer"):
        (folder / paper).mkdir(parents=True)
    yield folder


def ask(folder, *options):
    return CliRunner().invoke(main_group, ["check-editing", str(folder), *options])


def test_nobody_is_editing(papers):
    # Arrange
    folder = papers
    # Act
    answer = ask(folder)
    # Assert
    assert answer.exit_code == 0


def test_somebody_is_editing(papers):
    # Arrange
    take(papers / "ada/light/.scitex/writer", NAME, WORD)
    # Act
    answer = ask(papers)
    # Assert
    assert answer.exit_code == 1


def test_it_says_how_many_and_until_when(papers):
    # Arrange
    began = time.time()
    take(papers / "ada/light/.scitex/writer", NAME, WORD)
    take(papers / "bob/sleep/.scitex/writer", NAME, WORD, kind="ai")
    # Act
    said = json.loads(ask(papers, "--json").stdout)
    # Assert
    assert (said["editing"], said["persons"], said["ends_at"] > began) == (2, 1, True)


@pytest.mark.parametrize("option", [(), ("--json",)])
def test_it_names_no_person_and_no_paper(papers, option):
    # Arrange
    take(papers / "ada/light/.scitex/writer", NAME, WORD, who="Ada Lovelace")
    # Act
    said = ask(papers, *option).output
    # Assert
    assert [w for w in ("ada", "Ada", "light", "introduction") if w in said] == []


def test_who_has_stopped_is_not_editing(papers):
    # Arrange
    paper = papers / "ada/light/.scitex/writer"
    take(paper, NAME, WORD)
    release(paper, NAME, WORD)
    # Act
    answer = ask(papers)
    # Assert
    assert answer.exit_code == 0


def test_a_hold_that_is_over_is_nobody(papers):
    # Arrange
    take(papers / "ada/light/.scitex/writer", NAME, WORD, now=time.time() - 3600)
    # Act
    answer = ask(papers)
    # Assert
    assert answer.exit_code == 0


def test_a_broken_file_is_nobody(papers):
    # Arrange
    paper = papers / "ada/light/.scitex/writer"
    take(paper, NAME, WORD)
    [kept] = (paper / FOLDER).glob("*.json")
    kept.write_text("[1, 2")
    # Act
    answer = ask(papers)
    # Assert
    assert answer.exit_code == 0


def test_a_folder_that_is_not_there_is_no_all_clear(papers):
    # Arrange
    folder = papers / "nowhere"
    # Act
    answer = ask(folder)
    # Assert
    assert answer.exit_code == 2


@pytest.fixture
def closed_folder(papers):
    folder = papers / "bob"
    folder.chmod(0)
    yield folder
    folder.chmod(0o700)


@pytest.mark.skipif(os.geteuid() == 0, reason="root may read every folder")
def test_a_folder_it_may_not_read_is_no_all_clear(papers, closed_folder):
    # Arrange
    folder = papers
    # Act
    answer = ask(folder)
    # Assert
    assert answer.exit_code == 2
