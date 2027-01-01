"""An agent reads and answers the comments of a paper, over the address people use."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from scitex_writer._cli import main_group
from scitex_writer._utils._comments import Comments
from scitex_writer._utils._workspace_files import WorkspaceFiles

from .test_views_in_use_in_chromium import HOST
from .test_views_two_editors_in_chromium import make_manuscript, writer_server

MARK = {
    "paper": "manuscript",
    "page": 1,
    "anchor": {"pdfX": 1, "pdfY": 2},
    "tool": "highlight",
    "category": "issue",
    "text": "Too short.",
}
pytestmark = pytest.mark.timeout(200)


@pytest.fixture
def site(tmp_path):
    project = tmp_path / "project"
    make_manuscript(project / ".scitex" / "writer")
    (tmp_path / "said_host.py").write_text(
        f"from pathlib import Path\nROOT = Path({str(project)!r})\n"
        + HOST.replace("in_use_host", "said_host")
    )
    comments = Comments(WorkspaceFiles((project / ".scitex" / "writer").resolve()))
    number = comments.add(MARK, "1")["id"]
    with writer_server(project, "said_host", str(tmp_path)) as address:

        def run(verb, *words, key="2"):
            runner = CliRunner(env={"SCITEX_WRITER_KEY": key})
            asked = ["comments", verb, address + "?project=17", *words, "--json"]
            return runner.invoke(main_group, asked)

        yield SimpleNamespace(run=run, comments=comments, number=number)


def test_an_agent_reads_who_said_what(site):
    # Arrange
    said = site.run("read")
    # Act
    (comment,) = json.loads(said.output)["comments"]
    # Assert
    assert (comment["id"], comment["name"], comment["text"]) == (
        site.number,
        "Ada (ada)",
        "Too short.",
    )


def test_its_answer_stands_with_the_paper_as_one_of_an_agent(site):
    # Arrange
    site.run("answer", site.number, "Longer now.", "--done", "--yes")
    # Act
    (comment,) = site.comments.all()
    (answer,) = comment["answers"]
    # Assert
    assert (comment["status"], answer["by"], answer["agent"], answer["text"]) == (
        "addressed",
        "2",
        True,
        "Longer now.",
    )


def test_what_is_done_is_read_only_when_asked_for(site):
    # Arrange
    site.run("answer", site.number, "Longer now.", "--done", "--yes")
    # Act
    counts = [
        len(json.loads(site.run("read", *more).output)["comments"])
        for more in ((), ("--all",))
    ]
    # Assert
    assert counts == [0, 1]


@pytest.mark.parametrize(
    "words, key, code",
    [
        (("Longer now.",), "2", 2),
        (("Longer now.", "--dry-run"), "2", 0),
        (("Longer now.", "--yes"), "3", 1),
        (("", "--yes"), "2", 1),
    ],
    ids=["no yes", "trial", "may only read", "no words"],
)
def test_nothing_is_said_without_yes_right_and_words(site, words, key, code):
    # Arrange
    result = site.run("answer", site.number, *words, key=key)
    # Act
    (comment,) = site.comments.all()
    # Assert
    assert (result.exit_code, comment.get("answers", [])) == (code, [])


def test_the_page_is_told_the_name_and_not_the_account(site):
    # Arrange
    site.run("answer", site.number, "Longer now.", "--yes")
    # Act
    (comment,) = json.loads(site.run("read").output)["comments"]
    (answer,) = comment["answers"]
    # Assert
    assert (answer["name"], answer["me"], "by" in answer) == ("Bob (bob)", True, False)
