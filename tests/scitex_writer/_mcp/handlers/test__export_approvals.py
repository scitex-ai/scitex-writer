"""A paper that waits for an approval is not packed for submission."""

import pytest

from scitex_writer._mcp.handlers import export_manuscript
from scitex_writer._utils._approvals import FOLDER, Approvals
from scitex_writer._utils._workspace_files import WorkspaceFiles

METHODS = "01_manuscript/contents/methods.tex"


@pytest.fixture
def paper(tmp_path):
    (tmp_path / METHODS).parent.mkdir(parents=True)
    (tmp_path / METHODS).write_text("We measured sleep.")
    yield tmp_path


@pytest.fixture
def approvals(paper):
    yield Approvals(WorkspaceFiles(paper))


def _waits_for(paper):
    return export_manuscript(str(paper)).get("waits_for")


def test_a_paper_nobody_was_asked_to_approve_waits_for_nobody(paper):
    # Arrange
    asked = paper
    # Act
    waits_for = _waits_for(asked)
    # Assert
    assert waits_for is None


def test_who_is_named_in_the_settings_and_said_nothing_is_waited_for(paper, approvals):
    # Arrange
    (paper / "config.yaml").write_text("approvals: ['account:ada', 'seat:7']\n")
    approvals.approve("account:ada", approvals.version().name)
    # Act
    waits_for = _waits_for(paper)
    # Assert
    assert waits_for == ["seat:7"]


def test_when_all_have_approved_nobody_is_waited_for(paper, approvals):
    # Arrange
    (paper / "config.yaml").write_text("approvals: ['account:ada']\n")
    approvals.approve("account:ada", approvals.version().name)
    # Act
    waits_for = _waits_for(paper)
    # Assert
    assert waits_for is None


def test_after_a_change_who_had_approved_is_waited_for_again(paper, approvals):
    # Arrange
    approvals.approve("account:ada", approvals.version().name)
    (paper / METHODS).write_text("Another one.")
    # Act
    waits_for = _waits_for(paper)
    # Assert
    assert waits_for == ["account:ada"]


@pytest.mark.parametrize(
    "name, text",
    [("config.yaml", "approvals: [ada"), (f"{FOLDER}/events.json", "broken")],
    ids=["settings", "approvals"],
)
def test_when_it_cannot_be_read_who_approved_nothing_is_packed(paper, name, text):
    # Arrange
    (paper / name).parent.mkdir(parents=True, exist_ok=True)
    (paper / name).write_text(text)
    # Act
    answer = export_manuscript(str(paper))
    # Assert
    assert (answer["success"], answer.get("code")) == (False, "approvals_unknown")
