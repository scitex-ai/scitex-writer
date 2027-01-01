"""``scitex-writer languages``: what an agent asks before it changes the original."""

import json
import os
import time

import pytest
from click.testing import CliRunner

from scitex_writer._cli import main_group

PATH = "01_manuscript/contents/introduction.tex"


@pytest.fixture
def paper(tmp_path):
    for name, text in {
        "config.yaml": "languages: {original: en, others: [ja], master: ai}\n",
        PATH: "Mice sleep.\n",
        f"languages/ja/{PATH}": "マウスは眠る。\n",
    }.items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text, encoding="utf-8")
    return tmp_path


def _run(*words):
    return CliRunner().invoke(main_group, ["languages", *map(str, words)])


def _waiting(paper):
    return json.loads(_run("list-changes", paper, "--json").output)["waiting"]


def _mark(paper, one, *more):
    versions = ["--version", one["version"], "--original-version", one["original_version"]]
    return _run("mark-in-step", paper, one["language"], one["path"], *versions, *more)


def test_the_list_names_the_text_and_why(paper):
    # Arrange
    folder = paper
    # Act
    said = _run("list-changes", folder).output
    # Assert
    assert said == f"ja  {PATH}  never compared\n"


def test_japanese_stands_in_the_answer_as_it_is_written(paper):
    # Arrange
    (one,) = _waiting(paper)
    _mark(paper, one)
    (paper / "languages/ja" / PATH).write_text("マウスは夢を見る。\n", encoding="utf-8")
    # Act
    said = _run("list-changes", paper, "--json").output
    # Assert
    assert "マウスは夢を見る。" in said


def test_a_marked_text_waits_no_more(paper):
    # Arrange
    (one,) = _waiting(paper)
    # Act
    _mark(paper, one)
    # Assert
    assert _waiting(paper) == []


def test_a_trial_marks_nothing(paper):
    # Arrange
    before = _waiting(paper)
    # Act
    _mark(paper, before[0], "--dry-run")
    # Assert
    assert _waiting(paper) == before


def test_a_text_written_after_it_was_read_is_not_marked(paper):
    # Arrange
    (one,) = _waiting(paper)
    (paper / "languages/ja" / PATH).write_text("新しい文。\n", encoding="utf-8")
    # Act
    result = _mark(paper, one)
    # Assert
    assert (result.exit_code, len(_waiting(paper))) == (1, 1)


@pytest.mark.parametrize("seconds_ago, listed", [(30, 0), (300, 1)])
def test_a_text_somebody_is_still_writing_can_be_left_out(paper, seconds_ago, listed):
    # Arrange
    then = time.time() - seconds_ago
    for text in (paper / PATH, paper / "languages/ja" / PATH):
        os.utime(text, (then, then))
    # Act
    said = _run("list-changes", paper, "--json", "--quiet-for", 120).output
    # Assert
    assert len(json.loads(said)["waiting"]) == listed


def test_a_server_learns_which_papers_wait_and_no_text(paper):
    # Arrange
    paper_and_count = {"project_dir": str(paper), "texts": 1}
    # Act
    said = _run("list-waiting-papers", paper, "--quiet-for", 0, "--json")
    # Assert
    assert json.loads(said.output) == {
        "success": True,
        "papers": [paper_and_count],
        "not_read": 0,
    }


def test_a_paper_somebody_is_still_writing_does_not_wait_yet(paper):
    # Arrange
    folder = paper
    # Act
    said = _run("list-waiting-papers", folder)
    # Assert
    assert (said.exit_code, said.output) == (0, "")
